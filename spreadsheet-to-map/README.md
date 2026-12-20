# Spreadsheet to map

Geocode a spreadsheet of US addresses with Mollusk Geocoder and put it on a map, two ways:

- **Python** (`geocode_to_map.py`): CSV in; a results CSV, a GeoJSON file and a Leaflet map page out.
- **Google Sheets** (`google-sheets/Code.gs`): an Apps Script you paste into your own sheet.

The guide that walks through both is https://geocoder.mollusk.io/guides/spreadsheet-to-map.

## The sample: public facilities (public domain)

`data/public_facilities.csv` is 302 public buildings, 204 post offices and 98 city or town halls, from all 50
states and DC: `id`, `name`, `facility_type`, `address`, `city`, `state`, `zip` and the record's
`usgs_permanent_identifier`. No private homes and no people.

| | |
|:--|:--|
| Source | USGS National Structures Dataset (The National Map), map service `structures/MapServer`, layers 38 "Post Offices" and 39 "City/Town Halls": https://carto.nationalmap.gov/arcgis/rest/services/structures/MapServer |
| Licence | Public domain. USGS-authored data are U.S. federal works, not subject to copyright in the United States (https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits). Only records whose `source_originator` is "U.S. Geological Survey" are kept. Credit: "U.S. Geological Survey, National Structures Dataset" (USGS asks for "Credit: U.S. Geological Survey"). |
| Retrieved | 2026-12-20, with `build_sample.py` |
| Selection | Records with a street address that starts with a house number (no PO boxes), a city, one of the 50 states or DC, and a five-digit ZIP code. For each state in alphabetical order, the first 4 post offices and the first 2 city or town halls by `permanent_identifier` (some states have fewer usable halls). Whitespace in the address is collapsed; nothing else is changed. |
| Not included | The coordinates USGS publishes. The sample holds names and addresses only, so every coordinate in a result comes from the geocoder. |

`python build_sample.py data/public_facilities.csv` rebuilds the file from the live service (not run in CI).

## Python

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt          # mollusk==0.1.0 from PyPI (and httpx)
export MOLLUSK_API_KEY=mgk_live_...       # from your dashboard; never in the code or the CSV
python geocode_to_map.py data/public_facilities.csv --out results/public_facilities
```

It sends the rows up to 1,000 at a time to `POST /v1/geocode/bulk` (`client.geocode_bulk`), each with the row's
`id`, merges the answers back by that `id`, sends items that were not answered in time once more, and writes:

- `results/public_facilities.results.csv`: every input column, in the input order, plus `geo_code`,
  `geo_accuracy`, `geo_lat`, `geo_lon`, `geo_confidence`, `geo_matched_address`, `geo_error`. Rows without a point
  keep empty coordinates and their code (NO_MATCH, AMBIGUOUS, ...) or error.
- `results/public_facilities.geojson`: one Feature per row; `"geometry": null` for a row without a point.
- `results/public_facilities.map.html`: a Leaflet 1.9.4 map (OpenStreetMap tiles) of the rows with a point.

Each answered row is one record of your plan; 302 rows fit in the free plan.

Your own file: any CSV with a unique `id` column and either `address` + `city` + `state` + `zip` or a one-line
`address` (use `--id-column` for another id column name).

## The committed results

`results/public_facilities.results.csv`, `.geojson` and `.map.html` are real Mollusk Geocoder results:
`geocode_to_map.py` (this directory, as committed) run on `data/public_facilities.csv` against the live API on
**2026-12-20** (Mollusk data release `2026m13f`), with the command above. Nothing in them was edited by hand.
The input is the USGS public-domain sample above.

All 302 rows got a point: 289 `OK` and 13 `APPROXIMATE` (`geo_accuracy`: 199 `rooftop`, 46 `address_point`,
43 `range`, 1 `parcel`, 1 `street`, 11 `zip`, 1 `city`). Check `geo_accuracy` and `geo_confidence` before you
treat a point as the building: an `APPROXIMATE` answer is a street, ZIP or city centre.

## Mock mode

```sh
python geocode_to_map.py data/public_facilities.csv --out /tmp/public_facilities.MOCK --mock
```

`--mock` (`mock.py`) answers from a local fake server: no key, no network. It is what the tests and CI use. Every
point is placed in an invented test area around 30° N, 140° W in the open Pacific, so a mock point can never be
mistaken for a real location; every row of a mock results CSV says
`MOCK: invented answer from mock.py, not a geocoding result` in its `note` column, the GeoJSON has a top-level
`"mock"` member, and the map page has a yellow MOCK DATA banner. Mock answers show the shape of the output, not
the geocoder's quality.

## Google Sheets

The Mollusk add-on for Google Sheets is in Google's Marketplace review and is not listed yet. Until it is:

1. Import `data/public_facilities.csv` into a new sheet (File > Import), or use your own sheet with an `id` and an
   `address` column (and `city`, `state`, `zip` if you have them).
2. Extensions > Apps Script. In Project Settings > Script properties, add `MOLLUSK_API_KEY` with your key.
3. Replace `Code.gs` with `google-sheets/Code.gs`, save, reload the sheet, and choose Mollusk > Geocode rows.

The add-on's own source (custom functions `=MOLLUSK_GEOCODE()`, a sidebar, a per-user key) is public in
https://github.com/molluskinc/mollusk-sheets and can also be copied into your sheet's Apps Script project.

## Tests

```sh
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && python -m pytest tests && node google-sheets/test.js
```

The tests run the script against the mock only, and check that the committed real results match the sample row
for row and hold no key.
