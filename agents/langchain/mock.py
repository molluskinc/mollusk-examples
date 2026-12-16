"""Mock mode: run the agent with no keys and no network.

- `mock_http()` is a real `MolluskHTTP` whose requests.Session answers from canned JSON, so the tool code (request
  building, error handling, response trimming) runs for real.
- `FakeToolModel` is a small scripted LangChain chat model that picks tools the way a real model would for the
  demo prompts.
"""

from __future__ import annotations

import itertools
import json
import re
from typing import Any, List, Optional

import requests
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from requests.adapters import BaseAdapter

from mollusk_tools import MolluskHTTP

VERSIONS = {
    "data_version": "2026m12",
    "code_version": "0.1.0",
    "attribution": ["Public parcel, building footprint and address data"],
}
OK = {
    "code": "OK",
    "accuracy": "rooftop",
    "lat": 30.000203,
    "lon": -139.998951,
    "confidence": 0.85,
    "county_fips": "99001",
    "parcel_id": "99001.12-0034",
    "address": {"formatted": "10 Main St, Springfield, ZZ 00001", "state": "ZZ", "zip": "00001"},
}
PARCEL = {
    "parcel_id": "99001.12-0034",
    "county_fips": "99001",
    "geometry": {"type": "Polygon", "coordinates": [[[-139.9991, 30.0001], [-139.9988, 30.0003]]]},
    "buildings": [
        {"rooftop": True, "area_m2": 180.5, "height_m": 6.2, "geometry": {}},
        {"rooftop": False, "area_m2": 36.0, "height_m": None, "geometry": {}},
    ],
}


class _Adapter(BaseAdapter):
    def __init__(self) -> None:
        super().__init__()
        self.requests: List[requests.PreparedRequest] = []

    def send(self, request: requests.PreparedRequest, **kwargs: Any) -> requests.Response:
        self.requests.append(request)
        path = request.path_url
        body = json.loads(request.body) if request.body else {}
        status, data = 404, {"error": {"code": "not_found", "message": "not found"}}
        if request.headers.get("Authorization") != "Bearer mgk_test_mock":
            status, data = 401, {"error": {"code": "invalid_key", "message": "invalid key"}}
        elif path == "/v1/geocode":
            text = (body.get("address") or "").lower()
            if "main st" in text and "zz" in text:
                fixed = [{"field": "zip", "from": "00002", "to": "00001"}] if "00002" in text else []
                status, data = 200, {"result": {**OK, "corrections": fixed}, **VERSIONS}
            else:
                status, data = 200, {"result": {"code": "NO_MATCH", "confidence": 0}, **VERSIONS}
        elif path == "/v1/reverse":
            status, data = 200, {"result": {**OK, "accuracy": "inside_parcel", "distance_m": 2.4}, **VERSIONS}
        elif path == "/v1/parcels/99001.12-0034":
            status, data = 200, {"parcel": PARCEL, **VERSIONS}

        resp = requests.Response()
        resp.status_code = status
        resp._content = json.dumps({"request_id": "mock", **data}).encode()
        resp.headers["Content-Type"] = "application/json"
        resp.request, resp.url = request, request.url
        return resp

    def close(self) -> None:
        pass


def mock_http(api_key: str = "mgk_test_mock") -> MolluskHTTP:
    session = requests.Session()
    session.mount("https://", _Adapter())
    return MolluskHTTP(api_key=api_key, session=session)


_ADDRESS_RE = re.compile(r"\d+ [^,]+, [^,]+, [A-Z]{2} \d{5}")
_POINT_RE = re.compile(r"(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)")
_ids = itertools.count(1)


class FakeToolModel(BaseChatModel):
    """Scripted: geocode (or reverse) what the user gave, then fetch the parcel, then summarize."""

    @property
    def _llm_type(self) -> str:
        return "fake-tool-model"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeToolModel":
        return self

    def _generate(self, messages: List[BaseMessage], stop: Optional[List[str]] = None, **kwargs: Any) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next(messages))])

    def _next(self, messages: List[BaseMessage]) -> AIMessage:
        used = [c["name"] for m in messages if isinstance(m, AIMessage) for c in m.tool_calls]
        results = []
        for m in messages:
            if isinstance(m, ToolMessage) and m.status != "error":
                results.append(json.loads(m.content))
        if not used:
            prompt = next(m.content for m in messages if isinstance(m, HumanMessage))
            if m := _ADDRESS_RE.search(prompt):
                return _call("geocode", {"address": m.group(0)})
            if m := _POINT_RE.search(prompt):
                return _call("reverse_geocode", {"lat": float(m.group(1)), "lon": float(m.group(2))})
            return AIMessage("Give me a US address or a latitude, longitude and I will look it up.")
        last = results[-1] if results else {}
        if last.get("parcel_id") and "get_parcel" not in used:
            return _call("get_parcel", {"parcel_id": last["parcel_id"]})
        errors = [m.content for m in messages if isinstance(m, ToolMessage) and m.status == "error"]
        return AIMessage(_summary(results, errors))


def _call(name: str, args: dict) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"call_{next(_ids)}", "type": "tool_call"}])


def _summary(results: List[dict], errors: List[str]) -> str:
    if not results:
        return "The lookup failed: " + "; ".join(errors)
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
