-- How many records a run will use: one per DISTINCT address (geocode_bigquery.py sends each distinct address
-- once). Replace the table and column names. Free to run apart from the bytes BigQuery scans.
SELECT
  COUNT(*) AS rows_in_table,
  COUNT(DISTINCT UPPER(TRIM(full_address))) AS distinct_addresses,
  COUNTIF(full_address IS NULL OR TRIM(full_address) = '') AS empty_addresses  -- not sent, not counted
FROM `my-project.crm.customers`;
