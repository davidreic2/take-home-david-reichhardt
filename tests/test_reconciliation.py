"""Reconciliation and data quality tests for the reporting tables.

Run after a successful pipeline execution:
  pytest tests/

Each test runs one small query against BigQuery. Costs a fraction of a cent.
"""

import pytest
from google.cloud import bigquery

from src.auth import get_credentials


PROJECT = "powerads-2026"
DATASET = "takehome_de_reporting"

# Reconciliation tolerance in USD. Strict equality on floats is fragile.
# Applied to revenue and refund (FLOAT64). orders/sessions are INT64 so
# strict equality there is fine.
FLOAT_TOLERANCE = 0.01


@pytest.fixture(scope="module")
def client():
    try:
        creds = get_credentials()
    except Exception as e:
        pytest.skip(f"No Google credentials available ({type(e).__name__}: {e}). "
                    "Run `gcloud auth application-default login` or set "
                    "GOOGLE_APPLICATION_CREDENTIALS to a service account key file.")
    return bigquery.Client(project=PROJECT, credentials=creds)


def _one_row(client, sql):
    return list(client.query(sql).result())[0]


def test_revenue_reconciles(client):
    """Sum of daily gross_revenue must equal sum of weekly gross_revenue (USD)."""
    r = _one_row(client, f"""
        SELECT
          (SELECT SUM(gross_revenue) FROM `{PROJECT}.{DATASET}.daily_metrics`)  AS daily,
          (SELECT SUM(gross_revenue) FROM `{PROJECT}.{DATASET}.weekly_metrics`) AS weekly
    """)
    assert abs(r.daily - r.weekly) < FLOAT_TOLERANCE, (
        f"daily ${r.daily} != weekly ${r.weekly}"
    )


def test_orders_reconciles(client):
    """Sum of daily orders must equal sum of weekly orders."""
    r = _one_row(client, f"""
        SELECT
          (SELECT SUM(total_orders) FROM `{PROJECT}.{DATASET}.daily_metrics`)  AS daily,
          (SELECT SUM(total_orders) FROM `{PROJECT}.{DATASET}.weekly_metrics`) AS weekly
    """)
    assert r.daily == r.weekly, f"daily {r.daily} != weekly {r.weekly}"


def test_sessions_reconciles(client):
    """Sum of daily sessions must equal sum of weekly sessions."""
    r = _one_row(client, f"""
        SELECT
          (SELECT SUM(total_sessions) FROM `{PROJECT}.{DATASET}.daily_metrics`)  AS daily,
          (SELECT SUM(total_sessions) FROM `{PROJECT}.{DATASET}.weekly_metrics`) AS weekly
    """)
    assert r.daily == r.weekly, f"daily {r.daily} != weekly {r.weekly}"


def test_daily_dates_are_unique(client):
    """Daily table must have exactly one row per event_date."""
    r = _one_row(client, f"""
        SELECT COUNT(*) AS total, COUNT(DISTINCT event_date) AS distinct_dates
        FROM `{PROJECT}.{DATASET}.daily_metrics`
    """)
    assert r.total == r.distinct_dates, f"{r.total} rows but only {r.distinct_dates} distinct dates"


def test_weekly_weeks_are_unique(client):
    """Weekly table must have exactly one row per week_start."""
    r = _one_row(client, f"""
        SELECT COUNT(*) AS total, COUNT(DISTINCT week_start) AS distinct_weeks
        FROM `{PROJECT}.{DATASET}.weekly_metrics`
    """)
    assert r.total == r.distinct_weeks


def test_refund_amount_is_zero(client):
    """Documents the assumption: no 'refund' events exist in this dataset."""
    r = _one_row(client, f"""
        SELECT
          (SELECT SUM(refund_amount) FROM `{PROJECT}.{DATASET}.daily_metrics`)  AS daily,
          (SELECT SUM(refund_amount) FROM `{PROJECT}.{DATASET}.weekly_metrics`) AS weekly
    """)
    assert abs(r.daily) < FLOAT_TOLERANCE, f"daily refund_amount = {r.daily}"
    assert abs(r.weekly) < FLOAT_TOLERANCE, f"weekly refund_amount = {r.weekly}"


def test_no_negative_metrics(client):
    """Sanity: revenue, orders, sessions and customer counts must be >= 0."""
    r = _one_row(client, f"""
        SELECT COUNT(*) AS bad
        FROM `{PROJECT}.{DATASET}.daily_metrics`
        WHERE gross_revenue < 0
           OR total_orders < 0
           OR total_sessions < 0
           OR unique_customers < 0
    """)
    assert r.bad == 0, f"{r.bad} daily rows have negative metrics"
