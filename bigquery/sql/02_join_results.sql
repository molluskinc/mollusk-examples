-- Join the geocodes back to the source table, with a GEOGRAPHY point for BigQuery GIS.
-- geocode_bigquery.py wrote `my-project.crm.address_geocodes` keyed by address_key (see address_key.sql).
CREATE OR REPLACE TABLE `my-project.crm.customers_geocoded` AS
SELECT
  c.*,
  g.code AS geocode_code,
  g.accuracy AS geocode_accuracy,     -- rooftop, address_point, parcel, range, street, zip, city
  g.confidence AS geocode_confidence,
  g.formatted AS geocode_formatted,
  g.notes AS geocode_notes,
  g.county_fips,
  g.parcel_id,
  IF(g.lat IS NULL, NULL, ST_GEOGPOINT(g.lon, g.lat)) AS geocode_point
FROM `my-project.crm.customers` AS c
LEFT JOIN `my-project.crm.address_geocodes` AS g
  ON g.address_key = TO_HEX(MD5(CONCAT(UPPER(TRIM(IFNULL(CAST(c.full_address AS STRING), ''))), '|', '', '|', '', '|', '', '|', '')));

-- Building-level points only (keep rooftop, address_point and parcel):
SELECT COUNT(*) AS building_level
FROM `my-project.crm.customers_geocoded`
WHERE geocode_accuracy IN ('rooftop', 'address_point', 'parcel');

-- What did not match, by code and note, to fix the input:
SELECT geocode_code, geocode_notes, COUNT(*) AS n
FROM `my-project.crm.customers_geocoded`
WHERE geocode_code IS NULL OR geocode_code NOT IN ('OK', 'APPROXIMATE')
GROUP BY 1, 2
ORDER BY n DESC;
