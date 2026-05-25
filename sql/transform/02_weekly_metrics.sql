-- Weekly aggregated metrics.
-- Week = ISO week (Monday to Sunday). See docs/ASSUMPTIONS.md.
--
-- Built from v_events_flat (NOT from daily_metrics) because unique counts need
-- to be recomputed at the week grain (a user who bought on Mon AND Wed counts
-- once for the week, not twice).
--
-- Same data quality rules as daily_metrics:
--   - Filter transaction_id = '(not set)' (GA4 missing-value sentinel).
--   - Attribute each transaction / session to the first day it appeared,
--     then group by the ISO week of that day.
-- This guarantees that additive metrics (gross_revenue, total_orders,
-- total_sessions) reconcile EXACTLY with SUM of the daily values.

CREATE OR REPLACE TABLE `powerads-2026.takehome_de_reporting.weekly_metrics` AS

WITH
purchases AS (
  SELECT
    transaction_id,
    ANY_VALUE(user_pseudo_id)              AS user_pseudo_id,
    MAX(purchase_revenue)                  AS purchase_revenue,
    DATE_TRUNC(MIN(event_date), ISOWEEK)   AS week_start
  FROM `powerads-2026.takehome_de_reporting.v_events_flat`
  WHERE event_name = 'purchase'
    AND transaction_id IS NOT NULL
    AND transaction_id != '(not set)'
  GROUP BY transaction_id
),

first_purchase_per_user AS (
  SELECT
    user_pseudo_id,
    MIN(week_start) AS first_purchase_week
  FROM purchases
  GROUP BY user_pseudo_id
),

revenue_orders AS (
  SELECT
    week_start,
    SUM(purchase_revenue)          AS gross_revenue,
    COUNT(DISTINCT transaction_id) AS total_orders
  FROM purchases
  GROUP BY week_start
),

customers AS (
  SELECT
    p.week_start,
    COUNT(DISTINCT p.user_pseudo_id) AS unique_customers,
    COUNT(DISTINCT IF(p.week_start = f.first_purchase_week, p.user_pseudo_id, NULL)) AS new_customers,
    COUNT(DISTINCT IF(p.week_start > f.first_purchase_week, p.user_pseudo_id, NULL)) AS returning_customers
  FROM purchases p
  LEFT JOIN first_purchase_per_user f USING (user_pseudo_id)
  GROUP BY p.week_start
),

sessions AS (
  SELECT
    user_pseudo_id,
    ga_session_id,
    DATE_TRUNC(MIN(event_date), ISOWEEK) AS week_start
  FROM `powerads-2026.takehome_de_reporting.v_events_flat`
  WHERE ga_session_id IS NOT NULL
  GROUP BY user_pseudo_id, ga_session_id
),

sessions_per_week AS (
  SELECT week_start, COUNT(*) AS total_sessions
  FROM sessions
  GROUP BY week_start
)

SELECT
  s.week_start,
  DATE_ADD(s.week_start, INTERVAL 6 DAY)        AS week_end,
  COALESCE(r.gross_revenue, 0)                  AS gross_revenue,
  0.0                                            AS refund_amount,
  COALESCE(r.gross_revenue, 0)                  AS net_revenue,
  COALESCE(r.total_orders, 0)                   AS total_orders,
  SAFE_DIVIDE(r.gross_revenue, r.total_orders)  AS aov,
  COALESCE(c.unique_customers, 0)               AS unique_customers,
  COALESCE(c.new_customers, 0)                  AS new_customers,
  COALESCE(c.returning_customers, 0)            AS returning_customers,
  s.total_sessions,
  SAFE_DIVIDE(r.total_orders, s.total_sessions) AS conversion_rate
FROM sessions_per_week s
LEFT JOIN revenue_orders r USING (week_start)
LEFT JOIN customers      c USING (week_start)
ORDER BY s.week_start;
