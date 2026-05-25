-- View that flattens the GA4 nested schema into easy-to-query columns.
-- All other transform queries read from this view, not from raw_events directly.
-- Why a view: GA4 schema has fields buried inside arrays (event_params) and
-- structs (ecommerce). Doing UNNEST in every query is repetitive and error-prone.
-- One view, one source of truth for "how we read GA4".

CREATE OR REPLACE VIEW `powerads-2026.takehome_de_reporting.v_events_flat` AS
SELECT
  event_date,
  event_name,
  event_timestamp,
  user_pseudo_id,

  -- ga_session_id lives inside event_params (an array of key/value pairs).
  -- UNNEST opens the array, then we pick the value where key='ga_session_id'.
  (SELECT value.int_value
   FROM UNNEST(event_params)
   WHERE key = 'ga_session_id') AS ga_session_id,

  -- Ecommerce fields. Only populated on the 'purchase' event.
  -- We use *_in_usd variants so revenue is always in USD across reports.
  ecommerce.transaction_id          AS transaction_id,
  ecommerce.purchase_revenue_in_usd AS purchase_revenue,

  -- Array of items in the cart. Kept as-is; UNNEST only where needed (top products).
  items AS items,

  -- Traffic source (for future enrichment)
  traffic_source.source AS traffic_source,
  traffic_source.medium AS traffic_medium,

  -- Device / geo (for future enrichment)
  device.category AS device_category,
  geo.country     AS country
FROM `powerads-2026.takehome_de_raw.raw_events`;
