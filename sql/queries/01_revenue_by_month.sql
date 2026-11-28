-- Revenue per month, ignoring cancelled orders.
-- Concepts: JOIN, WHERE, GROUP BY, aggregate over a computed expression, strftime.
SELECT strftime('%Y-%m', o.order_date)        AS month,
       COUNT(DISTINCT o.id)                   AS orders,
       SUM(i.quantity * i.unit_price_cents)   AS revenue_cents
FROM orders o
JOIN order_items i ON i.order_id = o.id
WHERE o.status <> 'cancelled'
GROUP BY month
ORDER BY month;
