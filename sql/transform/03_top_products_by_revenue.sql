-- Top 20 products by total revenue (all-time, across the entire dataset).
-- Source: the 'items' array inside each 'purchase' event.

CREATE OR REPLACE TABLE `powerads-2026.takehome_de_reporting.top_products_by_revenue` AS

WITH purchase_items AS (
  -- UNNEST opens the items array so each item becomes its own row.
  -- The comma after the table is an implicit CROSS JOIN with UNNEST.
  SELECT
    item.item_id,
    item.item_name,
    item.item_revenue_in_usd AS item_revenue,
    item.quantity
  FROM `powerads-2026.takehome_de_reporting.v_events_flat`,
       UNNEST(items) AS item
  WHERE event_name = 'purchase'
)
SELECT
  item_name,
  ROUND(SUM(item_revenue), 2)            AS total_revenue,
  SUM(quantity)                          AS total_quantity,
  RANK() OVER (ORDER BY SUM(item_revenue) DESC) AS rank_position
FROM purchase_items
WHERE item_name IS NOT NULL
GROUP BY item_name
QUALIFY rank_position <= 20
ORDER BY rank_position;
