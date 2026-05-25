# Production Pipeline Design (Part 5)

How the pipeline in this repository would run automatically every day on
Google Cloud. The code in `src/` runs the same logic locally; the
production setup adds scheduling, retries, and observability around it.

## At a glance

```
                  ┌────────────────────────┐
                  │   Cloud Scheduler      │ daily 06:00 UTC
                  │   (cron: "0 6 * * *")  │
                  └──────────┬─────────────┘
                             │ triggers
                             ▼
                  ┌────────────────────────┐
                  │   Cloud Run Job        │
                  │   "take-home-pipeline" │
                  │                        │
                  │   extract  →  transform│
                  │           →  load_sheets│
                  └──────┬──────┬──────────┘
                         │      │
                         │      └──► BigQuery (raw + reporting)
                         │
                         └──► Google Sheets API
                                       │
                  (on failure)         │
                         │             │
                         ▼             ▼
                  ┌──────────┐   ┌──────────┐
                  │ Cloud    │   │ Cloud    │
                  │ Logging  │   │ Monitoring│
                  └──────────┘   └────┬─────┘
                                      │ alert
                                      ▼
                                 ┌────────┐
                                 │ Email  │
                                 │ /Slack │
                                 └────────┘
```

## GCP services

| Service | Role |
|---|---|
| Cloud Run Jobs | Run the pipeline container on a schedule. Pay per execution, no always-on cost. |
| Cloud Scheduler | Managed cron that triggers the Cloud Run Job. |
| Artifact Registry | Stores the container image. |
| Service Account | Identity for the pipeline, attached to the Cloud Run Job. No key file in the image. |
| BigQuery | Storage + SQL compute for raw and reporting tables. |
| Google Sheets | Final reporting surface (specified by the assignment). |
| Cloud Logging | Captures stdout/stderr from each run. |
| Cloud Monitoring | Alerts on failures and missing runs. |

## Scheduling

- **Frequency**: daily, 06:00 UTC.
- **Cron expression**: `0 6 * * *`.
- **Why this time**: GA4 BigQuery export tables are published a few hours
  after midnight in the property's timezone. 06:00 UTC is a safe buffer.
- **Date arguments**: by default the job ingests yesterday only. Backfills
  are triggered manually with a wider date range.

## Failure handling

- **Step isolation**: `orchestrate.py` runs each step as a subprocess. If
  `extract` fails, `transform` and `load_sheets` do not run. The exit code
  propagates back to Cloud Run, which marks the job as failed.
- **Alerts**: a Cloud Monitoring log-based metric fires on any
  `severity=ERROR` log line. Alerts route to email and Slack.
- **Missing-run alert**: a Cloud Monitoring check verifies that a
  successful run happened in the last 26 hours. If not, it alerts.

## Retry strategy

| Scenario | Handling |
|---|---|
| Transient BigQuery 5xx | Cloud Run native retry (2 attempts with backoff). |
| Sheets API rate limit (429) | gspread retries internally; we also batch writes per tab. |
| Source data not ready yet | Job fails fast, alert fires, manual re-run when source publishes. |
| Bad input data | Handled in SQL with `WHERE` filters; no retry needed. |
| Bug in code | Job fails; fix, redeploy, manual backfill. |

## Logging and monitoring

- Each step prints rows processed, bytes billed, cost (USD), and duration.
  Cloud Run captures stdout into Cloud Logging automatically.
- A `rows_ingested` custom metric is written from `extract.py`; an alert
  fires if it drops to zero on a day the source should have published.
- `pytest tests/` runs the reconciliation checks; it can be wired in as a
  post-deploy smoke test.

## Incremental loading strategy

The local pipeline already supports incremental loading via `--start-date`
and `--end-date`. The DELETE+INSERT pattern guarantees idempotency:
re-running the same date range produces the same final state.

For production:

- **Default mode**: ingest yesterday only.
  ```
  python -m src.orchestrate \
    --start-date $(date -u -d 'yesterday' +%F) \
    --end-date   $(date -u -d 'yesterday' +%F)
  ```
- **Backfill mode**: pass a wider range manually.
  ```
  python -m src.orchestrate --start-date 2020-11-01 --end-date 2021-01-31
  ```

## Google Sheets update strategy

Each tab is cleared and rewritten from scratch on every run.

- Trivially idempotent — no duplicate rows, no stale dates.
- Simple to reason about and defend.
- Write traffic grows with dataset size; at 92 daily rows + ~40 product
  rows it is well under the Sheets API quota.

For a much larger dataset, the switch would be to range-based upsert:
read existing keys from the sheet, compute the delta vs BigQuery, append
only the new rows.
