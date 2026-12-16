"""A Claude agent that geocodes US addresses with the Mollusk Geocoder.

Claude gets three tools (geocode, reverse_geocode, get_parcel). Each tool calls the Mollusk REST API through the
`mollusk` Python package. The loop below is the plain Messages API tool-use loop: send the conversation, run the
tools Claude asks for, send their results back, and stop when Claude answers in text.

    export ANTHROPIC_API_KEY=...        # or `ant auth login`
    export MOLLUSK_API_KEY=mgk_test_... # a test key answers sample data in the invented state ZZ, free
    python agent.py "Where is 10 Main St, Springfield, ZZ 00001, and how big is the main building on its parcel?"

    python agent.py --mock "..."        # no keys, no network: scripted model and canned API answers
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Callable, Dict, List, Optional

import anthropic
import mollusk

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")  # or claude-sonnet-5-5
MAX_TURNS = 10

SYSTEM = (
    "You help people work with US addresses and locations. Use the tools to look things up; never guess "
    "coordinates or addresses. Every answer has a code (OK, APPROXIMATE, AMBIGUOUS, NO_MATCH, UNSUPPORTED, "
    "BAD_ADDRESS) and an accuracy (rooftop down to zip or city): say how precise each result is. For AMBIGUOUS, "
    "list the candidates or geocode the one the user means by its candidate_id. Mention the attribution lines "
    "returned by the tools at the end of your answer."
)

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "geocode",
        "description": (
            "Find the point (lat, lon) of one US address, with its match code, accuracy, the standardized address, "
            "any corrections, and the parcel_id of the parcel it sits on. Pass the address as one line, or "
            "candidate_id alone to pick one of the candidates of an AMBIGUOUS answer."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "address": {
                    "type": "string",
                    "description": "One-line US address, e.g. '10 Main St, Springfield, ZZ 00001'",
                },
                "candidate_id": {"type": "string", "description": "A candidate_id from an AMBIGUOUS answer"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "reverse_geocode",
        "description": (
            "Find the US address at a coordinate: the nearest address, or with inside_parcel=true the address of the "
            "parcel the point falls in. Returns distance_m from the point to the answer."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "lat": {"type": "number", "minimum": -90, "maximum": 90},
                "lon": {"type": "number", "minimum": -180, "maximum": 180},
                "inside_parcel": {"type": "boolean", "description": "Answer with the parcel's own address"},
            },
            "required": ["lat", "lon"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_parcel",
        "description": (
            "Get the parcel behind a geocode or reverse answer, by its parcel_id: county, the boundary's bounding "
            "box, and the buildings on it (footprint area in square metres, height when known, rooftop flag)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"parcel_id": {"type": "string", "description": "parcel_id from a geocode/reverse answer"}},
            "required": ["parcel_id"],
            "additionalProperties": False,
        },
    },
]


# -- tools: call the REST API through the mollusk package and return compact JSON for the model ----------------


def _answer(r: mollusk.GeocodeResponse) -> Dict[str, Any]:
    a = r.result
    out: Dict[str, Any] = {
        "code": a.code,
        "accuracy": a.accuracy,
        "confidence": a.confidence,
        "lat": a.lat,
        "lon": a.lon,
        "address": a.address.formatted if a.address else None,
        "parcel_id": a.parcel_id,
        "county_fips": a.county_fips,
    }
    if a.distance_m is not None:
        out["distance_m"] = a.distance_m
    if a.corrections:
        out["corrections"] = [{"field": c.field, "from": c.from_, "to": c.to} for c in a.corrections]
    if a.notes:
        out["notes"] = a.notes
    if a.candidates:
        out["candidates"] = [
            {"candidate_id": c.candidate_id, "address": c.address.formatted, "accuracy": c.accuracy}
            for c in a.candidates
        ]
    out["attribution"] = r.attribution
    return out


def _bbox(coords: List[List[List[float]]]) -> List[float]:
    xs = [p[0] for ring in coords for p in ring]
    ys = [p[1] for ring in coords for p in ring]
    return [min(xs), min(ys), max(xs), max(ys)]


def _parcel(r: mollusk.ParcelResponse) -> Dict[str, Any]:
    p = r.parcel
    return {
        "parcel_id": p.parcel_id,
        "county_fips": p.county_fips,
        "boundary_bbox": _bbox(p.geometry.coordinates) if p.geometry else None,
        "buildings": [{"area_m2": b.area_m2, "height_m": b.height_m, "rooftop": b.rooftop} for b in p.buildings],
        "notes": p.notes,
        "attribution": r.attribution,
    }


def make_tool_handlers(client: mollusk.Client) -> Dict[str, Callable[..., Dict[str, Any]]]:
    return {
        "geocode": lambda address=None, candidate_id=None: _answer(
            client.geocode(candidate_id=candidate_id) if candidate_id else client.geocode(address)
        ),
        "reverse_geocode": lambda lat, lon, inside_parcel=False: _answer(
            client.reverse(lat, lon, inside_parcel=inside_parcel)
        ),
        "get_parcel": lambda parcel_id: _parcel(client.parcel(parcel_id)),
    }


def run_tool(handlers: Dict[str, Callable[..., Dict[str, Any]]], name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """One tool_result block. API errors go back to Claude as is_error results, so it can recover."""
    try:
        if name not in handlers:
            raise ValueError(f"unknown tool {name}")
        content = json.dumps(handlers[name](**args))
        return {"type": "tool_result", "content": content}
    except (mollusk.MolluskError, ValueError, TypeError) as e:
        return {"type": "tool_result", "content": f"{type(e).__name__}: {e}", "is_error": True}


# -- the agent loop -------------------------------------------------------------------------------------------


def run_agent(
    prompt: str,
    claude: anthropic.Anthropic,
    geocoder: mollusk.Client,
    *,
    model: str = MODEL,
    log: Optional[Callable[[str], None]] = None,
) -> str:
    handlers = make_tool_handlers(geocoder)
    messages: List[Dict[str, Any]] = [{"role": "user", "content": prompt}]

    for _ in range(MAX_TURNS):
        response = claude.beta.messages.create(
            model=model,
            max_tokens=16000,
            system=SYSTEM,
            tools=TOOLS,
            messages=messages,
            output_config={"effort": "medium"},
            # If a safety classifier declines the request, the API re-runs it on a fallback model in the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        # Send the whole content back (thinking and tool_use blocks included), not just the text.
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "refusal":
            return "The request was declined."
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")

        results = []
        for block in response.content:
            if block.type == "tool_use":
                if log:
                    log(f"-> {block.name}({json.dumps(block.input)})")
                results.append({**run_tool(handlers, block.name, block.input), "tool_use_id": block.id})
        # All results of one turn go back in one user message.
        messages.append({"role": "user", "content": results})

    return "Stopped after too many tool turns."


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("prompt", nargs="?", default="Where is 10 Main St, Springfield, ZZ 00002? Describe its parcel.")
    ap.add_argument("--mock", action="store_true", help="no keys or network: scripted model, canned API answers")
    args = ap.parse_args(argv)

    if args.mock:
        from mock import FakeAnthropic, mock_mollusk_client

        claude, geocoder = FakeAnthropic(), mock_mollusk_client()
    else:
        if not os.environ.get("MOLLUSK_API_KEY"):
            print("Set MOLLUSK_API_KEY (a free test key works), or run with --mock.", file=sys.stderr)
            return 2
        claude, geocoder = anthropic.Anthropic(), mollusk.Client()

    print(run_agent(args.prompt, claude, geocoder, log=lambda s: print(s, file=sys.stderr)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
