"""Extract: copy GA4 events from the public dataset into our raw_events table.

Idempotent by date: running twice for the same range does not duplicate rows.
Implementation: DELETE rows in the target range, then INSERT from source.

Usage:
  python -m src.extract --start-date 2021-01-30 --end-date 2021-01-31
"""

import argparse
from datetime import datetime

from google.cloud import bigquery

from src.auth import get_credentials


PROJECT = "powerads-2026"
DATASET_RAW = "takehome_de_raw"
TABLE_RAW = "raw_events"

SOURCE = "bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*"


def parse_date(s):
    """Accept YYYY-MM-DD or YYYYMMDD."""
    s = s.replace("-", "")
    return datetime.strptime(s, "%Y%m%d").date()


def extract_range(client, start, end):
    """DELETE + INSERT for an inclusive date range."""
    start_suffix = start.strftime("%Y%m%d")
    end_suffix = end.strftime("%Y%m%d")
    target = f"{PROJECT}.{DATASET_RAW}.{TABLE_RAW}"

    # 1) Delete existing rows in the range so a re-run doesn't duplicate.
    delete_sql = f"""
    DELETE FROM `{target}`
    WHERE event_date BETWEEN DATE '{start.isoformat()}' AND DATE '{end.isoformat()}'
    """
    print(f"[1/2] DELETE event_date BETWEEN {start} AND {end}")
    job = client.query(delete_sql)
    job.result()
    print(f"      rows deleted: {job.num_dml_affected_rows:,}")

    # 2) Read from the source with SELECT * EXCEPT(event_date), rebuild row:
    #    - event_date converted STRING -> DATE (required for partitioning)
    #    - all other fields preserved as-is (nested structs kept)
    #    - source_table_suffix = _TABLE_SUFFIX (traceability to the source shard)
    #    - ingestion_ts = CURRENT_TIMESTAMP() (audit trail)
    insert_sql = f"""
    INSERT INTO `{target}`
    SELECT
      PARSE_DATE('%Y%m%d', event_date) AS event_date,
      * EXCEPT(event_date),
      _TABLE_SUFFIX AS source_table_suffix,
      CURRENT_TIMESTAMP() AS ingestion_ts
    FROM `{SOURCE}`
    WHERE _TABLE_SUFFIX BETWEEN '{start_suffix}' AND '{end_suffix}'
    """
    print(f"[2/2] INSERT _TABLE_SUFFIX BETWEEN '{start_suffix}' AND '{end_suffix}'")
    job = client.query(insert_sql)
    job.result()
    inserted = job.num_dml_affected_rows
    bytes_billed = job.total_bytes_billed or 0
    mb = bytes_billed / 1024 / 1024
    cost = (bytes_billed / 2**40) * 5
    print(f"      rows inserted: {inserted:,}")
    print(f"      bytes billed:  {bytes_billed:,} ({mb:,.1f} MB)")
    print(f"      cost USD:      ${cost:.4f}")
    return inserted


def main():
    parser = argparse.ArgumentParser(description="Extract GA4 events to raw_events")
    parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    args = parser.parse_args()

    start = parse_date(args.start_date)
    end = parse_date(args.end_date)
    if start > end:
        raise ValueError(f"start-date {start} > end-date {end}")

    client = bigquery.Client(project=PROJECT, credentials=get_credentials())

    days = (end - start).days + 1
    print(f"Extract: {start} .. {end} ({days} day{'s' if days > 1 else ''})\n")
    extract_range(client, start, end)


if __name__ == "__main__":
    main()
