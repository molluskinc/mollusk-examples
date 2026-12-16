# tidygeocoder: `method = "mollusk"` (patch, not submitted)

A ready-to-submit change to [tidygeocoder](https://github.com/jessecambon/tidygeocoder) (MIT) that adds
Mollusk Geocoder as a service, following the package's
[developer notes](https://jessecambon.github.io/tidygeocoder/articles/developer_notes.html) ("Adding a New
Geocoding Service"). **No pull request has been opened**; the owner decides if and when.

```r
library(tidygeocoder)
Sys.setenv(MOLLUSK_API_KEY = "mgk_test_...")   # or in .Renviron; a test key answers the sample state ZZ

geo("10 Main St, Springfield, ZZ 00001", method = "mollusk", full_results = TRUE)
df |> geocode(address = addr, method = "mollusk")                         # batch: POST /v1/geocode/bulk
reverse_geo(lat = 30.00018, long = -139.99896, method = "mollusk",
            custom_query = list(inside_parcel = TRUE))
```

| Path | What |
| --- | --- |
| `patches/0001-Add-the-Mollusk-Geocoder-service-method-mollusk.patch` | the whole change (`git am`; includes the regenerated `data/*.rda` as binary hunks and the roxygen output in `man/`) |
| `upstream/tests/testthat/test-mollusk.R` | the new test file, for reading |
| `test.sh` | clones upstream at the pinned commit, applies the patch, runs `R CMD check` in `rocker/r2u` (docker) |
| `check-in-r.sh` | the check itself (used by `test.sh` and CI) |
| `PR.md` | draft text for the upstream pull request |

What the patch changes, by the developer notes' file list:

| File | Change |
| --- | --- |
| `R/api_url.R` | `get_mollusk_url()`; `"mollusk"` in `get_api_url()` |
| `data-raw/api_parameter_reference.R` | address, street, city, county, state, postalcode (`zip`) and the API key (`mollusk_api_key`) |
| `data-raw/api_references.R` | `MOLLUSK_API_KEY`; min_time 1/10 s (free tier: 10 calls a second); batch_limit 10,000; links |
| `R/geo.R`, `R/batch_geocoding.R` | `batch_mollusk()` in `batch_func_map` |
| `R/reverse_geo.R`, `R/reverse_batch_geocoding.R` | lat/lon parameters; `reverse_batch_mollusk()` in `reverse_batch_func_map` |
| `R/results_processing.R` | `extract_results()`, `extract_reverse_results()`, `extract_errors_from_results()` branches and small helpers |
| `R/query_factory.R` | `query_api()` sends the key in `Authorization: Bearer ...` for this method (the API takes no key in the URL); `mollusk_bulk_query()` |
| `R/global_variables.R` | geographic limitation: United States |
| `tests/testthat/test-mollusk.R` | 9 tests, no HTTP: `httr::GET`/`POST` replaced with `testthat::local_mocked_bindings` |
| `NEWS.md`, `man/*.Rd`, `data/*.rda` | entry; regenerated |

Behaviour notes:

- Single queries use `GET /v1/geocode` and `GET /v1/reverse`; batch uses the bulk endpoints, 1,000 items a call,
  waiting `n / X-RateLimit-Limit` seconds between calls; 429 and 5xx wait `Retry-After` (up to 3 tries); items
  answered `not_answered`/`internal` are sent once more.
- `lat`/`long` are filled for OK and APPROXIMATE answers only; NO_MATCH, AMBIGUOUS etc. give NA, with `code`,
  `notes` and `candidates` in `full_results`.
- `custom_query` fields are added to every batch address (e.g. `list(state = "TX")`), or to the top of a reverse
  batch request (e.g. `list(inside_parcel = TRUE)`).

Tested here: `./test.sh`: patch applies to upstream `638a176` (2025-03-31) and `R CMD check --no-manual
--ignore-vignettes` ends `Status: OK` (all upstream tests plus the new ones). Not tested: live calls (no key
used; `external/online_tests.R` is the upstream place for that), vignettes (need gt/DT and pandoc).

Before submitting: rebase on upstream `main`, regenerate `data/*.rda` with the data-raw scripts and `man/` with
roxygen if anything conflicts, rerun `./test.sh` with the new pin, open the PR from the owner's account, paste
`PR.md`. The upstream README asks contributors to file an issue first for new services; consider opening one.
