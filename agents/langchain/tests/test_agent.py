import json

import pytest
from langchain_core.tools import ToolException

import agent
import mock
from mollusk_tools import MolluskHTTP, make_tools


def test_geocode_then_parcel():
    http = mock.mock_http()
    out = agent.run_agent("Where is 10 Main St, Springfield, ZZ 00002?", mock.FakeToolModel(), make_tools(http))
    assert "30.000203, -139.998951 (OK, rooftop accuracy)" in out
    assert "corrected from 00002 to 00001" in out
    assert "2 buildings (180.5 m2, 36.0 m2)" in out
    assert "Public parcel, building footprint and address data" in out
    sent = http.session.get_adapter("https://").requests
    assert [(r.method, r.path_url) for r in sent] == [("POST", "/v1/geocode"), ("GET", "/v1/parcels/99001.12-0034")]
    # the address travels in the JSON body, never in the URL
    assert json.loads(sent[0].body) == {"address": "10 Main St, Springfield, ZZ 00002"}
    assert sent[0].headers["Authorization"] == "Bearer mgk_test_mock"


def test_reverse():
    out = agent.run_agent("What is at 30.0002, -139.9989?", mock.FakeToolModel(), make_tools(mock.mock_http()))
    assert out.startswith("10 Main St, Springfield, ZZ 00001 is at")


def test_tool_errors_go_back_to_the_model():
    out = agent.run_agent("10 Main St, Springfield, ZZ 00001", mock.FakeToolModel(), make_tools(mock.mock_http("bad")))
    assert out == "The lookup failed: HTTP 401 invalid_key: invalid key"


def test_tool_schemas():
    tools = {t.name: t for t in make_tools(mock.mock_http())}
    assert set(tools) == {"geocode", "reverse_geocode", "get_parcel"}
    assert set(tools["reverse_geocode"].args) == {"lat", "lon", "inside_parcel"}
    assert tools["get_parcel"].args["parcel_id"]["type"] == "string"


def test_parcel_output_is_compact():
    tools = {t.name: t for t in make_tools(mock.mock_http())}
    p = json.loads(tools["get_parcel"].invoke({"parcel_id": "99001.12-0034"}))
    assert p["boundary_bbox"] == [-139.9991, 30.0001, -139.9988, 30.0003]
    assert "geometry" not in json.dumps(p)


def test_http_errors_raise_tool_exception():
    with pytest.raises(ToolException, match="HTTP 404 not_found"):
        mock.mock_http().call("GET", "/v1/parcels/nope")


def test_missing_key(monkeypatch):
    monkeypatch.delenv("MOLLUSK_API_KEY", raising=False)
    with pytest.raises(ValueError, match="MOLLUSK_API_KEY"):
        MolluskHTTP()


def test_cli_mock(capsys):
    assert agent.main(["--mock"]) == 0
    assert "rooftop accuracy" in capsys.readouterr().out
