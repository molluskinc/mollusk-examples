# Address search on a Leaflet map

A small web page with a US address box and a map. As someone types, the Mollusk autocomplete widget suggests addresses. When they pick one, the page asks **your own server** for its location. Your server sends the suggestion's `candidate_id` to the Mollusk Geocoder with your **secret key**, and the page puts a marker on the map.

The guide that walks through it: https://geocoder.mollusk.io/guides/leaflet-geocoding

- `public/`: the page (`index.html`, `map.js`, `style.css`). Leaflet 1.9.4 and the widget 1.1.0 load from their CDNs, pinned with Subresource Integrity.
- `node/server.js`: the server in Node with Express.
- `python/app.py`: the same server in Python with Flask. Use either one.
- `.env.example`: the settings both servers read.
- `fixtures/`, `test/`, `node/test/`, `python/tests/`: tests against a stand-in API. They make no real call and use no real key.

## Keys: which one goes where

| Key | Where | What it can do |
|:--|:--|:--|
| Publishable (`mgk_pub_...`) | In the page, put there by the server | Autocomplete only, only from the websites you list on the key |
| Secret (`mgk_live_...`) | Only in `.env` on the server | Everything on your account. Never put it in a page, a repository or a URL. |

The page never sees the secret key. It calls `/api/geocode` on your server. The server calls `GET https://geocoder.mollusk.io/v1/geocode?candidate_id=...` with `Authorization: Bearer <secret key>` and sends back only the code, the accuracy, the address and the coordinates.

## Run it

1. Create a free account at https://geocoder.mollusk.io/signup. On your dashboard, make a secret key, and make a publishable key that allows `http://localhost:8000`.
2. Copy `.env.example` to `.env` and fill in both keys.
3. Start one of the servers:
   - Node 20.12 or later: `cd node && npm install && npm start`
   - Python 3.10 or later: `cd python && pip install -r requirements.txt && python app.py`
4. Open http://localhost:8000 and type an address, starting with the house number.

## What the page does with the answer

- **A point for the address itself** (`rooftop`, `address_point`, `parcel`): a marker, zoomed in, labelled with its precision.
- **An approximate point** (`range`, `street`, `zip`, `city`): a marker, labelled "Approximate: ..." and zoomed out to match, because the point is not the building.
- **`AMBIGUOUS` or `NO_MATCH`**, or no coordinates: no marker, and a message.
- **The service fails or is busy**: no marker, and a message. The server keeps the API's message, and any problem with your key, in its own log.

## Map tiles

The example uses OpenStreetMap's own tile servers and shows the attribution they require ("© OpenStreetMap contributors", linked to their copyright page). Those servers are run by volunteers for light use, under the OpenStreetMap Foundation's tile usage policy (https://operations.osmfoundation.org/policies/tiles/). Read it before you publish. **For a production site, use a commercial tile provider or host your own tiles**: change the URL in `L.tileLayer(...)` in `public/map.js` and its attribution, and add the provider's host to `img-src` in the servers' Content-Security-Policy. The address data comes from the Mollusk Geocoder; only the background map comes from the tile server.

## Before production

- Rate-limit `/api/geocode` on your server, per visitor. Each call is one lookup on your plan.
- Allow only your real site's origin on the publishable key.
- Keep `.env` out of version control. `.gitignore` already lists it.

## Tests

- Node: `cd node && npm ci && npm run lint && npm test`
- Python: `cd python && pip install -r requirements-dev.txt && ruff check . && python -m pytest tests`

CI runs both (`.github/workflows/leaflet.yml`).

## Licence

MIT; see `LICENSE`. Leaflet is BSD-2-Clause. The map data is © OpenStreetMap contributors (ODbL).
