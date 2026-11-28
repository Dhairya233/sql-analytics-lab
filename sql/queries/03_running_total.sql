-- Monthly revenue, the running total so far, and the change from the previous month.
-- Concepts: CTE (WITH), window functions SUM() OVER and LAG().
WITH monthly AS (
    SELECT strftime('%Y-%m', o.order_date) AS month,
           SUM(i.quantity * i.unit_price_cents) AS revenue_cents
    FROM orders o
    JOIN order_items i ON i.order_id = o.id
    WHERE o.status <> 'cancelled'
    GROUP BY month
)
SELECT month,
       revenue_cents,
       SUM(revenue_cents) OVER (ORDER BY month)                 AS running_total_cents,
       revenue_cents - LAG(revenue_cents) OVER (ORDER BY month) AS change_cents   -- NULL for the first month
FROM monthly
ORDER BY month;
