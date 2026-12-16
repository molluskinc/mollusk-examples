"""Mollusk Geocoder as LangChain tools, over plain HTTP (requests), no SDK.

    from mollusk_tools import make_tools
    tools = make_tools()                 # key from MOLLUSK_API_KEY
    llm = chat_model.bind_tools(tools)   # any LangChain chat model that supports tool calling

Each tool returns compact JSON for the model: the point, the match code and accuracy, the parcel_id, and the
attribution lines to show with the results. HTTP errors become ToolException, which LangChain hands back to the
model as the tool's answer, so the model can correct itself.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests
from langchain_core.tools import BaseTool, ToolException, tool

BASE_URL = os.environ.get("MOLLUSK_BASE_URL", "https://geocoder.mollusk.io")
TIMEOUT = 30


class MolluskHTTP:
    """A tiny REST client: Bearer key, JSON bodies (addresses never go in a URL), errors as ToolException."""

    def __init__(
        self, api_key: Optional[str] = None, base_url: str = BASE_URL, session: Optional[requests.Session] = None
    ) -> None:
        self.api_key = api_key or os.environ.get("MOLLUSK_API_KEY")
        if not self.api_key:
            raise ValueError("set MOLLUSK_API_KEY (a free test key works: https://accounts.mollusk.io)")
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()

    def call(self, method: str, path: str, body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        try:
            r = self.session.request(
                method,
                self.base_url + path,
                json=body,
                headers={"Authorization": f"Bearer {self.api_key}", "User-Agent": "mollusk-examples-langchain"},
                timeout=TIMEOUT,
            )
        except requests.RequestException as e:
            raise ToolException(f"network error: {e}") from e
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code >= 400:
            err = data.get("error") or {}
            raise ToolException(f"HTTP {r.status_code} {err.get('code', '')}: {err.get('message', r.reason)}")
        return data


def _answer(data: Dict[str, Any]) -> str:
    a = data["result"]
    out = {k: a.get(k) for k in ("code", "accuracy", "confidence", "lat", "lon", "parcel_id", "county_fips")}
    out["address"] = (a.get("address") or {}).get("formatted")
    for k in ("distance_m", "corrections", "notes"):
        if a.get(k):
            out[k] = a[k]
    if a.get("candidates"):
        out["candidates"] = [
            {"candidate_id": c["candidate_id"], "address": c["address"].get("formatted"), "accuracy": c["accuracy"]}
            for c in a["candidates"]
        ]
    out["attribution"] = data.get("attribution", [])
    return json.dumps(out)


def _bbox(coords: List[List[List[float]]]) -> List[float]:
    xs = [p[0] for ring in coords for p in ring]
    ys = [p[1] for ring in coords for p in ring]
    return [min(xs), min(ys), max(xs), max(ys)]


def make_tools(http: Optional[MolluskHTTP] = None) -> List[BaseTool]:
    http = http or MolluskHTTP()

    @tool
    def geocode(address: Optional[str] = None, candidate_id: Optional[str] = None) -> str:
        """Find the point (lat, lon) of one US address, with its match code, accuracy, standardized address,
        corrections and the parcel_id of its parcel. Pass the address as one line, e.g. '10 Main St, Springfield,
        ZZ 00001', or candidate_id alone to pick a candidate of an AMBIGUOUS answer."""
        body = {"candidate_id": candidate_id} if candidate_id else {"address": address}
        if not any(body.values()):
            raise ToolException("pass address or candidate_id")
        return _answer(http.call("POST", "/v1/geocode", body))

    @tool
    def reverse_geocode(lat: float, lon: float, inside_parcel: bool = False) -> str:
        """Find the US address at a latitude/longitude: the nearest address, or with inside_parcel=true the address
        of the parcel the point falls in. Returns distance_m from the point to the answer."""
        body: Dict[str, Any] = {"lat": lat, "lon": lon}
        if inside_parcel:
            body["inside_parcel"] = True
        return _answer(http.call("POST", "/v1/reverse", body))

    @tool
    def get_parcel(parcel_id: str) -> str:
        """Get a parcel by the parcel_id of a geocode or reverse answer: county, the boundary's bounding box and
        its buildings (footprint area in square metres, height when known, rooftop flag)."""
        data = http.call("GET", "/v1/parcels/" + quote(parcel_id, safe=""))
        p = data["parcel"]
        return json.dumps(
            {
                "parcel_id": p["parcel_id"],
                "county_fips": p.get("county_fips"),
                "boundary_bbox": _bbox(p["geometry"]["coordinates"]) if p.get("geometry") else None,
                "buildings": [
                    {"area_m2": b.get("area_m2"), "height_m": b.get("height_m"), "rooftop": b.get("rooftop")}
                    for b in p.get("buildings", [])
                ],
                "attribution": data.get("attribution", []),
            }
        )

    tools = [geocode, reverse_geocode, get_parcel]
    for t in tools:
        t.handle_tool_error = True  # a ToolException goes back to the model as the tool's answer
    return tools
