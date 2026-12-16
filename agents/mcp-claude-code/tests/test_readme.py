"""Checks the MCP walkthrough: the command and config match the server, hold no secrets, and the server answers."""

import csv
import json
import os
import re
import urllib.error
import urllib.request

import pytest

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
URL = "https://mcp.mollusk.io/mcp"
README = open(os.path.join(HERE, "README.md"), encoding="utf-8").read()


def test_add_command():
    assert f"claude mcp add --transport http mollusk {URL} --scope user" in README


def test_mcp_json_block():
    block = re.search(r"```json\n(.*?)```", README, re.S).group(1)
    assert json.loads(block) == {"mcpServers": {"mollusk": {"type": "http", "url": URL}}}


def test_no_secrets():
    for pattern in (r"mgk_(live|test)_\w", r"sk-ant-", r"--header", r"Bearer \w", r"-H \""):
        assert not re.search(pattern, README), pattern


def test_samples_are_referenced_and_parse():
    for name in ("addresses.csv", "leads.csv", "points.csv"):
        assert f"samples/{name}" in README
        with open(os.path.join(HERE, "samples", name), newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        assert rows and all(None not in r for r in rows)


def test_allowed_tool_names_match_server_name():
    names = re.findall(r"mcp__(\w+?)__\w+", README)
    assert names and set(names) == {"mollusk"}


@pytest.mark.skipif(os.environ.get("OFFLINE") == "1", reason="network check")
def test_server_requires_sign_in_and_advertises_oauth():
    req = urllib.request.Request(URL, data=b"{}", method="POST", headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=20)
    assert e.value.code == 401
    assert "resource_metadata=" in e.value.headers.get("WWW-Authenticate", "")
    meta_url = "https://mcp.mollusk.io/.well-known/oauth-protected-resource/mcp"
    with urllib.request.urlopen(meta_url, timeout=20) as r:
        meta = json.load(r)
    assert meta["resource"] == URL and meta["authorization_servers"]
