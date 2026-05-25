-- Daily aggregated metrics: revenue, orders, customers, traffic.
-- One row per event_date. Built from v_events_flat.
--
-- Two important data quality rules (see docs/ASSUMPTIONS.md):
--   1. Filter out transaction_id = '(not set)'. GA4 uses this literal string
--      when the dev did not pass a real transaction_id. Treating them as a
--      single transaction would inflate counts.
--   2. Attribute each transaction to the FIRST day it appears in the data.
--      A 'purchase' event can be emitted on multiple days for the same
--      transaction (e.g. order spans midnight). Without this attribution,
--      daily totals would not reconcile with weekly totals.
--
-- Metric definitions:
--   gross_revenue       = SUM(revenue) of transactions attributed to the day
--   refund_amount       = 0    (no 'refund' events exist in this dataset)
--   net_revenue         = gross_revenue - refund_amount
--   total_orders        = COUNT(DISTINCT transaction_id) attributed to the day
--   aov                 = gross_revenue / total_orders
--   unique_customers    = COUNT(DISTINCT user_pseudo_id) who purchased that day
--   new_customers       = customers whose first ever purchase was that day
--   returning_customers = customers who purchased before that day too
--   total_sessions      = sessions started on that day
--   conversion_rate     = total_orders / total_sessions

CREATE OR REPLACE TABLE `powerads-2026.takehome_de_reporting.daily_metrics` AS

WITH
-- One row per real transaction, attributed to the first day it appeared.
-- 16 transactions in the dataset are tied to >1 user_pseudo_id; we take any
-- of them (ANY_VALUE) to keep a single row per transaction.
-- MAX(purchase_revenue) is used instead of ANY_VALUE because the same
-- transaction can have slightly different revenue values across its duplicate
-- events; MAX is deterministic and reconciles between daily and weekly.
purchases AS (
  SELECT
    transaction_id,
    ANY_VALUE(user_pseudo_id)   AS user_pseudo_id,
    MAX(purchase_revenue)       AS purchase_revenue,
    MIN(event_date)             AS event_date
  FROM `powerads-2026.takehome_de_reporting.v_events_flat`
  WHERE event_name = 'purchase'
    AND transaction_id IS NOT NULL
    AND transaction_id != '(not set)'
  GROUP BY transaction_id
),

-- For each buyer, find their first ever purchase date (for new vs returning).
first_purchase_per_user AS (
  SELECT
    user_pseudo_id,
    MIN(event_date) AS first_purchase_date
  FROM purchases
  GROUP BY user_pseudo_id
),

revenue_orders AS (
  SELECT
    event_date,
    SUM(purchase_revenue)          AS gross_revenue,
    COUNT(DISTINCT transaction_id) AS total_orders
  FROM purchases
  GROUP BY event_date
),

customers AS (
  SELECT
    p.event_date,
    COUNT(DISTINCT p.user_pseudo_id) AS unique_customers,
    COUNT(DISTINCT IF(p.event_date = f.first_purchase_date, p.user_pseudo_id, NULL)) AS new_customers,
    COUNT(DISTINCT IF(p.event_date > f.first_purchase_date, p.user_pseudo_id, NULL)) AS returning_customers
  FROM purchases p
  LEFT JOIN first_purchase_per_user f USING (user_pseudo_id)
  GROUP BY p.event_date
),

-- One row per session, attributed to the first day the session appeared.
sessions AS (
  SELECT
    user_pseudo_id,
    ga_session_id,
    MIN(event_date) AS event_date
  FROM `powerads-2026.takehome_de_reporting.v_events_flat`
  WHERE ga_session_id IS NOT NULL
  GROUP BY user_pseudo_id, ga_session_id
),

sessions_per_day AS (
  SELECT event_date, COUNT(*) AS total_sessions
  FROM sessions
  GROUP BY event_date
)

-- Final join, driven by sessions_per_day (every active day has sessions).
SELECT
  s.event_date,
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
FROM sessions_per_day s
LEFT JOIN revenue_orders r USING (event_date)
LEFT JOIN customers      c USING (event_date)
ORDER BY s.event_date;
