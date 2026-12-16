# Mollusk Geocoder with BigQuery

Two ways to geocode US addresses that live in BigQuery with [Mollusk Geocoder](https://geocoder.mollusk.io):

1. **Export, geocode, load, join** (`geocode_bigquery.py` + `sql/`): a script reads the distinct addresses of a
   table, sends them through the bulk API, loads the answers into a results table and you join them back.
   Best for whole tables: each distinct address is sent once and the answers stay in a table.
2. **A BigQuery remote function** (`remote_function/` + `sql/03_remote_function.sql`): `SELECT
   mollusk_geocode(address)` in SQL, served by a Cloud Run function **that you deploy and run in your own Google
   Cloud project**. Handy for ad-hoc queries; every call counts again, so keep the answers in a table.

Both need a Mollusk API key. A test key (`mgk_test_...`) answers from sample data in an invented state, ZZ
(`10 Main St, Springfield, ZZ 00001`) and is never counted: use it to try the code.

**Records.** Every non-empty address sent is one record of your plan, whatever the answer (`NO_MATCH` counts
too). Empty addresses are not sent. Refused calls and server errors are not counted. Count first with
`sql/01_count_addresses.sql` or `--dry-run`.

**Keys.** Never put a key in SQL, in code or in a table. The script reads `MOLLUSK_API_KEY` from the environment;
the remote function reads it from Secret Manager.

## 1. Export, geocode, load, join

```sh
cd bigquery
pip install -r requirements.txt
gcloud auth application-default login          # BigQuery credentials
export MOLLUSK_API_KEY=mgk_test_...            # then your live key

# How many records the run would use (distinct, non-empty addresses not yet in --dest):
python geocode_bigquery.py --source my-project.crm.customers --address-column full_address \
  --dest my-project.crm.address_geocodes --dry-run

# Geocode and load:
python geocode_bigquery.py --source my-project.crm.customers --address-column full_address \
  --dest my-project.crm.address_geocodes
```

Address parts instead of one column: `--street-column street --city-column city --state-column state
--zip-column zip`.

What it does:

- Reads `SELECT DISTINCT` addresses with an `address_key` (an MD5 of the address parts; see
  `sql/address_key.sql`), leaving out the keys already in `--dest`, so a run that stopped can be run again and
  sends only what is missing.
- Sends them through `POST /v1/geocode/bulk` in calls of two seconds of your key's rate
  (`X-RateLimit-Limit`), at most 1,000 addresses and 1 MB each, paced to the rate; waits `Retry-After` on a 429;
  retries a server error once; sends again the items the API marks `not_answered` or `internal`.
- Loads the answers into `--dest` every 50,000 rows (`--load-every`) with load jobs (no streaming-insert cost).
  Rows sent but not yet loaded when the script stops are lost and counted, so use a smaller `--load-every` for
  slow or fragile runs.

Then join (edit the names in the file):

```sh
bq query --use_legacy_sql=false < sql/02_join_results.sql
```

The results table has, per distinct address: `address_key`, `code` (`OK`, `APPROXIMATE`, `AMBIGUOUS`,
`NO_MATCH`, `UNSUPPORTED`, `BAD_ADDRESS`), `accuracy` (`rooftop`, `address_point`, `parcel`, `range`, `street`,
`zip`, `city`), `confidence`, `lat`, `lon`, `formatted`, the matched parts, `county_fips`, `parcel_id`,
`mollusk_parcel_id`, `notes`, `error` and `data_version`. `02_join_results.sql` adds a `GEOGRAPHY` point
(`ST_GEOGPOINT(lon, lat)`) for BigQuery GIS.

## 2. A BigQuery remote function (you deploy it)

> **Example code that you deploy, run and pay for in your own Google Cloud project.** Mollusk does not host or
> operate it. Read `remote_function/main.py` and `remote_function/deploy.sh` before you deploy.

Design:

```
BigQuery query ──(batches of max_batching_rows)──▶ Cloud Run function (yours) ──▶ POST /v1/geocode/bulk
      ▲                                                    │                       (your key, from Secret Manager)
      └──────────────── {"replies": [answer JSON, ...]} ◀──┘
```

- BigQuery sends `{"calls": [[address], ...]}`; the function returns `{"replies": [...]}` in the same order: the
  API's answer object as JSON text, or `null` for an empty address (not sent, not counted).
- It sends each request's addresses in bulk calls of at most 1,000, with the same pacing and retries as the
  script. When the API still answers 429 (or 5xx), the function answers BigQuery with the same status, which
  BigQuery retries. A refused key or an exhausted month fails the query with the API's reason.
- Throughput is bounded by your key's rate: keep `max_batching_rows` near two seconds of the rate and Cloud Run
  `--max-instances` low (deploy.sh uses 2, with concurrency 1). Over the rate, calls are refused with 429 and
  retried; a refused call is never counted.
- The key is a Secret Manager secret mounted as `MOLLUSK_API_KEY`; the function is private
  (`--no-allow-unauthenticated`) and only the BigQuery connection's service account may invoke it.

Steps:

```sh
printf %s "$MOLLUSK_API_KEY" | gcloud secrets create mollusk-api-key --data-file=-
cd remote_function && PROJECT=my-project ./deploy.sh
```

Then follow `sql/03_remote_function.sql`: create the connection, grant it `roles/run.invoker`, create the
function, and call it on `DISTINCT` addresses into a table:

```sql
CREATE OR REPLACE TABLE `my-project.geo.address_answers` AS
SELECT address, `my-project.geo.mollusk_geocode`(address) AS answer
FROM (SELECT DISTINCT full_address AS address FROM `my-project.crm.customers`);
```

Every query that calls the function sends its addresses again, and each is a record: query the table of
answers afterwards, not the function.

## Attribution

Every API answer carries an `attribution` list (the script prints it at the end). Show it where you show or
share the results.

## Tests

```sh
pip install pytest
python -m pytest bigquery/tests
```

The tests use a fake of the API; no key, no network and no Google Cloud project are needed.
