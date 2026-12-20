"""Mock-only tests: no key, no network. They check the script's promises with mock runs, and that the committed
results (a real run, see README.md) match the sample row for row and hold no key."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

import pytest

from geocode_to_map import MOCK_NOTE, main, run
from mock import MockServer, mock_client

HERE = Path(__file__).resolve().parent.parent
SAMPLE = HERE / "data" / "public_facilities.csv"
COMMITTED = HERE / "results" / "public_facilities"


@pytest.fixture()
def out(tmp_path):
    return tmp_path / "public_facilities.MOCK"


def rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_sample_is_names_and_addresses_only():
    r = rows(SAMPLE)
    assert 100 <= len(r) <= 500
    assert list(r[0]) == ["id", "name", "facility_type", "address", "city", "state", "zip", "usgs_permanent_identifier"]
    assert len({x["id"] for x in r}) == len(r)
    assert {x["facility_type"] for x in r} == {"post_office", "city_or_town_hall"}
    for x in r:
        assert x["address"][0].isdigit() and len(x["state"]) == 2 and len(x["zip"]) == 5


def test_run_keeps_every_row_in_order_and_invents_no_points(out):
    server = MockServer()
    stats = run(SAMPLE, out, "id", mock_client(server), mock=True)
    src, res = rows(SAMPLE), rows(out.with_name(out.name + ".results.csv"))
    assert [x["id"] for x in res] == [x["id"] for x in src]
    for s, r in zip(src, res, strict=True):
        assert {k: r[k] for k in s} == s  # input columns untouched
        assert r["note"] == MOCK_NOTE
        if r["geo_code"] in ("OK", "APPROXIMATE"):
            assert r["geo_lat"] and r["geo_lon"]
        else:
            assert r["geo_lat"] == r["geo_lon"] == ""
            assert r["geo_code"] or r["geo_error"]
    assert stats["rows"] == len(src) and stats["points"] + stats["without_point"] == len(src)
    assert stats["without_point"] > 0
    # not_answered items are sent once more, so each row is answered exactly once
    assert all(v <= 2 for v in server.seen.values()) and not any(r["geo_error"] for r in res)


def test_geojson_has_a_feature_per_row_with_null_geometry_for_failures(out):
    run(SAMPLE, out, "id", mock_client(), mock=True)
    fc = json.loads(out.with_name(out.name + ".geojson").read_text())
    assert fc["mock"] == MOCK_NOTE
    assert len(fc["features"]) == len(rows(SAMPLE))
    for f in fc["features"]:
        p = f["properties"]
        if p["geo_code"] in ("OK", "APPROXIMATE"):
            lon, lat = f["geometry"]["coordinates"]
            assert 29.9 < lat < 30.3 and -140.1 < lon < -139.0  # the invented test area only
        else:
            assert f["geometry"] is None


def test_map_is_labelled_mock_and_escapes_its_data(out):
    run(SAMPLE, out, "id", mock_client(), mock=True)
    page = out.with_name(out.name + ".map.html").read_text()
    assert "MOCK DATA" in page and 'aria-label="Map of' in page
    assert "</script>" not in page.split("const data = ", 1)[1].split(";\n", 1)[0]


def test_committed_results_are_a_real_run_of_the_sample():
    src = rows(SAMPLE)
    res = rows(COMMITTED.with_name(COMMITTED.name + ".results.csv"))
    assert [x["id"] for x in res] == [x["id"] for x in src]
    for s, r in zip(src, res, strict=True):
        assert {k: r[k] for k in s} == s
        assert "note" not in r  # a real run has no mock note
        if r["geo_code"] in ("OK", "APPROXIMATE"):
            assert -90 <= float(r["geo_lat"]) <= 90 and -180 <= float(r["geo_lon"]) <= 180
    fc = json.loads(COMMITTED.with_name(COMMITTED.name + ".geojson").read_text(encoding="utf-8"))
    assert "mock" not in fc and len(fc["features"]) == len(src)
    page = COMMITTED.with_name(COMMITTED.name + ".map.html").read_text(encoding="utf-8")
    assert "MOCK DATA" not in page and "Geocoded with Mollusk Geocoder." in page
    for suffix in (".results.csv", ".geojson", ".map.html"):
        text = COMMITTED.with_name(COMMITTED.name + suffix).read_text(encoding="utf-8")
        assert not re.search(r"mgk_(live|test)_", text), f"an API key in results/public_facilities{suffix}"


def test_errors_are_kept(tmp_path):
    src = tmp_path / "in.csv"
    src.write_text("id,address\n50,1 Example St\n", encoding="utf-8")

    class Never(MockServer):
        def answer(self, index, item):
            return {"index": index, "id": item["id"], "error": {"code": "not_answered", "message": "slow"}}

    run(src, tmp_path / "o", "id", mock_client(Never()), mock=True)
    r = rows(tmp_path / "o.results.csv")[0]
    assert r["geo_error"] == "not_answered: slow" and r["geo_lat"] == ""


def test_needs_a_key_without_mock(monkeypatch, capsys):
    monkeypatch.delenv("MOLLUSK_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        main([str(SAMPLE), "--out", "x"])
    assert "MOLLUSK_API_KEY" in capsys.readouterr().err
