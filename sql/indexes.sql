-- Optional indexes. The schema alone has only primary keys, so lookups by foreign key scan whole tables.
-- Apply with connect(indexes=True) or `python -m lab.cli 02 --indexed --explain` to compare query plans.
-- None of them changes any query result (a test checks that); they only change how the answer is found.
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_date_status ON orders(order_date, status);
CREATE INDEX idx_items_product ON order_items(product_id);
CREATE INDEX idx_products_category ON products(category_id);
