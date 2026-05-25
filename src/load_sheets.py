"""Load reporting tables from BigQuery into Google Sheets.

Four tabs are produced, each a clean single table (headers in row 1, data
below):
  - "Daily Metrics"             : daily_metrics  (one row per day)
  - "Weekly Metrics"            : weekly_metrics (one row per ISO week)
  - "Top Products by Revenue"   : top 20 all-time
  - "Top Products by Quantity"  : top 20 all-time

Update strategy: each tab is cleared and rewritten from scratch on every run.
This guarantees no duplicate rows and no stale dates lingering in the sheet.
For a 92-day dataset this is cheap; for a longer running pipeline we would
switch to range-based upsert (see docs/ARCHITECTURE.md).

Usage:
  python -m src.load_sheets
"""

import os
from datetime import date, datetime, timezone

import gspread
from google.cloud import bigquery

from src.auth import get_credentials


PROJECT = "powerads-2026"
DATASET = "takehome_de_reporting"
SHEET_ID = os.environ.get(
    "SHEET_ID",
    "1qJFUA06Fn65FdCvZySP57qni3B2kAbgFWHn2CIX-kQw",
)

# gspread needs both Sheets and Drive scopes (the latter for open_by_key).
SHEETS_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def serialize(value):
    """Convert a BigQuery value to something the Sheets API accepts."""
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, float):
        return round(value, 4)
    return value


def query_to_rows(client, sql):
    """Run a query and return [headers, data_row_0, data_row_1, ...]."""
    rows = list(client.query(sql).result())
    if not rows:
        return []
    headers = list(rows[0].keys())
    data = [[serialize(v) for v in r.values()] for r in rows]
    return [headers] + data


def get_or_create_worksheet(spreadsheet, title, rows=1000, cols=20):
    try:
        return spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        return spreadsheet.add_worksheet(title, rows=rows, cols=cols)


def write_tab(spreadsheet, title, rows):
    ws = get_or_create_worksheet(spreadsheet, title)
    ws.clear()
    # USER_ENTERED so dates/numbers are typed correctly in the sheet.
    ws.update(range_name="A1", values=rows, value_input_option="USER_ENTERED")
    print(f"  {title!r}: {len(rows)} rows written")


# One function per tab. Each returns a flat list of rows (row 0 = headers).
# Tabs are independent — no shared layout, no section headers, no separators.

def daily_metrics_rows(client):
    return query_to_rows(client, f"""
        SELECT *
        FROM `{PROJECT}.{DATASET}.daily_metrics`
        ORDER BY event_date
    """)


def weekly_metrics_rows(client):
    return query_to_rows(client, f"""
        SELECT *
        FROM `{PROJECT}.{DATASET}.weekly_metrics`
        ORDER BY week_start
    """)


def top_products_by_revenue_rows(client):
    return query_to_rows(client, f"""
        SELECT rank_position, item_name, total_revenue, total_quantity
        FROM `{PROJECT}.{DATASET}.top_products_by_revenue`
        ORDER BY rank_position
    """)


def top_products_by_quantity_rows(client):
    return query_to_rows(client, f"""
        SELECT rank_position, item_name, total_quantity, total_revenue
        FROM `{PROJECT}.{DATASET}.top_products_by_quantity`
        ORDER BY rank_position
    """)


TABS = [
    ("Daily Metrics", daily_metrics_rows),
    ("Weekly Metrics", weekly_metrics_rows),
    ("Top Products by Revenue", top_products_by_revenue_rows),
    ("Top Products by Quantity", top_products_by_quantity_rows),
]


def main():
    # BigQuery client (default cloud-platform scope is fine)
    bq_client = bigquery.Client(project=PROJECT, credentials=get_credentials())

    # Sheets client needs explicit scopes. With a service account key, scopes
    # are applied at credential creation. With user ADC (`gcloud auth
    # application-default login`), the user must have re-authenticated with
    # those scopes — see README for the exact gcloud command.
    gc = gspread.authorize(get_credentials(scopes=SHEETS_SCOPES))
    spreadsheet = gc.open_by_key(SHEET_ID)
    print(f"Sheet: {spreadsheet.title} ({spreadsheet.url})")

    for title, builder in TABS:
        print(f"Building {title!r}...")
        write_tab(spreadsheet, title, builder(bq_client))

    # Remove the default "Sheet1" if it is still present.
    for ws in spreadsheet.worksheets():
        if ws.title == "Sheet1":
            spreadsheet.del_worksheet(ws)
            print("  removed default 'Sheet1'")
            break

    print(f"\nDone. View at: {spreadsheet.url}")


if __name__ == "__main__":
    main()
