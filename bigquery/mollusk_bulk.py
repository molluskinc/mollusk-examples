"""A small client of the Mollusk Geocoder bulk endpoints, shared by the BigQuery script and the remote function.

Standard library only. It follows the API's rules (https://geocoder.mollusk.io/openapi.yaml):
- at most 1,000 items and 1 MB a call;
- a call of n items spends n of the key's calls a second (X-RateLimit-Limit), and a call larger than two seconds
  of the rate makes the key wait, so calls hold at most 2 x rate items and are paced to the rate;
- 429 comes with Retry-After; a 5xx (or a 502/504 of the load balancer) is retried once;
- an item with error not_answered or internal was not counted: send it again.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

BASE_URL = "https://geocoder.mollusk.io"
MAX_ITEMS = 1000
MAX_BODY_BYTES = 900_000
DEFAULT_RATE = 10  # the free plan's rate, used until the first answer gives X-RateLimit-Limit
USER_AGENT = "mollusk-examples-bigquery/1"

# The columns this example writes for each address. Names match the API's fields.
RESULT_COLUMNS: List[Tuple[str, str]] = [
    ("code", "STRING"),
    ("accuracy", "STRING"),
    ("confidence", "FLOAT64"),
    ("lat", "FLOAT64"),
    ("lon", "FLOAT64"),
    ("formatted", "STRING"),
    ("house_number", "STRING"),
    ("street", "STRING"),
    ("city", "STRING"),
    ("state", "STRING"),
    ("zip", "STRING"),
    ("county_fips", "STRING"),
    ("parcel_id", "STRING"),
    ("mollusk_parcel_id", "STRING"),
    ("notes", "STRING"),  # comma-separated codes
    ("error", "STRING"),  # bad_request, not_answered, internal: the item was not answered (not counted)
    ("data_version", "STRING"),
]


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after: Optional[float] = None) -> None:
        super().__init__(f"HTTP {status} {code}: {message}")
        self.status = status
        self.code = code
        self.retry_after = retry_after


HttpPost = Callable[[str, Dict[str, str], bytes], Tuple[int, Dict[str, str], bytes]]


def urllib_post(url: str, headers: Dict[str, str], body: bytes) -> Tuple[int, Dict[str, str], bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def clean(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    return text or None


def geocode_item(
    address: Any = None, street: Any = None, city: Any = None, state: Any = None, zip: Any = None
) -> Optional[Dict[str, str]]:
    """The API item for one row, or None when there is nothing to look up (do not send it: it would count)."""
    item = {
        k: v
        for k, v in (
            ("address", clean(address)),
            ("street", clean(street)),
            ("city", clean(city)),
            ("state", clean(state)),
            ("zip", clean(zip)),
        )
        if v is not None
    }
    if "address" in item and "street" in item:
        del item["street"]  # the API takes one or the other
    if not any(k in item for k in ("address", "street", "zip", "city")):
        return None
    return item


def result_row(result: Dict[str, Any], data_version: str = "") -> Dict[str, Any]:
    """One bulk result (an answer's fields, or error) as a flat row of RESULT_COLUMNS."""
    err = result.get("error") or {}
    addr = result.get("address") or {}
    return {
        "code": result.get("code"),
        "accuracy": result.get("accuracy"),
        "confidence": result.get("confidence"),
        "lat": result.get("lat"),
        "lon": result.get("lon"),
        "formatted": addr.get("formatted"),
        "house_number": addr.get("house_number"),
        "street": addr.get("street"),
        "city": addr.get("city"),
        "state": addr.get("state"),
        "zip": addr.get("zip"),
        "county_fips": result.get("county_fips"),
        "parcel_id": result.get("parcel_id"),
        "mollusk_parcel_id": result.get("mollusk_parcel_id"),
        "notes": ",".join(result.get("notes") or []) or None,
        "error": err.get("code"),
        "data_version": data_version or None,
    }


class BulkClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = BASE_URL,
        post: HttpPost = urllib_post,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        max_429_retries: int = 20,
    ) -> None:
        if not api_key:
            raise ValueError("No API key: set MOLLUSK_API_KEY.")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.post = post
        self.sleep = sleep
        self.clock = clock
        self.max_429_retries = max_429_retries
        self.rate = DEFAULT_RATE
        self.tokens = float(2 * DEFAULT_RATE)
        self._t = clock()
        self.data_version = ""
        self.attribution: List[str] = []
        self.quota_remaining: Optional[int] = None

    # -- pacing (a token bucket of two seconds of the key's rate) --------------------------------------------

    @property
    def chunk_size(self) -> int:
        return max(1, min(MAX_ITEMS, 2 * self.rate))

    def _refill(self) -> None:
        now = self.clock()
        self.tokens = min(2.0 * self.rate, self.tokens + (now - self._t) * self.rate)
        self._t = now

    def _pace(self, n: int) -> None:
        self._refill()
        need = min(float(n), 2.0 * self.rate)
        if self.tokens < need:
            self.sleep((need - self.tokens) / self.rate)
            self._refill()
        self.tokens -= n

    # -- calls ------------------------------------------------------------------------------------------------

    def call(self, path: str, payload: Dict[str, Any], n_items: int, pace: bool = True) -> Dict[str, Any]:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        tries_429, retried_5xx = 0, False
        while True:
            if pace:
                self._pace(n_items)
            status, hdrs, raw = self.post(self.base_url + path, headers, body)
            rate = hdrs.get("x-ratelimit-limit")
            if rate and rate.isdigit() and int(rate) > 0:
                self.rate = int(rate)
            rem = hdrs.get("x-quota-remaining")
            if rem and rem.isdigit():
                self.quota_remaining = int(rem)
            if 200 <= status < 300:
                data = json.loads(raw.decode("utf-8"))
                self.data_version = data.get("data_version") or self.data_version
                self.attribution = data.get("attribution") or self.attribution
                return data
            code, message = "", raw[:200].decode("utf-8", "replace")
            try:
                err = json.loads(raw.decode("utf-8"))["error"]
                code, message = err.get("code", ""), err.get("message", "")
            except (ValueError, KeyError, TypeError):
                pass
            retry_after = _float(hdrs.get("retry-after"))
            if status == 429 and tries_429 < self.max_429_retries:
                tries_429 += 1
                self.tokens = min(self.tokens, 0.0)
                self.sleep(retry_after if retry_after is not None else 1.0)
                continue
            if status >= 500 and not retried_5xx:
                retried_5xx = True
                self.sleep(retry_after if retry_after is not None else 2.0)
                continue
            raise ApiError(status, code or "http_error", message, retry_after)

    def geocode_bulk(self, items: List[Dict[str, Any]], pace: bool = True) -> List[Dict[str, Any]]:
        """Geocodes items (each with an "id") and returns one result per item, in order, resending once the
        items the API marks not_answered or internal."""
        by_id: Dict[str, Dict[str, Any]] = {}
        todo = items
        for attempt in range(2):
            data = self.call("/v1/geocode/bulk", {"addresses": todo}, len(todo), pace=pace)
            again = []
            for res, sent in zip(data["results"], todo):
                rid = str(res.get("id", sent["id"]))
                if attempt == 0 and (res.get("error") or {}).get("code") in ("not_answered", "internal"):
                    again.append(sent)
                else:
                    by_id[rid] = res
            if not again:
                break
            todo = again
        return [by_id.get(str(it["id"]), {"error": {"code": "not_answered"}}) for it in items]

    def geocode_stream(
        self, rows: Iterable[Tuple[str, Optional[Dict[str, Any]]]]
    ) -> Iterator[Tuple[str, Dict[str, Any]]]:
        """rows: (key, item or None). Yields (key, result row) for every input row, in input order, in calls
        sized to the rate. A None item (nothing to look up) is not sent and gets error empty_input."""
        pending: List[Tuple[str, Optional[Dict[str, Any]]]] = []
        n_items, size = 0, 0
        for key, item in rows:
            if item is not None:
                n = len(json.dumps(item)) + 16
                if n_items and (n_items >= self.chunk_size or size + n > MAX_BODY_BYTES):
                    yield from self._flush(pending)
                    pending, n_items, size = [], 0, 0
                n_items += 1
                size += n
            pending.append((key, item))
        if pending:
            yield from self._flush(pending)

    def _flush(self, pending: List[Tuple[str, Optional[Dict[str, Any]]]]) -> Iterator[Tuple[str, Dict[str, Any]]]:
        items = [dict(item, id=str(i)) for i, (_key, item) in enumerate(pending) if item is not None]
        results = dict(zip((it["id"] for it in items), self.geocode_bulk(items))) if items else {}
        for i, (key, item) in enumerate(pending):
            if item is None:
                yield key, result_row({"error": {"code": "empty_input"}})
            else:
                yield key, result_row(results[str(i)], self.data_version)


def _float(v: Optional[str]) -> Optional[float]:
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None
