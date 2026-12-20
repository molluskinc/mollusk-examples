"""A fake /v1/geocode/bulk for --mock runs and the tests: a real ``mollusk.Client`` whose HTTP transport answers
from this file, so the request building and response parsing of the script run for real.

Every answer is invented. The points are placed in the invented test area around 30 N, 140 W (open Pacific, the
same area the API's test keys use), so a mock point can never be mistaken for a real location. Which rows get
which answer depends only on the row's position, never on its address:

- every 25th item: NO_MATCH (no point)
- every 40th item: APPROXIMATE, accuracy zip
- every 50th item: not_answered the first time it is sent, answered the second time
- every other item: OK, accuracy rooftop
"""

from __future__ import annotations

import json
from typing import Dict

import httpx
import mollusk

VERSIONS = {
    "data_version": "mock",
    "code_version": "mock",
    "attribution": ["MOCK: invented answers for a demo, not geocoding results"],
}


class MockServer:
    def __init__(self) -> None:
        self.seen: Dict[str, int] = {}
        self.calls = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path != "/v1/geocode/bulk" or request.method != "POST":
            return httpx.Response(404, json={"error": {"code": "not_found", "message": "mock"}, "request_id": "mock"})
        self.calls += 1
        items = json.loads(request.content)["addresses"]
        results = [self.answer(i, x) for i, x in enumerate(items)]
        return httpx.Response(200, json={"request_id": f"mock-{self.calls}", "results": results, **VERSIONS})

    def answer(self, index: int, item: dict) -> dict:
        key = str(item["id"])
        n = int("".join(ch for ch in key if ch.isdigit()) or 0)
        self.seen[key] = self.seen.get(key, 0) + 1
        base = {"index": index, "id": item["id"]}
        if n % 50 == 0 and self.seen[key] == 1:
            return {**base, "error": {"code": "not_answered", "message": "mock: not answered in time, send again"}}
        if n % 25 == 0:
            return {**base, "code": "NO_MATCH", "confidence": 0}
        lat = round(30.0 + (n % 20) * 0.01, 6)
        lon = round(-140.0 + (n // 20) * 0.01, 6)
        formatted = f"MOCK {item.get('street') or item.get('address', '')}, {item.get('city', '')}, ZZ 00001"
        address = {"formatted": formatted, "state": "ZZ", "zip": "00001"}
        point = {"lat": lat, "lon": lon, "address": address}
        if n % 40 == 0:
            return {**base, "code": "APPROXIMATE", "accuracy": "zip", "confidence": 0.3, **point}
        return {**base, "code": "OK", "accuracy": "rooftop", "confidence": 0.9, **point}


def mock_client(server: MockServer | None = None) -> mollusk.Client:
    transport = httpx.MockTransport(server or MockServer())
    return mollusk.Client(
        api_key="mgk_test_mock",
        base_url="https://mock.invalid",
        max_retries=0,
        http_client=httpx.Client(transport=transport, base_url="https://mock.invalid"),
    )
