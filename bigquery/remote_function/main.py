"""EXAMPLE CODE, DEPLOYED AND RUN BY YOU: a Cloud Run function that serves a BigQuery remote function by calling
the Mollusk Geocoder bulk API with your API key. Mollusk does not host or operate it.

BigQuery sends {"calls": [[address], [address], ...]} and expects {"replies": [...]} in the same order, or
{"errorMessage": "..."}. Each reply is the API's answer object as JSON text (code, accuracy, lat, lon, confidence,
address.formatted, notes, ...), or null for an empty address (not sent, not counted).

Every non-empty address is one record of your plan, each time a query calls the function.

The key comes from the environment variable MOLLUSK_API_KEY; mount it from Secret Manager
(gcloud ... --set-secrets=MOLLUSK_API_KEY=mollusk-api-key:latest), never in code or in the SQL.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mollusk_bulk import MAX_ITEMS, ApiError, BulkClient  # noqa: E402

# Wait in-process for a short Retry-After; for a longer one, answer 429 so that BigQuery retries the request.
MAX_INLINE_RETRIES = 3


def handle(request_json: Dict[str, Any], client: BulkClient) -> Tuple[Dict[str, Any], int]:
    """The pure logic: the BigQuery request body -> (response body, HTTP status)."""
    calls = request_json.get("calls")
    if not isinstance(calls, list):
        return {"errorMessage": "no calls in the request"}, 400
    replies: List[Optional[str]] = [None] * len(calls)
    items: List[Dict[str, Any]] = []
    for i, args in enumerate(calls):
        address = args[0] if isinstance(args, list) and args else None
        if isinstance(address, str) and address.strip():
            items.append({"id": str(i), "address": address.strip()})
    try:
        for start in range(0, len(items), MAX_ITEMS):
            chunk = items[start : start + MAX_ITEMS]
            for item, res in zip(chunk, client.geocode_bulk(chunk)):
                res = {k: v for k, v in res.items() if k not in ("index", "id")}
                replies[int(item["id"])] = json.dumps(res, separators=(",", ":"))
    except ApiError as e:
        if e.status in (429, 500, 502, 503, 504):
            return {"errorMessage": str(e)}, e.status  # BigQuery retries these
        return {"errorMessage": str(e)}, 400  # a refused key or an exhausted month: fail the query, say why
    return {"replies": replies}, 200


def make_client() -> BulkClient:
    client = BulkClient(os.environ.get("MOLLUSK_API_KEY", ""), max_429_retries=MAX_INLINE_RETRIES)
    return client


try:  # functions-framework is there on Cloud Run; the tests import handle() without it
    import functions_framework

    @functions_framework.http
    def mollusk_geocode(request):  # the entry point
        body, status = handle(request.get_json(silent=True) or {}, make_client())
        return (json.dumps(body), status, {"Content-Type": "application/json"})

except ImportError:  # pragma: no cover
    pass
