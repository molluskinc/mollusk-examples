# node-geocoder: `mollusk` provider (patch, not submitted)

A ready-to-submit change to [node-geocoder](https://github.com/nchaulet/node-geocoder) (MIT) that adds
`provider: 'mollusk'`. **No pull request has been opened**; the owner decides if and when.

```js
const NodeGeocoder = require('node-geocoder');
const geocoder = NodeGeocoder({ provider: 'mollusk', apiKey: process.env.MOLLUSK_API_KEY });

const [hit] = await geocoder.geocode('10 Main St, Springfield, ZZ 00001'); // a test key answers state ZZ
const near = await geocoder.reverse({ lat: 30.00018, lon: -139.99896 });
const many = await geocoder.batchGeocode(['10 Main St, Springfield, ZZ 00001', '1 Nowhere Rd']);
```

| Path | What |
| --- | --- |
| `patches/0001-feat-add-Mollusk-Geocoder-provider.patch` | the provider (`lib/geocoder/molluskgeocoder.js`), its factory entry, README line, tests |
| `patches/0002-fix-fetchadapter-...patch` | optional, separate PR: a `headers` option on the geocoder no longer wipes the headers a provider sets on a POST (without it, a user who sets custom `headers` loses the Authorization header) |
| `upstream/` | the new files as they will be in the upstream tree, for reading |
| `test.sh` | clones upstream at the pinned commit, applies the patches, runs the whole jest suite and eslint |
| `PR.md` | draft text for the upstream pull request(s) |

Behaviour:

- `geocode(string | {address} | {street, unit, city, county, state, zipcode})` posts to `/v1/geocode`; one result
  for OK or APPROXIMATE, none for NO_MATCH/AMBIGUOUS/UNSUPPORTED/BAD_ADDRESS (the full answer stays in `raw`).
- `reverse({lat, lon, insideParcel?})` posts to `/v1/reverse`.
- `batchGeocode([...])` posts to `/v1/geocode/bulk`, 1,000 addresses a call, one `{error, value}` per input.
- The key goes in `Authorization: Bearer ...`; nothing goes in the URL.
- API errors come back as node-geocoder `HttpError` with `code` (HTTP status), `errorCode` (`rate_limited`,
  `quota_exceeded`, ...), `requestId` and `retryAfter`. The provider does not retry or pace by itself (no other
  provider in the package does); callers handle 429 with `retryAfter`.
- `extra` carries `code`, `accuracy`, `confidence` (so `minConfidence` works), `countyFips`, `parcelId`,
  `molluskParcelId`, `distance`, `notes`, `corrections` and `attribution`.

Tested here: `./test.sh` (upstream's 229 tests plus 19 new ones, eslint on the changed files) against upstream
`f66ea8d` (2025-10-06). Not tested: live calls through the package (the provider is checked against the API
contract with a fake fetch).

Before submitting: rebase on upstream `master`, rerun `./test.sh` with the new pin, open the PR from the owner's
GitHub account (`git am patches/0001-*.patch` on a fork branch), paste `PR.md`.
