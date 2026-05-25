# Assumptions and Definitions

Decisions taken during this assignment that are not obvious from the spec.
Each item answers "what did I choose, why, and what is the alternative".

## Dataset coverage

- **Date range**: 2020-11-01 to 2021-01-31 (92 days). This is the full range
  available in `bigquery-public-data.ga4_obfuscated_sample_ecommerce`.
- **All rows preserved**: no row-level filtering in the raw layer (we keep
  every event). Filtering happens in the reporting layer.

## Metric definitions

### Gross Revenue
Sum of `ecommerce.purchase_revenue_in_usd` over deduplicated `purchase` events.

### Refund Amount
**Zero.** The dataset contains zero events with `event_name = 'refund'`
(verified by `SELECT COUNT(*) FROM raw_events WHERE event_name = 'refund'`).
Rather than invent a synthetic refund value, we report `0.0` honestly and
document it here. The column exists in the reporting tables so the schema
is ready when refund events do start appearing.

### Net Revenue
`gross_revenue - refund_amount`. Equals `gross_revenue` for this dataset.

### Total Orders
`COUNT(DISTINCT transaction_id)` over deduplicated `purchase` events.

### AOV (Average Order Value)
`gross_revenue / total_orders`. Uses `SAFE_DIVIDE` to return NULL on days
with zero orders (instead of a divide-by-zero error).

### Unique Customers
`COUNT(DISTINCT user_pseudo_id)` over `purchase` events. **A customer is
someone who bought**, not just someone who visited. If "Unique Visitors"
were needed it would be a separate metric over all events.

### New vs Returning Customers
For each buyer we compute their first-ever purchase date. On any given day:
- **new** = customers whose first-ever purchase was that day.
- **returning** = customers who purchased that day and also purchased on
  some previous day.

The labels apply to *daily* (was the first purchase today?) and *weekly*
(was the first purchase this week?) independently.

### Total Sessions
`COUNT(DISTINCT user_pseudo_id + ga_session_id)`. A session is attributed
to the **first day it appeared** (some sessions span midnight).

### Conversion Rate
`total_orders / total_sessions`. Standard ecommerce/GA definition.

## Data quality rules applied in the reporting layer

### `transaction_id = '(not set)'` is excluded
GA4 emits the literal string `'(not set)'` when the developer did not pass
a real transaction_id on the `purchase` event. There are **767 distinct
users** with this value in the dataset. Treating it as a single transaction
would inflate order counts. We exclude these rows from `daily_metrics`,
`weekly_metrics`, and both `top_products_*` tables.

### Same transaction across multiple days
A `purchase` event can be emitted on multiple calendar days for the same
`transaction_id` (e.g. order placed near midnight). We attribute the
transaction to the **first day it appeared** (`MIN(event_date)`). Without
this, the same order would be counted on both days and weekly totals
would not reconcile with daily totals.

### Same transaction across multiple users
16 transactions in the dataset appear under more than one `user_pseudo_id`.
We dedupe by `transaction_id` only and use `ANY_VALUE(user_pseudo_id)` to
keep one row per transaction.

### Same transaction with different revenue values
The same `transaction_id` can appear with slightly different
`purchase_revenue` across its duplicate events. We take `MAX()` (a
deterministic choice that reconciles between daily and weekly tables).
`ANY_VALUE()` would not be deterministic and the daily and weekly totals
could disagree on different query runs.

## Week definition

**ISO week, Monday to Sunday.**

In BigQuery: `DATE_TRUNC(event_date, ISOWEEK)` returns the Monday of the
week containing `event_date`. We expose both `week_start` (the Monday) and
`week_end` (`week_start + 6 days`, the Sunday).

Why ISO instead of "week starts on Sunday": ISO is the international
standard, used by Postgres, BigQuery, and most analytics tools by default.
Easy to defend.

The first ISO week in the dataset (2020-W44, starting Mon 2020-10-26) only
contains data for one day (Sun 2020-11-01), because the source data starts
on Nov 1. This is a real partial week; we keep the row to be honest about
what is in the data.

## Currency

All revenue values are in **USD**, taken from the `*_in_usd` fields
(`purchase_revenue_in_usd`, `item_revenue_in_usd`). The dataset also has
non-USD versions; we ignore them because GA4 already provides the USD
conversion natively.

## Top products

- **Top 20 by Revenue** (all-time): products ranked by the sum of
  `item_revenue_in_usd` across all `purchase` events in the dataset.
- **Top 20 by Quantity** (all-time): same source, ranked by sum of
  `quantity`.
- We use `RANK()` instead of `ROW_NUMBER()` so ties get the same rank.
- Products with `item_name IS NULL` are excluded.
- All-time (not per-day) because the assignment asks for "Top Products"
  without a time grain. Per-day top products would explode to ~2000 rows
  for a 92-day dataset.
- **Each top-products report lives in its own Sheets tab** rather than
  being appended to the Daily Metrics tab. The Daily Metrics tab is
  required to have metrics "align correctly by day" (Part 3 Tab 1);
  all-time top products do not align by day, so mixing them in would
  break that contract. Putting each table in its own tab also keeps
  the layout machine-readable (row 1 = headers, rows 2+ = data; no
  section separators).

## Customer attribution: same user under multiple `user_pseudo_id`

We do not attempt to identify the same person across multiple cookies. GA4
exposes both `user_pseudo_id` (cookie) and `user_id` (set by the site when
the user signs in). The obfuscated sample dataset has very few `user_id`
values, so we use `user_pseudo_id` everywhere. In a real production
pipeline we would prefer `user_id` when available and fall back to
`user_pseudo_id`.

