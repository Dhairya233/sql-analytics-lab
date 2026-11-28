-- Orders placed within 30 days of the same customer's previous order, and the gap in days.
-- Concepts: LAG() OVER (PARTITION BY ... ORDER BY ...), date arithmetic with julianday.
WITH ordered AS (
    SELECT o.id AS order_id, o.customer_id, o.order_date,
           LAG(o.order_date) OVER (PARTITION BY o.customer_id ORDER BY o.order_date, o.id) AS prev_date
    FROM orders o
    WHERE o.status <> 'cancelled'
)
SELECT customer_id, order_id, CAST(julianday(order_date) - julianday(prev_date) AS INTEGER) AS days_since_previous
FROM ordered
WHERE prev_date IS NOT NULL AND julianday(order_date) - julianday(prev_date) <= 30
ORDER BY customer_id, order_id;
