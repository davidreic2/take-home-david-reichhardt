-- Top 20 products by total quantity sold (all-time, across the entire dataset).
-- Same source as top_products_by_revenue, ranked differently.

CREATE OR REPLACE TABLE `powerads-2026.takehome_de_reporting.top_products_by_quantity` AS

WITH purchase_items AS (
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
  SUM(quantity)                          AS total_quantity,
  ROUND(SUM(item_revenue), 2)            AS total_revenue,
  RANK() OVER (ORDER BY SUM(quantity) DESC) AS rank_position
FROM purchase_items
WHERE item_name IS NOT NULL
GROUP BY item_name
QUALIFY rank_position <= 20
ORDER BY rank_position;
