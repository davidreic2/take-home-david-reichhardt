"""Transform: run all reporting SQL files in order.

Each SQL file uses CREATE OR REPLACE so re-running overwrites cleanly.
Files are executed in alphabetical order, which is why they have a numeric prefix
(00_, 01_, ...) -- it controls the dependency order.

Usage:
  python -m src.transform
"""

import glob
import os

from google.cloud import bigquery

from src.auth import get_credentials


PROJECT = "powerads-2026"
SQL_DIR = os.path.join(os.path.dirname(__file__), "..", "sql", "transform")


def run_sql_file(client, path):
    name = os.path.basename(path)
    with open(path) as f:
        sql = f.read()
    print(f"[run] {name}")
    job = client.query(sql)
    job.result()
    bytes_billed = job.total_bytes_billed or 0
    mb = bytes_billed / 1024 / 1024
    cost = (bytes_billed / 2**40) * 5
    print(f"      bytes billed: {bytes_billed:,} ({mb:,.1f} MB), cost: ${cost:.4f}")


def main():
    client = bigquery.Client(project=PROJECT, credentials=get_credentials())

    files = sorted(glob.glob(os.path.join(SQL_DIR, "*.sql")))
    print(f"Found {len(files)} SQL files in {SQL_DIR}\n")
    for path in files:
        run_sql_file(client, path)
    print(f"\nDone. {len(files)} files executed.")


if __name__ == "__main__":
    main()
