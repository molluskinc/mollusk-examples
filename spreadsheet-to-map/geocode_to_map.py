"""Geocode a spreadsheet (CSV) of US addresses with Mollusk Geocoder and put the results on a map.

    export MOLLUSK_API_KEY=mgk_live_...
    python geocode_to_map.py data/public_facilities.csv --out results/public_facilities

writes three files next to each other:

- ``<out>.results.csv``: every input row and column, in the input order, plus ``geo_code``, ``geo_accuracy``,
  ``geo_lat``, ``geo_lon``, ``geo_confidence``, ``geo_matched_address`` and ``geo_error``. A row without a point
  keeps empty coordinates and says why (its match code or its error); nothing is invented.
- ``<out>.geojson``: one Feature per input row, with the input columns as properties. A row without a point has
  ``"geometry": null``.
- ``<out>.map.html``: a Leaflet map of the rows with a point, and the count of those without one.

Rows are sent up to 1,000 at a time through the bulk endpoint (``client.geocode_bulk``), each with its row's ``id``,
and the answers are merged back by that id. Items the server did not answer in time (``not_answered``) are sent
once more. ``--mock`` answers from a local fake server instead (mock.py): no key, no network, and every
coordinate it returns is invented and marked as such.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

import mollusk

GEO_COLUMNS = [
    "geo_code",
    "geo_accuracy",
    "geo_lat",
    "geo_lon",
    "geo_confidence",
    "geo_matched_address",
    "geo_error",
]
MOCK_NOTE = "MOCK: invented answer from mock.py, not a geocoding result"


def read_rows(path: Path, id_column: str) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    ids = [r.get(id_column, "") for r in rows]
    if any(not i for i in ids) or len(set(ids)) != len(ids):
        raise SystemExit(f"every row needs a unique, non-empty {id_column!r}")
    return rows


def request_item(row: Dict[str, str], id_column: str) -> Dict[str, str]:
    """The row's address as structured fields, with its id. An ``address`` column without the parts is sent as
    one line."""
    item = {"id": row[id_column]}
    if row.get("street") or (row.get("address") and (row.get("city") or row.get("zip"))):
        item["street"] = row.get("street") or row["address"]
        for k in ("city", "state", "zip"):
            if row.get(k):
                item[k] = row[k]
    else:
        item["address"] = row.get("address", "")
    return item


def geocode(client: mollusk.Client, rows: List[Dict[str, str]], id_column: str) -> Dict[str, dict]:
    """Geocode every row; returns the geo_ columns by row id. A row is answered once (one record each)."""
    out: Dict[str, dict] = {}
    pending = [request_item(r, id_column) for r in rows]
    for attempt in range(2):  # the second pass sends only the items not answered in time
        retry = []
        for chunk in mollusk.chunked(pending, 1000):
            for item in client.geocode_bulk(chunk).results:
                key = str(item.id)
                if item.error is not None:
                    if item.error.retryable and attempt == 0:
                        retry.append(next(p for p in chunk if p["id"] == key))
                        continue
                    out[key] = {"geo_error": f"{item.error.code}: {item.error.message}"}
                    continue
                a = item.result
                out[key] = {
                    "geo_code": a.code,
                    "geo_accuracy": a.accuracy or "",
                    # Only OK and APPROXIMATE carry a point; any other code leaves the coordinates empty.
                    "geo_lat": a.lat if a.ok else None,
                    "geo_lon": a.lon if a.ok else None,
                    "geo_confidence": a.confidence,
                    "geo_matched_address": a.address.formatted if a.ok and a.address else "",
                }
        pending = retry
        if not pending:
            break
    return out


def write_csv(path: Path, rows: List[Dict[str, str]], geo: Dict[str, dict], id_column: str, mock: bool) -> None:
    cols = list(rows[0].keys()) + GEO_COLUMNS + (["note"] if mock else [])
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            g = {k: ("" if v is None else v) for k, v in geo.get(r[id_column], {}).items()}
            w.writerow({**r, **{c: g.get(c, "") for c in GEO_COLUMNS}, **({"note": MOCK_NOTE} if mock else {})})


def feature_collection(rows: List[Dict[str, str]], geo: Dict[str, dict], id_column: str, mock: bool) -> dict:
    feats = []
    for r in rows:
        g = geo.get(r[id_column], {})
        lat, lon = g.get("geo_lat"), g.get("geo_lon")
        geom = {"type": "Point", "coordinates": [lon, lat]} if lat is not None and lon is not None else None
        props = {**r, **{k: g.get(k) for k in GEO_COLUMNS}}
        feats.append({"type": "Feature", "id": r[id_column], "geometry": geom, "properties": props})
    fc: dict = {"type": "FeatureCollection", "features": feats}
    if mock:
        fc["mock"] = MOCK_NOTE
    return fc


MAP_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
  integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
  integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
<style>
  html, body {{ margin: 0; height: 100%; font: 14px/1.4 system-ui, sans-serif; }}
  #map {{ position: absolute; top: 3.2em; bottom: 0; left: 0; right: 0; }}
  header {{ padding: .6em 1em; background: {banner}; }}
</style>
</head>
<body>
<header role="banner"><strong>{heading}</strong> {summary}</header>
<div id="map" role="img" aria-label="{alt}"></div>
<script>
const data = {geojson};
const map = L.map("map");
L.tileLayer("https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
}}).addTo(map);
const ent = {{"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}};
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ent[c]);
const layer = L.geoJSON(data, {{
  filter: f => f.geometry !== null,
  pointToLayer: (f, ll) => L.circleMarker(ll, {{ radius: 5 }}),
  onEachFeature: (f, l) => l.bindPopup(
    "<strong>" + esc(f.properties.name || f.id) + "</strong><br>" + esc(f.properties.geo_matched_address) +
    "<br>" + esc(f.properties.geo_code) + ", " + esc(f.properties.geo_accuracy))
}}).addTo(map);
const b = layer.getBounds();
if (b.isValid()) map.fitBounds(b, {{ padding: [20, 20] }}); else map.setView([39.8, -98.6], 4);
</script>
</body>
</html>
"""


def map_html(fc: dict, mock: bool) -> str:
    n = len(fc["features"])
    pts = sum(1 for f in fc["features"] if f["geometry"] is not None)
    summary = f"{pts} of {n} rows have a point; {n - pts} have none and are listed in the CSV with their reason."
    heading = "MOCK DATA: invented points, not geocoding results." if mock else "Geocoded with Mollusk Geocoder."
    alt = f"Map of {pts} geocoded rows" + (" (mock points in an invented test area)" if mock else "")
    return MAP_TEMPLATE.format(
        title=html.escape("Mock map" if mock else "Geocoded rows"),
        heading=html.escape(heading),
        summary=html.escape(summary),
        alt=html.escape(alt),
        banner="#ffe08a" if mock else "#e8f0fe",
        # </ cannot end the script element early
        geojson=json.dumps(fc, separators=(",", ":")).replace("</", "<\\/"),
    )


def run(src: Path, out: Path, id_column: str, client: mollusk.Client, mock: bool) -> Dict[str, int]:
    rows = read_rows(src, id_column)
    geo = geocode(client, rows, id_column)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_csv(out.with_name(out.name + ".results.csv"), rows, geo, id_column, mock)
    fc = feature_collection(rows, geo, id_column, mock)
    out.with_name(out.name + ".geojson").write_text(json.dumps(fc, indent=1) + "\n", encoding="utf-8")
    out.with_name(out.name + ".map.html").write_text(map_html(fc, mock), encoding="utf-8")
    points = sum(1 for f in fc["features"] if f["geometry"] is not None)
    return {"rows": len(rows), "points": points, "without_point": len(rows) - points}


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("csv", type=Path, help="input CSV with an id column and address columns")
    p.add_argument("--out", type=Path, required=True, help="output prefix, e.g. results/my_rows")
    p.add_argument("--id-column", default="id")
    p.add_argument("--mock", action="store_true", help="answer from mock.py: no key, no network, invented points")
    a = p.parse_args(argv)
    if a.mock:
        from mock import mock_client

        client = mock_client()
    else:
        client = mollusk.Client()  # the key comes from MOLLUSK_API_KEY
        if not client.api_key:
            p.error("set MOLLUSK_API_KEY (or use --mock)")
    stats = run(a.csv, a.out, a.id_column, client, a.mock)
    print(json.dumps(stats), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
