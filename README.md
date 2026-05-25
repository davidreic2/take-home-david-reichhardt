# Data Engineer Take-Home Assignment

End-to-end ETL pipeline built on Google Cloud:

```
BigQuery public dataset           Our BigQuery dataset             Google Sheets
(GA4 ecommerce events)    →       raw_events (raw layer)     →     4 reporting tabs
                                  reporting tables
                                  (5 SQL transforms)
```

- **Source**: `bigquery-public-data.ga4_obfuscated_sample_ecommerce` (92 days,
  ~4.3M events, Nov 2020 to Jan 2021).
- **Storage**: BigQuery, project `powerads-2026`, datasets `takehome_de_raw`
  and `takehome_de_reporting`.
- **Output**: a public Google Sheet with four tabs.

## Output

**Google Sheet** (publicly viewable, no permission request needed):
https://docs.google.com/spreadsheets/d/1qJFUA06Fn65FdCvZySP57qni3B2kAbgFWHn2CIX-kQw/edit

Each tab is a single clean table (row 1 = headers, rows 2+ = data):

| Tab | Rows | Content |
|---|---|---|
| Daily Metrics | 92 | one row per day with revenue/orders/customers/sessions/conversion |
| Weekly Metrics | 14 | one row per ISO week, same metrics aggregated |
| Top Products by Revenue | 20 | all-time top 20 by `SUM(item_revenue_in_usd)` |
| Top Products by Quantity | 20 | all-time top 20 by `SUM(quantity)` |

## What it does

1. **Extract** (`src/extract.py`): copy GA4 events from the public dataset
   into our `raw_events` table, incremental by date. Idempotent on rerun:
   `DELETE` the target date range then `INSERT` from source. If the
   `DELETE` succeeds and the `INSERT` fails, the next run repeats the
   same range and converges to the same state.
2. **Transform** (`src/transform.py` + `sql/transform/*.sql`): build a view
   that flattens the GA4 nested schema, then create 4 reporting tables.
3. **Load Sheets** (`src/load_sheets.py`): push the 4 reporting tables into
   4 dedicated tabs. Each tab is cleared and rewritten on every run.
4. **Orchestrate** (`src/orchestrate.py`): run all 3 steps in sequence.

## Setup

> **For reviewers**: you do not need to run any code to evaluate this submission. The Google Sheet linked above is publicly viewable and reflects the final pipeline output. The setup below is for anyone who wants to re-run locally.

```bash
# Python 3.13 + venv
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Authenticate against GCP. ADC (Application Default Credentials) is
# the recommended path. Sheets needs explicit OAuth scopes:
gcloud auth application-default login \
    --scopes=openid,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/spreadsheets,https://www.googleapis.com/auth/drive

# Alternative: point GOOGLE_APPLICATION_CREDENTIALS at your own
# service account JSON (with bigquery.dataEditor + bigquery.jobUser
# on this project and Editor on the Sheet).

# Optional: copy env template
cp .env.example .env
```

## Run

```bash
# One-time: create the raw_events table (idempotent)
python -m src.init_raw_table

# Ingest a date range, then transform, then push to Sheets
python -m src.orchestrate \
    --start-date 2020-11-01 \
    --end-date   2021-01-31

# Or run each step individually
python -m src.extract --start-date 2021-01-30 --end-date 2021-01-31
python -m src.transform
python -m src.load_sheets
```

## Tests

```bash
pytest tests/ -v
```

Tests cover:
- Sum of daily revenue equals sum of weekly revenue (reconciliation).
- Same for orders and sessions.
- No duplicate dates in `daily_metrics`.
- No duplicate weeks in `weekly_metrics`.
- `refund_amount` is zero (documents the dataset assumption).
- No negative metrics.

## Project layout

```
.
├── README.md                  this file
├── requirements.txt           Python deps (4, pinned)
├── .env.example               environment variable template
│
├── config/
│   └── settings.yaml.example  project/dataset/sheet config template
│
├── src/
│   ├── auth.py                ADC + service-account-key resolution
│   ├── init_raw_table.py      create the raw_events table (run once)
│   ├── extract.py             public dataset → raw_events
│   ├── transform.py           run all SQL files in sql/transform/
│   ├── load_sheets.py         reporting tables → 4 Google Sheets tabs
│   └── orchestrate.py         end-to-end: extract → transform → load
│
├── sql/
│   └── transform/
│       ├── 00_v_events_flat.sql            view that flattens GA4 nested schema
│       ├── 01_daily_metrics.sql            daily metrics (one row per day)
│       ├── 02_weekly_metrics.sql           weekly metrics (one row per ISO week)
│       ├── 03_top_products_by_revenue.sql  top 20 products by revenue
│       └── 04_top_products_by_quantity.sql top 20 products by quantity sold
│
├── tests/
│   └── test_reconciliation.py reconciliation + data quality tests
│
└── docs/
    ├── ARCHITECTURE.md        production design (Part 5)
    └── ASSUMPTIONS.md         every decision that is not obvious from the spec
```

## Decisions documented in [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md)

Short list (full rationale in the doc):
- Refunds reported as 0 (no `refund` events exist in this dataset; documented honestly).
- Week = ISO Mon-Sun.
- "Unique customers" = buyers, not visitors.
- "New" customer = first-ever purchase happened today / this week.
- Each transaction is attributed to the first day it appeared (so daily and
  weekly totals reconcile for additive metrics).
- `transaction_id = '(not set)'` is filtered out (it is a GA4 sentinel for
  missing values, present in 767 users).
- `MAX(purchase_revenue)` is used to deduplicate the same transaction across
  multiple events, so daily and weekly numbers match.

## Production deployment

Not deployed. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the
production design (Cloud Run Jobs + Cloud Scheduler + Cloud Logging +
Cloud Monitoring).
