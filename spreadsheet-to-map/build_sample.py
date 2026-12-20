"""Rebuild data/public_facilities.csv from the USGS National Structures Dataset (public domain).

Not run in CI (it reads a public USGS map service). The selection is deterministic, so a run on another day gives
the same rows unless USGS has changed them:

- layers "Post Offices" (38) and "City/Town Halls" (39) of
  https://carto.nationalmap.gov/arcgis/rest/services/structures/MapServer
- only records whose source_originator is "U.S. Geological Survey" (a federal work, public domain)
- only records with a street address that starts with a house number (no PO boxes, no blanks), a city, a two-letter
  state of the 50 states or DC, and a five-digit ZIP code
- for each state, in alphabetical order: the first 4 post offices and the first 2 city or town halls, sorted by
  their permanent_identifier
- the coordinates USGS publishes are not downloaded: the sample holds name and address only, so that the
  coordinates in the results come from the geocoder

Usage: python build_sample.py data/public_facilities.csv
"""

from __future__ import annotations

import csv
import json
import re
import sys
import urllib.parse
import urllib.request

SERVICE = "https://carto.nationalmap.gov/arcgis/rest/services/structures/MapServer"
LAYERS = [(38, "post_office", 4), (39, "city_or_town_hall", 2)]
FIELDS = "permanent_identifier,name,address,city,state,zipcode,source_originator"
STATES = sorted(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH "
    "OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()
)
STREET = re.compile(r"^\d+[A-Za-z]?(-\d+)? \S")


def fetch(layer: int) -> list[dict]:
    rows, offset = [], 0
    while True:
        q = urllib.parse.urlencode(
            {
                "where": "1=1",
                "outFields": FIELDS,
                "returnGeometry": "false",
                "orderByFields": "OBJECTID",
                "resultOffset": offset,
                "resultRecordCount": 2000,
                "f": "json",
            }
        )
        with urllib.request.urlopen(f"{SERVICE}/{layer}/query?{q}", timeout=120) as r:
            page = json.load(r)
        feats = page.get("features", [])
        rows += [{k.lower(): v for k, v in f["attributes"].items()} for f in feats]
        if len(feats) < 2000 and not page.get("exceededTransferLimit"):
            return rows
        offset += len(feats)


def usable(r: dict) -> bool:
    return (
        r.get("source_originator") == "U.S. Geological Survey"
        and bool(STREET.match((r.get("address") or "").strip()))
        and bool((r.get("city") or "").strip())
        and r.get("state") in STATES
        and bool(re.fullmatch(r"\d{5}", r.get("zipcode") or ""))
        and bool((r.get("name") or "").strip())
    )


def select(by_layer: dict[str, list[dict]]) -> list[dict]:
    out = []
    for state in STATES:
        for _, kind, n in LAYERS:
            rows = sorted((r for r in by_layer[kind] if r["state"] == state), key=lambda r: r["permanent_identifier"])
            for r in rows[:n]:
                out.append({**r, "facility_type": kind})
    return out


def main(path: str) -> None:
    by_layer = {kind: [r for r in fetch(layer) if usable(r)] for layer, kind, _ in LAYERS}
    rows = select(by_layer)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "name", "facility_type", "address", "city", "state", "zip", "usgs_permanent_identifier"])
        for i, r in enumerate(rows, 1):
            w.writerow(
                [
                    f"pf-{i:04d}",
                    r["name"].strip(),
                    r["facility_type"],
                    " ".join(r["address"].split()),
                    r["city"].strip(),
                    r["state"],
                    r["zipcode"],
                    r["permanent_identifier"],
                ]
            )
    print(f"{len(rows)} rows -> {path}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/public_facilities.csv")
