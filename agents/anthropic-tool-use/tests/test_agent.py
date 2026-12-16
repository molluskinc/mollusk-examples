import json

import agent
import mock


def test_geocode_then_parcel():
    claude = mock.FakeAnthropic()
    out = agent.run_agent(
        "Where is 10 Main St, Springfield, ZZ 00002? Describe its parcel.", claude, mock.mock_mollusk_client()
    )
    assert mock.last_tool_names(claude) == ["geocode", "get_parcel"]
    assert "30.000203, -139.998951" in out
    assert "corrected from 00002 to 00001" in out
    assert "2 buildings (180.5 m2, 36.0 m2)" in out
    assert "Public parcel, building footprint and address data" in out


def test_request_shape():
    claude = mock.FakeAnthropic()
    agent.run_agent("10 Main St, Springfield, ZZ 00001", claude, mock.mock_mollusk_client(), model="claude-sonnet-5-5")
    first, second = mock.calls(claude)[:2]
    assert first["model"] == "claude-sonnet-5-5"
    assert {t["name"] for t in first["tools"]} == {"geocode", "reverse_geocode", "get_parcel"}
    assert "temperature" not in first and "thinking" not in first
    # the tool results of one turn come back in one user message, matched by id
    results = second["messages"][-1]
    assert results["role"] == "user"
    assert [r["type"] for r in results["content"]] == ["tool_result"]
    assert results["content"][0]["tool_use_id"].startswith("toolu_mock_")


def test_reverse():
    claude = mock.FakeAnthropic()
    out = agent.run_agent("What is at 30.0002, -139.9989?", claude, mock.mock_mollusk_client())
    assert mock.last_tool_names(claude) == ["reverse_geocode", "get_parcel"]
    assert "10 Main St, Springfield, ZZ 00001" in out


def test_no_match():
    out = agent.run_agent("1 Nowhere Rd, Faketown, ZZ 00009", mock.FakeAnthropic(), mock.mock_mollusk_client())
    assert out == "No match (NO_MATCH)."


def test_tool_errors_go_back_to_the_model():
    handlers = agent.make_tool_handlers(mock.mock_mollusk_client())
    r = agent.run_tool(handlers, "get_parcel", {"parcel_id": "nope"})
    assert r["is_error"] is True and "NotFoundError" in r["content"]
    r = agent.run_tool(handlers, "no_such_tool", {})
    assert r["is_error"] is True


def test_tool_output_is_compact_json():
    handlers = agent.make_tool_handlers(mock.mock_mollusk_client())
    a = json.loads(agent.run_tool(handlers, "geocode", {"address": "10 Main St, Springfield, ZZ 00001"})["content"])
    assert a["code"] == "OK" and a["accuracy"] == "rooftop" and a["parcel_id"] == "99001.12-0034"
    p = json.loads(agent.run_tool(handlers, "get_parcel", {"parcel_id": a["parcel_id"]})["content"])
    assert p["boundary_bbox"] == [-139.9991, 30.0001, -139.9988, 30.0003]
    assert "geometry" not in json.dumps(p["buildings"])


def test_cli_mock(capsys):
    assert agent.main(["--mock"]) == 0
    assert "rooftop accuracy" in capsys.readouterr().out
