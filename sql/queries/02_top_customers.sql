-- The five customers who spent the most, with at least three real orders.
-- Concepts: multi-table JOIN, GROUP BY, HAVING (filters groups, unlike WHERE), ORDER BY with a tie-breaker, LIMIT.
SELECT c.id,
       c.name,
       COUNT(DISTINCT o.id)                 AS orders,
       SUM(i.quantity * i.unit_price_cents) AS spent_cents
FROM customers c
JOIN orders o      ON o.customer_id = c.id AND o.status <> 'cancelled'
JOIN order_items i ON i.order_id = o.id
GROUP BY c.id, c.name
HAVING COUNT(DISTINCT o.id) >= 3
ORDER BY spent_cents DESC, c.id
LIMIT 5;
