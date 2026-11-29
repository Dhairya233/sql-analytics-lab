"""Each SQL query is checked against the same answer computed independently in plain Python.

Every correctness test runs on several generated databases (different seeds and sizes, including one with no
orders at all), so a query that is only right for one lucky data set is caught.
"""

import sqlite3
from collections import defaultdict
from datetime import date

import pytest

from lab import cli
from lab.db import connect, query_names, resolve_query, run_query, seed

DATASETS = {
    "default": dict(rng_seed=7, customers=40, products=36, orders=400),
    "other-seed": dict(rng_seed=1, customers=40, products=36, orders=400),
    "small": dict(rng_seed=3, customers=12, products=10, orders=60),
    "large-with-ties": dict(rng_seed=5, customers=200, products=36, orders=2000),
    "no-orders": dict(rng_seed=9, customers=5, products=4, orders=0),
}


@pytest.fixture(scope="module", params=list(DATASETS))
def con(request):
    c = connect()
    seed(c, **DATASETS[request.param])
    return c


@pytest.fixture(scope="module")
def default_con():
    c = connect()
    seed(c)
    return c


def rows(con, sql, *args):
    return [tuple(r) for r in con.execute(sql, args).fetchall()]


def live_items(con):
    """(order_id, customer_id, date, product_id, quantity, price) for non-cancelled orders."""
    return rows(
        con,
        """SELECT o.id, o.customer_id, o.order_date, i.product_id, i.quantity, i.unit_price_cents
           FROM orders o JOIN order_items i ON i.order_id = o.id WHERE o.status <> 'cancelled'""",
    )


# ---------------------------------------------------------------------------------------------
# The data itself
# ---------------------------------------------------------------------------------------------
def test_seed_is_deterministic_and_has_the_expected_shape(default_con):
    other = connect()
    seed(other)
    for table in ("customers", "products", "orders", "order_items"):
        assert rows(default_con, f"SELECT * FROM {table} ORDER BY 1,2") == rows(other, f"SELECT * FROM {table} ORDER BY 1,2")
    assert default_con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 400
    assert default_con.execute("SELECT COUNT(*) FROM orders WHERE status = 'cancelled'").fetchone()[0] > 0
    different = connect()
    seed(different, rng_seed=8)
    assert rows(different, "SELECT * FROM orders ORDER BY 1") != rows(default_con, "SELECT * FROM orders ORDER BY 1")


def test_the_generated_data_is_internally_consistent(con):
    assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    assert (
        con.execute(
            "SELECT COUNT(*) FROM orders o WHERE NOT EXISTS (SELECT 1 FROM order_items i WHERE i.order_id = o.id)"
        ).fetchone()[0]
        == 0
    )
    assert all(1 <= n <= 4 for (n,) in con.execute("SELECT COUNT(*) FROM order_items GROUP BY order_id"))


def test_seed_refuses_sizes_that_would_break_it():
    for bad in (dict(customers=4), dict(customers=0), dict(products=3), dict(orders=-1)):
        with pytest.raises(ValueError):
            seed(connect(), **bad)


def test_constraints_reject_bad_data():
    c = connect()
    seed(c)
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO orders VALUES (9999, 1, '2025-01-01', 'lost')")  # CHECK on status
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO orders VALUES (9998, 12345, '2025-01-01', 'paid')")  # foreign key
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO order_items VALUES (1, 1, 0, 100)")  # quantity must be > 0
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO order_items VALUES (1, 1, 1, -5)")  # price must be > 0
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO products VALUES (999, 'Free', 2, 0)")  # price must be > 0
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO categories VALUES (50, 'Books', NULL)")  # names are unique
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO order_items SELECT * FROM order_items LIMIT 1")  # the (order, product) pair is the key
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("DELETE FROM customers WHERE id = 1")  # cannot delete a customer who has orders


# ---------------------------------------------------------------------------------------------
# The seven queries
# ---------------------------------------------------------------------------------------------
def test_revenue_by_month(con):
    expected = defaultdict(lambda: [set(), 0])
    for oid, _, d, _, q, price in live_items(con):
        expected[d[:7]][0].add(oid)
        expected[d[:7]][1] += q * price
    want = [(m, len(v[0]), v[1]) for m, v in sorted(expected.items())]
    assert [tuple(r) for r in run_query(con, "01")] == want


def test_top_customers(con):
    spent, orders = defaultdict(int), defaultdict(set)
    for oid, cid, _, _, q, price in live_items(con):
        spent[cid] += q * price
        orders[cid].add(oid)
    names = dict(rows(con, "SELECT id, name FROM customers"))
    qualified = [(cid, names[cid], len(orders[cid]), spent[cid]) for cid in spent if len(orders[cid]) >= 3]
    want = sorted(qualified, key=lambda r: (-r[3], r[0]))[:5]
    assert [tuple(r) for r in run_query(con, "02")] == want


def test_top_customers_on_the_default_data_has_five_rows(default_con):
    assert len(run_query(default_con, "02")) == 5


def test_running_total_and_month_over_month_change(con):
    monthly = [tuple(r) for r in run_query(con, "01")]
    result = [tuple(r) for r in run_query(con, "03")]
    assert len(result) == len(monthly)
    running = 0
    for i, (month, _, revenue) in enumerate(monthly):
        running += revenue
        change = None if i == 0 else revenue - monthly[i - 1][2]
        assert result[i] == (month, revenue, running, change)


def test_best_sellers_per_category_handles_ties(con):
    units = defaultdict(int)
    for _, _, _, pid, q, _ in live_items(con):
        units[pid] += q
    cat = dict(rows(con, "SELECT id, category_id FROM products"))
    cat_name = dict(rows(con, "SELECT id, name FROM categories"))
    by_cat = defaultdict(list)
    for pid, u in units.items():
        by_cat[cat[pid]].append((pid, u))
    want = []
    for c, items in by_cat.items():
        for pid, u in items:
            rank = 1 + sum(1 for _, other in items if other > u)  # RANK(): ties share a rank, then a gap
            if rank <= 2:
                want.append((cat_name[c], pid, f"Product {pid}", u, rank))
    assert [tuple(r) for r in run_query(con, "04")] == sorted(want, key=lambda r: (r[0], r[4], r[1]))


def test_category_paths_from_recursive_query(con):
    got = {r["id"]: (r["path"], r["depth"]) for r in run_query(con, "05")}
    assert got[1] == ("Electronics", 0)
    assert got[4] == ("Electronics > Laptops > Gaming laptops", 2)
    assert got[7] == ("Books > Science", 1)
    assert len(got) == 9


def test_customers_without_orders(con):
    buyers = {cid for _, cid, *_ in live_items(con)}
    want = [(cid, n, city) for cid, n, city in rows(con, "SELECT id, name, city FROM customers ORDER BY id") if cid not in buyers]
    assert [tuple(r) for r in run_query(con, "06")] == want
    assert len(want) >= 4  # the seed deliberately leaves some customers out


def test_quick_repeat_orders(con):
    by_customer = defaultdict(list)
    for oid, cid, d in {(o, c, dt) for o, c, dt, *_ in live_items(con)}:  # one entry per order, not per item
        by_customer[cid].append((d, oid))
    want = []
    for cid, items in by_customer.items():
        items.sort()
        for (d0, _), (d1, oid1) in zip(items, items[1:], strict=False):
            gap = (date.fromisoformat(d1) - date.fromisoformat(d0)).days
            if gap <= 30:
                want.append((cid, oid1, gap))
    assert [tuple(r) for r in run_query(con, "07")] == sorted(want)


def test_queries_with_no_orders_return_empty_results_not_errors():
    c = connect()
    seed(c, customers=5, products=4, orders=0)
    for name in ("01", "02", "03", "04", "07"):
        assert run_query(c, name) == []
    assert len(run_query(c, "06")) == 5 and len(run_query(c, "05")) == 9


def test_every_query_is_read_only(default_con):
    before = [
        rows(default_con, f"SELECT COUNT(*) FROM {t}") for t in ("customers", "products", "orders", "order_items", "categories")
    ]
    for name in query_names():
        run_query(default_con, name)
    assert before == [
        rows(default_con, f"SELECT COUNT(*) FROM {t}") for t in ("customers", "products", "orders", "order_items", "categories")
    ]
    for name in query_names():
        text = resolve_query(name).read_text(encoding="utf-8").upper()
        assert not any(word in text for word in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ", "CREATE "))


# ---------------------------------------------------------------------------------------------
# Indexes
# ---------------------------------------------------------------------------------------------
def test_index_changes_the_query_plan():
    c = connect()
    seed(c)
    q = "EXPLAIN QUERY PLAN SELECT * FROM orders WHERE customer_id = 5"
    before = " ".join(r[3] for r in c.execute(q))
    c.execute("CREATE INDEX idx_orders_customer ON orders(customer_id)")
    after = " ".join(r[3] for r in c.execute(q))
    assert "SCAN" in before and "idx_orders_customer" not in before
    assert "SEARCH" in after and "idx_orders_customer" in after


def test_the_optional_index_script_speeds_up_lookups_but_never_changes_answers():
    plain, indexed = connect(), connect(indexes=True)
    for c in (plain, indexed):
        seed(c)
    for name in query_names():
        assert [tuple(r) for r in run_query(plain, name)] == [tuple(r) for r in run_query(indexed, name)], name
    plan = " ".join(r[3] for r in indexed.execute("EXPLAIN QUERY PLAN SELECT * FROM order_items WHERE product_id = 3"))
    assert "idx_items_product" in plan
    names = {r[0] for r in indexed.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND name LIKE 'idx_%'")}
    assert names == {"idx_orders_customer", "idx_orders_date_status", "idx_items_product", "idx_products_category"}


# ---------------------------------------------------------------------------------------------
# SQL pitfalls explained in the README, proven
# ---------------------------------------------------------------------------------------------
def test_not_in_is_a_trap_when_the_list_contains_null_but_not_exists_is_not():
    c = sqlite3.connect(":memory:")
    c.executescript("CREATE TABLE a(x); CREATE TABLE b(y); INSERT INTO a VALUES (1),(2),(3); INSERT INTO b VALUES (1),(NULL);")
    not_in = c.execute("SELECT x FROM a WHERE x NOT IN (SELECT y FROM b)").fetchall()
    not_exists = c.execute("SELECT x FROM a WHERE NOT EXISTS (SELECT 1 FROM b WHERE b.y = a.x)").fetchall()
    assert not_in == []  # "2 NOT IN (1, NULL)" is unknown, so nothing matches: a silent wrong answer
    assert sorted(not_exists) == [(2,), (3,)]  # the correct answer


def test_rank_dense_rank_and_row_number_differ_only_on_ties():
    c = sqlite3.connect(":memory:")
    c.executescript("CREATE TABLE s(name, score); INSERT INTO s VALUES ('a',90),('b',90),('c',80),('d',70);")
    got = c.execute(
        "SELECT name, RANK() OVER w, DENSE_RANK() OVER w, ROW_NUMBER() OVER w FROM s WINDOW w AS (ORDER BY score DESC, name) ORDER BY name"
    ).fetchall()
    assert got == [("a", 1, 1, 1), ("b", 2, 2, 2), ("c", 3, 3, 3), ("d", 4, 4, 4)]  # no real ties: all three agree
    got = c.execute(
        "SELECT name, RANK() OVER w, DENSE_RANK() OVER w, ROW_NUMBER() OVER w FROM s WINDOW w AS (ORDER BY score DESC) ORDER BY name"
    ).fetchall()
    ranks = {name: (rank, dense) for name, rank, dense, _ in got}
    assert ranks == {"a": (1, 1), "b": (1, 1), "c": (3, 2), "d": (4, 3)}  # RANK leaves a gap after a tie, DENSE_RANK does not
    assert sorted(n for *_, n in got) == [1, 2, 3, 4]  # ROW_NUMBER never repeats


def test_where_filters_rows_and_having_filters_groups(default_con):
    where = default_con.execute(
        "SELECT COUNT(*) FROM (SELECT customer_id FROM orders WHERE status = 'paid' GROUP BY customer_id)"
    ).fetchone()[0]
    having = default_con.execute(
        "SELECT COUNT(*) FROM (SELECT customer_id FROM orders GROUP BY customer_id HAVING SUM(status = 'paid') >= 1)"
    ).fetchone()[0]
    assert where == having  # the same customers, reached by filtering rows before grouping or groups after it
    with pytest.raises(sqlite3.OperationalError):
        default_con.execute(
            "SELECT customer_id FROM orders WHERE COUNT(*) > 3 GROUP BY customer_id"
        )  # aggregates are not allowed in WHERE


def test_filtering_on_a_window_result_needs_a_subquery(default_con):
    with pytest.raises(sqlite3.OperationalError):
        default_con.execute("SELECT id, RANK() OVER (ORDER BY id) AS r FROM customers WHERE r <= 2")
    assert (
        len(
            default_con.execute(
                "SELECT * FROM (SELECT id, RANK() OVER (ORDER BY id) AS r FROM customers) WHERE r <= 2"
            ).fetchall()
        )
        == 2
    )


# ---------------------------------------------------------------------------------------------
# Safety of running queries by name, and the command line
# ---------------------------------------------------------------------------------------------
def test_query_names_resolve_by_number_prefix_or_full_name():
    assert resolve_query("03").name == "03_running_total.sql"
    assert resolve_query("03_running").name == "03_running_total.sql"
    assert resolve_query("03_running_total").name == "03_running_total.sql"
    assert len(query_names()) == 7


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "0",
        "99",
        "nope",
        "../schema",
        "..\\schema",
        "../../etc/passwd",
        "sql/queries/01",
        "01.sql",
        "01*",
        "01 ",
        "01\x00",
        "%",
        None,
        3,
    ],
)
def test_bad_or_hostile_query_names_are_refused(bad):
    with pytest.raises(ValueError):
        resolve_query(bad)


def test_cli_lists_runs_and_formats(capsys):
    assert cli.main([]) == 0
    assert "03_running_total" in capsys.readouterr().out
    assert cli.main(["06"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("id") and out.rstrip().endswith("rows")
    assert cli.main(["01", "--format", "csv"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "month,orders,revenue_cents"
    assert cli.main(["05", "--format", "json"]) == 0
    import json

    data = json.loads(capsys.readouterr().out)
    assert data[0].keys() == {"id", "path", "depth"} and len(data) == 9


def test_cli_sql_and_explain_and_errors(capsys):
    assert cli.main(["03", "--sql"]) == 0
    assert "WITH monthly AS" in capsys.readouterr().out
    assert cli.main(["02", "--explain"]) == 0
    assert "Query plan (no indexes):" in capsys.readouterr().out
    assert cli.main(["02", "--explain", "--indexed"]) == 0
    assert "(with indexes)" in capsys.readouterr().out
    assert cli.main(["../../etc/passwd"]) == 2
    assert "not a valid query name" in capsys.readouterr().err
    assert cli.main(["0"]) == 2
    assert "ambiguous" in capsys.readouterr().err
    assert cli.main(["nope"]) == 2
    assert "unknown query" in capsys.readouterr().err


def test_the_table_renderer_aligns_numbers_right_and_text_left():
    text = cli.render_table(["name", "n"], [("ab", 5), ("c", 100), (None, None)])
    lines = text.splitlines()
    assert lines[0] == "name |   n" and lines[2] == "ab   |   5" and lines[3] == "c    | 100"
