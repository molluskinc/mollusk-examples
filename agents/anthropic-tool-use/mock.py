"""Mock mode: run the agent with no keys and no network.

- `mock_mollusk_client()` is a real `mollusk.Client` whose HTTP transport answers from canned JSON, so the tool
  code (request building, response parsing) runs for real.
- `FakeAnthropic` stands in for `anthropic.Anthropic`: a small scripted "model" that picks tools the way Claude
  would for the demo prompts, and returns real SDK message objects.
"""

from __future__ import annotations

import itertools
import json
import re
from typing import Any, Dict, List, Optional

import httpx
import mollusk
from anthropic.types.beta import BetaMessage

ATTRIBUTION = ["Public parcel, building footprint and address data"]
VERSIONS = {"data_version": "2026m12", "code_version": "0.1.0", "attribution": ATTRIBUTION}
ADDRESS = {
    "house_number": "10",
    "street": "Main St",
    "city": "Springfield",
    "state": "ZZ",
    "zip": "00001",
    "formatted": "10 Main St, Springfield, ZZ 00001",
}
OK = {
    "code": "OK",
    "accuracy": "rooftop",
    "lat": 30.000203,
    "lon": -139.998951,
    "confidence": 0.85,
    "county_fips": "99001",
    "parcel_id": "99001.12-0034",
    "address": ADDRESS,
}
PARCEL = {
    "parcel_id": "99001.12-0034",
    "county_fips": "99001",
    "geometry": {
        "type": "Polygon",
        "coordinates": [[[-139.9991, 30.0001], [-139.9988, 30.0001], [-139.9988, 30.0003], [-139.9991, 30.0003]]],
    },
    "buildings": [
        {
            "rooftop": True,
            "area_m2": 180.5,
            "height_m": 6.2,
            "confidence": 0.93,
            "geometry": {"type": "Polygon", "coordinates": [[[-139.99903, 30.00014], [-139.99887, 30.00026]]]},
        },
        {
            "rooftop": False,
            "area_m2": 36,
            "height_m": None,
            "confidence": None,
            "geometry": {"type": "Polygon", "coordinates": [[[-139.99908, 30.00022], [-139.99904, 30.00028]]]},
        },
    ],
}


def _handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    body = json.loads(request.content) if request.content else {}
    rid = {"request_id": "mock"}
    if path == "/v1/geocode":
        text = (body.get("address") or "").lower()
        if "main st" in text and "zz" in text:
            fixed = [{"field": "zip", "from": "00002", "to": "00001"}] if "00002" in text else []
            return httpx.Response(200, json={**rid, "result": {**OK, "corrections": fixed}, **VERSIONS})
        return httpx.Response(200, json={**rid, "result": {"code": "NO_MATCH", "confidence": 0}, **VERSIONS})
    if path == "/v1/reverse":
        result = {**OK, "accuracy": "inside_parcel", "confidence": 1, "distance_m": 2.4}
        return httpx.Response(200, json={**rid, "result": result, **VERSIONS})
    if path.startswith("/v1/parcels/"):
        if path.endswith("99001.12-0034"):
            return httpx.Response(200, json={**rid, "parcel": PARCEL, **VERSIONS})
        return httpx.Response(404, json={"error": {"code": "not_found", "message": "no such parcel"}, **rid})
    return httpx.Response(404, json={"error": {"code": "not_found", "message": path}, **rid})


def mock_mollusk_client() -> mollusk.Client:
    return mollusk.Client(api_key="mgk_test_mock", http_client=httpx.Client(transport=httpx.MockTransport(_handler)))


# -- scripted model -------------------------------------------------------------------------------------------

_ADDRESS_RE = re.compile(r"\d+ [^,]+, [^,]+, [A-Z]{2} \d{5}")
_POINT_RE = re.compile(r"(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)")


def _blocks(content: Any) -> List[Dict[str, Any]]:
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b if isinstance(b, dict) else b.model_dump() for b in content]


class _FakeMessages:
    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []
        self._ids = itertools.count(1)

    def create(self, **kwargs: Any) -> BetaMessage:
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        messages = kwargs["messages"]
        used = [
            b["name"]
            for m in messages
            if m["role"] == "assistant"
            for b in _blocks(m["content"])
            if b["type"] == "tool_use"
        ]
        results = [
            json.loads(b["content"])
            for m in messages
            if m["role"] == "user"
            for b in _blocks(m["content"])
            if b["type"] == "tool_result" and not b.get("is_error")
        ]

        if not used:
            prompt = messages[0]["content"]
            if m := _ADDRESS_RE.search(prompt):
                return self._tool("geocode", {"address": m.group(0)})
            if m := _POINT_RE.search(prompt):
                return self._tool("reverse_geocode", {"lat": float(m.group(1)), "lon": float(m.group(2))})
            return self._text("Give me a US address or a latitude, longitude and I will look it up.")

        last = results[-1] if results else {}
        if last.get("parcel_id") and "get_parcel" not in used:
            return self._tool("get_parcel", {"parcel_id": last["parcel_id"]})
        return self._text(self._summary(results))

    @staticmethod
    def _summary(results: List[Dict[str, Any]]) -> str:
        if not results:
            return "The lookup failed."
        a = results[0]
        if a.get("code") != "OK":
            return f"No match ({a.get('code')})."
        lines = [f"{a['address']} is at {a['lat']}, {a['lon']} ({a['code']}, {a['accuracy']} accuracy)."]
        for c in a.get("corrections", []):
            lines.append(f"The {c['field']} was corrected from {c['from']} to {c['to']}.")
        if len(results) > 1:
            p = results[1]
            areas = ", ".join(f"{b['area_m2']} m2" for b in p["buildings"])
            lines.append(f"Parcel {p['parcel_id']} has {len(p['buildings'])} buildings ({areas}).")
        lines.append("Data: " + "; ".join(a.get("attribution", [])))
        return " ".join(lines)

    def _message(self, content: List[Dict[str, Any]], stop_reason: str) -> BetaMessage:
        return BetaMessage.model_construct(
            id=f"msg_mock_{next(self._ids)}",
            type="message",
            role="assistant",
            model="mock",
            content=[_block(c) for c in content],
            stop_reason=stop_reason,
            stop_sequence=None,
        )

    def _tool(self, name: str, args: Dict[str, Any]) -> BetaMessage:
        block = {"type": "tool_use", "id": f"toolu_mock_{next(self._ids)}", "name": name, "input": args}
        return self._message([block], "tool_use")

    def _text(self, text: str) -> BetaMessage:
        return self._message([{"type": "text", "text": text}], "end_turn")


def _block(c: Dict[str, Any]) -> Any:
    from anthropic.types.beta import BetaTextBlock, BetaToolUseBlock

    cls = BetaToolUseBlock if c["type"] == "tool_use" else BetaTextBlock
    return cls.model_construct(**c)


class _FakeBeta:
    def __init__(self) -> None:
        self.messages = _FakeMessages()


class FakeAnthropic:
    """Duck-types the part of `anthropic.Anthropic` the agent uses: `.beta.messages.create(...)`."""

    def __init__(self) -> None:
        self.beta = _FakeBeta()


def calls(fake: FakeAnthropic) -> List[Dict[str, Any]]:
    return fake.beta.messages.calls


def last_tool_names(fake: FakeAnthropic) -> Optional[List[str]]:
    return [
        b["name"]
        for m in calls(fake)[-1]["messages"]
        if m["role"] == "assistant"
        for b in _blocks(m["content"])
        if b["type"] == "tool_use"
    ]
