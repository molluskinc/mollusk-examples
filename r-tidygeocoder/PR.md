# Draft issue (optional first step)

**Title:** Add Mollusk Geocoder as a service

Mollusk Geocoder is a US address geocoder with forward, reverse and bulk endpoints (1,000 addresses a call). I
have an implementation that follows the developer notes, with batch and reverse batch support and offline tests.
Would a PR be welcome?

---

# Draft PR

**Title:** Add the Mollusk Geocoder service (method = "mollusk")

**Body:**

This adds [Mollusk Geocoder](https://geocoder.mollusk.io/docs) as `method = "mollusk"` (United States only),
following the "Adding a New Geocoding Service" developer notes.

- Single forward and reverse queries (`GET /v1/geocode`, `GET /v1/reverse`).
- Batch geocoding and batch reverse geocoding (`POST /v1/geocode/bulk`, `/v1/reverse/bulk`, 1,000 items per
  call). Larger inputs (up to the 10,000 `batch_limit`) are sent in several calls, paced by the
  `X-RateLimit-Limit` header; a 429 or 5xx waits `Retry-After`.
- The API key comes from `MOLLUSK_API_KEY`. The API only accepts the key in a header, so `query_api()` moves the
  key parameter into an `Authorization: Bearer` header for this method. The key is never in the URL and is
  still masked by `verbose = TRUE`.
- Parameters: address, street, city, county, state, postalcode (`zip`). There is no limit parameter (one answer
  per query). `full_results = TRUE` returns the match code, accuracy, confidence, county FIPS, parcel id, the
  address parts (`address.*`) and notes.
- Reference datasets (regenerated `data/*.rda`), roxygen docs and NEWS updated.

Tests: `tests/testthat/test-mollusk.R` makes no HTTP query: it checks the reference data, query parameters,
`no_query`, result parsing, error messages, and (with `local_mocked_bindings` on `httr::GET`/`httr::POST`, skipped
on testthat < 3.1.7) that the key goes in the header, batch ordering, component renaming, retry of unanswered
items and a 429. `R CMD check` passes locally.

For a live check, a free test key (`mgk_test_...`) answers from sample data in an invented state "ZZ" (for
example `10 Main St, Springfield, ZZ 00001`) and is not counted.

I work on Mollusk Geocoder; happy to adjust naming or defaults.
