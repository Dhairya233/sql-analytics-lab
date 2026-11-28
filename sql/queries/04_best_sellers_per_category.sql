-- The two best-selling products (by units) inside each category. Ties share a rank, so more than two rows can appear.
-- Concepts: RANK() OVER (PARTITION BY ...), filtering on a window result requires a subquery or CTE.
WITH units AS (
    SELECT p.category_id, p.id AS product_id, p.name, SUM(i.quantity) AS units
    FROM products p
    JOIN order_items i ON i.product_id = p.id
    JOIN orders o      ON o.id = i.order_id AND o.status <> 'cancelled'
    GROUP BY p.id, p.category_id, p.name
),
ranked AS (
    SELECT u.*, RANK() OVER (PARTITION BY category_id ORDER BY units DESC) AS rnk
    FROM units u
)
SELECT c.name AS category, r.product_id, r.name AS product, r.units, r.rnk
FROM ranked r
JOIN categories c ON c.id = r.category_id
WHERE r.rnk <= 2
ORDER BY c.name, r.rnk, r.product_id;
