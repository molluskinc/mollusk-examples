"""Geocode the addresses of a BigQuery table with the Mollusk Geocoder bulk API and load the results back.

    pip install -r requirements.txt
    export MOLLUSK_API_KEY=mgk_live_...        # or mgk_test_... to try it: sample data, never counted
    python geocode_bigquery.py \\
        --source my-project.crm.customers --address-column full_address \\
        --dest my-project.crm.address_geocodes --dry-run

1. Reads the DISTINCT addresses of the source table (each distinct address is geocoded once: every address sent
   is one record of your plan), skipping those already in --dest.
2. Sends them through POST /v1/geocode/bulk in calls sized to your key's rate limit.
3. Loads the results into --dest (one row per distinct address, keyed by address_key) with load jobs.
4. Join them back with sql/02_join_results.sql.

The address_key is the same expression in the script and in the SQL (sql/address_key.sql): a hash of the
address columns, so the results table can be joined to any table that has the same columns.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import time
from typing import Dict, Iterator, List, Optional, Tuple

from mollusk_bulk import RESULT_COLUMNS, BulkClient, geocode_item

PART_ARGS = ("address", "street", "city", "state", "zip")


def address_key_sql(columns: Dict[str, str], alias: str = "") -> str:
    """The key expression: TO_HEX(MD5()) of the address parts, trimmed and upper-cased, joined with "|".
    Keep it identical wherever it is used (see sql/address_key.sql)."""
    prefix = f"{alias}." if alias else ""
    parts = [
        f"UPPER(TRIM(IFNULL(CAST({prefix}`{columns[p]}` AS STRING), '')))" if p in columns else "''" for p in PART_ARGS
    ]
    return "TO_HEX(MD5(CONCAT(" + ", '|', ".join(parts) + ")))"


def distinct_addresses_sql(source: str, columns: Dict[str, str], dest_exists: bool, dest: str) -> str:
    key = address_key_sql(columns, "s")
    selects = ",\n  ".join(f"ANY_VALUE(s.`{col}`) AS {part}" for part, col in columns.items())
    sql = f"SELECT\n  {key} AS address_key,\n  {selects}\nFROM `{source}` AS s\nGROUP BY address_key"
    if dest_exists:
        sql = f"SELECT a.* FROM ({sql}) AS a\nLEFT JOIN `{dest}` AS d USING (address_key)\nWHERE d.address_key IS NULL"
    return sql


def dest_schema(bigquery):
    return (
        [bigquery.SchemaField("address_key", "STRING", mode="REQUIRED")]
        + [bigquery.SchemaField(name, typ) for name, typ in RESULT_COLUMNS]
        + [bigquery.SchemaField("geocoded_at", "TIMESTAMP")]
    )


def rows_to_items(rows) -> Iterator[Tuple[str, Optional[Dict[str, str]]]]:
    for r in rows:
        d = dict(r.items())
        yield d["address_key"], geocode_item(**{p: d.get(p) for p in PART_ARGS})


def load_rows(client, bigquery, dest: str, rows: List[Dict]) -> None:
    """One load job of newline-delimited JSON (load jobs are free; streaming inserts are not)."""
    buf = io.BytesIO("\n".join(json.dumps(r) for r in rows).encode("utf-8"))
    cfg = bigquery.LoadJobConfig(
        schema=dest_schema(bigquery),
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        create_disposition=bigquery.CreateDisposition.CREATE_IF_NEEDED,
    )
    client.load_table_from_file(buf, dest, job_config=cfg).result()


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True, help="project.dataset.table with the addresses")
    for p in PART_ARGS:
        ap.add_argument(f"--{p}-column", dest=p, help=f"column with the {p}")
    ap.add_argument("--dest", required=True, help="project.dataset.table for the results (created if missing)")
    ap.add_argument("--project", help="project that runs the BigQuery jobs (default: from the environment)")
    ap.add_argument("--limit", type=int, help="geocode at most this many distinct addresses")
    ap.add_argument("--load-every", type=int, default=50_000, help="rows per load job (default 50,000)")
    ap.add_argument("--dry-run", action="store_true", help="count the addresses to send (the records) and stop")
    args = ap.parse_args(argv)

    columns = {p: getattr(args, p) for p in PART_ARGS if getattr(args, p)}
    if not columns or ("address" in columns and "street" in columns):
        ap.error("give --address-column, or --street-column with any of --city/--state/--zip-column")

    from google.api_core.exceptions import NotFound
    from google.cloud import bigquery

    bq = bigquery.Client(project=args.project)
    try:
        bq.get_table(args.dest)
        dest_exists = True
    except NotFound:
        dest_exists = False

    sql = distinct_addresses_sql(args.source, columns, dest_exists, args.dest)
    if args.limit:
        sql += f"\nLIMIT {int(args.limit)}"
    count = next(iter(bq.query(f"SELECT COUNT(*) AS n FROM ({sql})").result()))["n"]
    print(f"{count:,} distinct addresses to geocode (at most {count:,} records; empty ones are not sent).")
    if args.dry_run or count == 0:
        return 0

    api = BulkClient(os.environ.get("MOLLUSK_API_KEY", ""))
    rows = bq.query(sql).result(page_size=10_000)  # streamed page by page
    batch: List[Dict] = []
    done = 0
    t0 = time.monotonic()
    for key, row in api.geocode_stream(rows_to_items(rows)):
        row["address_key"] = key
        row["geocoded_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        batch.append(row)
        done += 1
        if len(batch) >= args.load_every:
            load_rows(bq, bigquery, args.dest, batch)
            batch = []
            rate = done / max(1e-6, time.monotonic() - t0)
            print(f"{done:,}/{count:,} loaded ({rate:,.0f}/s; records left this month: {api.quota_remaining})")
    if batch:
        load_rows(bq, bigquery, args.dest, batch)
    print(f"Done: {done:,} rows in {args.dest}. Data version {api.data_version}.")
    if api.attribution:
        print("Show this attribution where you show or share the results: " + "; ".join(api.attribution))
    return 0


if __name__ == "__main__":
    sys.exit(main())
