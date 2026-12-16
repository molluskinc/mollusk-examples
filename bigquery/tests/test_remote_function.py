import json

from fakes import Clock, FakeApi
from main import handle

from mollusk_bulk import BulkClient


def client(api):
    clock = Clock()
    return BulkClient("mgk_test_x", post=api, sleep=clock.sleep, clock=clock, max_429_retries=1)


def test_replies_in_order_with_nulls_for_empty():
    api = FakeApi()
    body, status = handle({"calls": [["10 Main St"], [None], ["  "], ["9 NOMATCH Rd"]]}, client(api))
    assert status == 200
    r = body["replies"]
    assert len(r) == 4 and r[1] is None and r[2] is None
    assert json.loads(r[0])["code"] == "OK" and "id" not in json.loads(r[0])
    assert json.loads(r[3])["code"] == "NO_MATCH"
    assert len(api.calls[0]["payload"]["addresses"]) == 2  # empty addresses are not sent


def test_rate_limited_becomes_429_for_bigquery_to_retry():
    err = (429, {"retry-after": "1"}, {"error": {"code": "rate_limited", "message": "slow"}})
    body, status = handle({"calls": [["10 Main St"]]}, client(FakeApi(script=[err, err])))
    assert status == 429 and "rate_limited" in body["errorMessage"]


def test_refused_key_fails_the_query_with_reason():
    err = (401, {}, {"error": {"code": "invalid_key", "message": "bad key"}})
    body, status = handle({"calls": [["10 Main St"]]}, client(FakeApi(script=[err])))
    assert status == 400 and "invalid_key" in body["errorMessage"]


def test_bad_request_body():
    assert handle({}, client(FakeApi()))[1] == 400
