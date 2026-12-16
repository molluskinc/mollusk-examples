"""Checks that the live catalog still matches the format documented in catalog/README.md."""

import json
import os
import re
import urllib.request

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("OFFLINE") == "1", reason="network check")

URL = "https://geocoder.mollusk.io/integrations.json"
README = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "README.md"), encoding="utf-8").read()
OPTIONAL = {"spec_url", "example", "note"}


@pytest.fixture(scope="module")
def catalog():
    with urllib.request.urlopen(URL, timeout=30) as r:
        assert r.headers["Content-Type"].startswith("application/json")
        return json.load(r)


def documented_fields():
    rows = re.findall(r"^\| (`[^|]+) \|", README, re.M)
    return {f for row in rows for f in re.findall(r"`(\w+)`", row)}


def test_top_level(catalog):
    assert {"updated", "directory", "integrations"} <= set(catalog)
    assert catalog["integrations"]


def test_every_field_is_documented(catalog):
    seen = {k for i in catalog["integrations"] for k in i}
    assert seen <= documented_fields(), seen - documented_fields()


def test_required_fields_present(catalog):
    required = documented_fields() - OPTIONAL
    for i in catalog["integrations"]:
        assert required <= set(i), (i["slug"], required - set(i))


def test_values(catalog):
    for i in catalog["integrations"]:
        assert i["status"] in {"released", "planned"}
        assert set(i["modes"]) <= {"forward", "reverse", "batch", "parcel"}
        assert f"`{i['category']}`" in README
    released = {i["slug"] for i in catalog["integrations"] if i["status"] == "released"}
    assert {"rest-api", "mcp"} <= released
