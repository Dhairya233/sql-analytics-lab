-- Every category with its full path and depth, from a self-referencing table.
-- Concepts: recursive CTE (anchor member + recursive member).
WITH RECURSIVE tree(id, path, depth) AS (
    SELECT id, name, 0 FROM categories WHERE parent_id IS NULL
    UNION ALL
    SELECT c.id, tree.path || ' > ' || c.name, tree.depth + 1
    FROM categories c
    JOIN tree ON c.parent_id = tree.id
)
SELECT id, path, depth FROM tree ORDER BY path;
