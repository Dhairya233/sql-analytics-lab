-- Customers who have never placed a non-cancelled order.
-- Concepts: anti-join with NOT EXISTS (safer than NOT IN, which misbehaves when the subquery returns NULLs).
SELECT c.id, c.name, c.city
FROM customers c
WHERE NOT EXISTS (
    SELECT 1 FROM orders o WHERE o.customer_id = c.id AND o.status <> 'cancelled'
)
ORDER BY c.id;
