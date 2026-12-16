-- A BigQuery remote function that calls a Cloud Run function YOU deploy (remote_function/), which calls the
-- Mollusk Geocoder bulk API with YOUR key. You run it and pay its Google Cloud costs; every non-empty address it
-- receives is one record of your Mollusk plan, on every query that calls it. For a whole table, prefer
-- geocode_bigquery.py (each distinct address once, results kept in a table).
--
-- 1. Deploy remote_function/ (see README.md), note its URL.
-- 2. Create a Cloud resource connection and let its service account invoke the function:
--      bq mk --connection --location=US --connection_type=CLOUD_RESOURCE mollusk_conn
--      bq show --connection my-project.US.mollusk_conn        # its serviceAccountId
--      gcloud run services add-iam-policy-binding mollusk-geocode --region=us-central1 \
--        --member=serviceAccount:<serviceAccountId> --role=roles/run.invoker
-- 3. Create the function:
CREATE OR REPLACE FUNCTION `my-project.geo.mollusk_geocode`(address STRING)
RETURNS STRING  -- the answer as JSON text (read it with JSON_VALUE)
REMOTE WITH CONNECTION `my-project.US.mollusk_conn`
OPTIONS (
  endpoint = 'https://mollusk-geocode-xxxxxxxx-uc.a.run.app',
  -- At most two seconds of your key's rate a request (20 on the free plan's 10/s); the function
  -- splits larger requests into API calls of at most 1,000.
  max_batching_rows = 20
);

-- 4. Use it on DISTINCT addresses and keep the answers in a table, so that each address is sent once:
CREATE OR REPLACE TABLE `my-project.geo.address_answers` AS
SELECT address, `my-project.geo.mollusk_geocode`(address) AS answer
FROM (SELECT DISTINCT full_address AS address FROM `my-project.crm.customers` WHERE full_address IS NOT NULL);

SELECT
  address,
  JSON_VALUE(answer, '$.code') AS code,
  JSON_VALUE(answer, '$.accuracy') AS accuracy,
  CAST(JSON_VALUE(answer, '$.confidence') AS FLOAT64) AS confidence,
  JSON_VALUE(answer, '$.address.formatted') AS formatted,
  ST_GEOGPOINT(CAST(JSON_VALUE(answer, '$.lon') AS FLOAT64), CAST(JSON_VALUE(answer, '$.lat') AS FLOAT64)) AS point
FROM `my-project.geo.address_answers`;
