import pytest
from fakes import Clock, FakeApi

from mollusk_bulk import ApiError, BulkClient, geocode_item, result_row


def client(api, clock=None):
    clock = clock or Clock()
    return BulkClient("mgk_test_x", post=api, sleep=clock.sleep, clock=clock)


def test_geocode_item():
    assert geocode_item(address=" 10 Main St ") == {"address": "10 Main St"}
    assert geocode_item(street="10 Main St", zip=1234.0) == {"street": "10 Main St", "zip": "1234"}
    assert geocode_item(address="x", street="y") == {"address": "x"}
    assert geocode_item(state="TX") is None
    assert geocode_item() is None


def test_stream_order_chunks_and_pacing():
    api, clock = FakeApi(rate=100), Clock()
    c = client(api, clock)
    rows = [(f"k{i}", geocode_item(address=f"{i} Main St") if i % 10 else None) for i in range(500)]
    out = list(c.geocode_stream(rows))
    assert [k for k, _ in out] == [f"k{i}" for i in range(500)]
    assert out[0][1]["error"] == "empty_input" and out[1][1]["code"] == "OK"
    assert out[1][1]["data_version"] == "2026m12d"
    sizes = [len(call["payload"]["addresses"]) for call in api.calls]
    assert sizes[0] == 20 and max(sizes) == 200 and sum(sizes) == 450  # two seconds of the key's rate
    assert api.calls[0]["headers"]["Authorization"] == "Bearer mgk_test_x"
    assert clock.now >= (450 - 20 - 200) / 100 - 0.01  # paced to 100/s after a burst


def test_429_waits_retry_after():
    api, clock = (
        FakeApi(script=[(429, {"retry-after": "3"}, {"error": {"code": "rate_limited", "message": "x"}})]),
        Clock(),
    )
    out = list(client(api, clock).geocode_stream([("a", {"address": "1 A St"})]))
    assert out[0][1]["code"] == "OK" and 3.0 in clock.slept


def test_not_answered_resent_once():
    first = {
        "request_id": "r",
        "data_version": "d",
        "attribution": ["a"],
        "results": [
            {"index": 0, "id": "0", "error": {"code": "not_answered", "message": "late"}},
            {"index": 1, "id": "1", "code": "OK", "confidence": 1, "lat": 1, "lon": 2},
        ],
    }
    api = FakeApi(script=[(200, {}, first)])
    out = list(client(api).geocode_stream([("a", {"address": "1 A St"}), ("b", {"address": "2 B St"})]))
    assert [k for k, _ in out] == ["a", "b"] and out[0][1]["code"] == "OK"
    assert [it["id"] for it in api.calls[1]["payload"]["addresses"]] == ["0"]


def test_fatal_error_raises():
    api = FakeApi(script=[(402, {}, {"error": {"code": "quota_exceeded", "message": "used"}})])
    with pytest.raises(ApiError) as ei:
        list(client(api).geocode_stream([("a", {"address": "1 A St"})]))
    assert ei.value.code == "quota_exceeded"


def test_result_row_error():
    row = result_row({"index": 0, "error": {"code": "bad_request", "message": "x"}})
    assert row["error"] == "bad_request" and row["code"] is None
