# Draft PR 1 (provider)

**Title:** feat: add Mollusk Geocoder provider

**Body:**

This adds `mollusk`, a provider for [Mollusk Geocoder](https://geocoder.mollusk.io/docs), a US address
geocoder.

- `geocode` takes a one-line address or an object with `address`, or `street`, `unit`, `city`, `county`,
  `state` and `zipcode`.
- `reverse` takes `{lat, lon}`; `insideParcel: true` (per call or as an option) answers with an address of the
  parcel at the point.
- `batchGeocode` uses the API's bulk endpoint (1,000 addresses a call) and returns one `{error, value}` per
  input, like the HERE and TomTom batch support.
- The API key is sent in the `Authorization` header, never in the URL.
- `extra.confidence` is set, so `minConfidence` filtering works; `extra` also has the match code, accuracy,
  county FIPS, parcel id, notes, corrections and the attribution lines the API asks users to show.

Tests: `test/geocoder/molluskgeocoder.test.js` (constructor, request shape, result mapping, no-match, HTTP errors,
a non-JSON 502 body, reverse, batch order and splitting) with a mocked adapter, plus one test through the
factory and the fetch adapter with a fake `fetch`. `npm test` passes; `eslint` passes on the changed files
(`lib/geocoder/heregeocoder.js` fails to parse under the current eslint config on `master`, unrelated).

Usage:

```js
const geocoder = NodeGeocoder({ provider: 'mollusk', apiKey: 'mgk_test_...' });
await geocoder.geocode('10 Main St, Springfield, ZZ 00001');
```

A test key (`mgk_test_...`) answers from sample data (an invented state "ZZ") and is free, if you want to try it.

I work on Mollusk Geocoder. Happy to change names or the result mapping to fit the package's conventions.

---

# Draft PR 2 (optional, separate)

**Title:** fix(fetchadapter): merge custom headers into POST request headers

**Body:**

`FetchAdapter.post` copies the adapter's options onto the request options, so a `headers` option replaces the
headers the provider set for the call (for example HERE's and TomTom's `content-type`, or an `Authorization`
header). This merges them instead: the provider's headers stay, the custom ones are added, and a custom header
with the same name (such as `user-agent`) still wins, as before. `get` is unchanged.

Test: `test/httpadapter/fetchadapter.test.js`.
