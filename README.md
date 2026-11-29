# sql-analytics-lab

[![CI](https://github.com/Dhairya233/sql-analytics-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/Dhairya233/sql-analytics-lab/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Dhairya233/sql-analytics-lab/actions/workflows/codeql.yml/badge.svg)](https://github.com/Dhairya233/sql-analytics-lab/actions/workflows/codeql.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![SQLite](https://img.shields.io/badge/SQLite-3.25%2B-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

I wrote seven analytical SQL queries on a generated online-shop database, covering **joins, grouping, window functions, CTEs, recursive queries, anti-joins and indexes**. Every query is **checked against an answer computed separately in plain Python**, on five different generated databases, so a query that is only right for one lucky data set cannot pass. I built it to practise analytical SQL beyond simple `SELECT`s, and to learn how to prove that a query is correct instead of just eyeballing its output.

<p align="center">
  <img src="docs/demo.svg" alt="Terminal recording: listing the queries, the running total, the recursive category tree and the test run" width="880">
</p>

<p align="center"><sub>Recorded from the real commands by <code>python scripts/record_demo.py</code>.</sub></p>

<p align="center">
  <a href="docs/walkthrough.mp4"><img src="docs/video-thumbnail.png" alt="Video walkthrough: click to play" width="640"></a>
  <br><sub>Click to play my one-minute video walkthrough (with music and sound effects).</sub>
</p>


## Contents

- [Quick start](#quick-start)
- [The data](#the-data)
- [The seven queries](#the-seven-queries)
- [Indexes and query plans](#indexes-and-query-plans)
- [How it is tested](#how-it-is-tested)
- [SQL pitfalls, proven by tests](#sql-pitfalls-proven-by-tests)
- [Safety](#safety)
- [Project structure](#project-structure)
- [Limitations](#limitations)

## Quick start

Python 3.10 or newer. It uses only the built-in `sqlite3` module (SQLite 3.25 or newer, for window functions), so nothing needs installing to run it.

```bash
python -m lab.cli                       # list the queries
python -m lab.cli 03                    # run one, for example the running total
python -m lab.cli 03 --sql              # show the SQL instead of running it
python -m lab.cli 04 --format json      # also: csv, table (default)
python -m lab.cli 02 --explain --indexed   # show SQLite's query plan, with the optional indexes

pip install -r requirements.txt         # only for the tests
python -m pytest                        # 71 tests
```

## The data

`lab/db.py` fills the database with deterministic fake data (the same seed always gives the same rows): 40 customers, 36 products, 400 orders with 1 to 4 items each, about 10% of them cancelled. The last four customers never order, so the "customers without orders" query has something to find.

```mermaid
erDiagram
    categories ||--o{ categories : "parent_id (tree)"
    categories ||--o{ products : "category_id"
    customers  ||--o{ orders   : "customer_id"
    orders     ||--|{ order_items : "order_id"
    products   ||--o{ order_items : "product_id"
    categories { int id PK
        text name UK
        int parent_id FK }
    customers { int id PK
        text name
        text city
        text signup_date }
    products { int id PK
        text name
        int category_id FK
        int price_cents "CHECK > 0" }
    orders { int id PK
        int customer_id FK
        text order_date
        text status "paid, shipped or cancelled" }
    order_items { int order_id PK, FK
        int product_id PK, FK
        int quantity "CHECK > 0"
        int unit_price_cents "price at purchase time" }
```

Money is stored as integer cents (never floating point), and `unit_price_cents` records the price **at the time of purchase**, which can differ from today's product price. The constraints (`CHECK`, foreign keys, composite primary key) are enforced and tested.

## The seven queries

Run any of them with `python -m lab.cli <number>`. Outputs below are the first rows of the real results.

| # | Question | Concepts |
| --- | --- | --- |
| [01](sql/queries/01_revenue_by_month.sql) | Revenue and order count per month | `JOIN`, `GROUP BY`, `strftime` |
| [02](sql/queries/02_top_customers.sql) | Top 5 spenders with at least 3 orders | `HAVING`, `ORDER BY` with a tie-break, `LIMIT` |
| [03](sql/queries/03_running_total.sql) | Monthly revenue, running total, change from last month | CTE, `SUM() OVER`, `LAG()` |
| [04](sql/queries/04_best_sellers_per_category.sql) | Two best products in each category (ties share a rank) | `RANK() OVER (PARTITION BY ...)` |
| [05](sql/queries/05_category_paths.sql) | Full path of every category | recursive CTE |
| [06](sql/queries/06_customers_without_orders.sql) | Customers who never bought | `NOT EXISTS` anti-join |
| [07](sql/queries/07_quick_repeat_orders.sql) | Orders within 30 days of the customer's previous order | `LAG() OVER (PARTITION BY ...)`, `julianday` |

**01: revenue by month**
```
month   | orders | revenue_cents
--------+--------+--------------
2025-01 |     40 |       1458199
2025-02 |     32 |       1384333
2025-03 |     32 |       1244133
```

**03: running total and month-over-month change**
```
month   | revenue_cents | running_total_cents | change_cents
--------+---------------+---------------------+-------------
2025-01 |       1458199 |             1458199 |
2025-02 |       1384333 |             2842532 |       -73866
2025-03 |       1244133 |             4086665 |      -140200
```

**04: two best sellers per category** (ties share a rank, so a category can show more than two rows)
```
category       | product_id | product    | units | rnk
---------------+------------+------------+-------+----
Fiction        |          5 | Product 5  |    95 |   1
Fiction        |         34 | Product 34 |    91 |   2
Gaming laptops |         26 | Product 26 |    90 |   1
```

**05: category paths from a self-referencing table**: `Electronics > Laptops > Gaming laptops` at depth 2.

## Indexes and query plans

The schema has only primary keys, so a lookup by a foreign key scans the whole table. `sql/indexes.sql` adds four indexes; `python -m lab.cli <n> --explain --indexed` shows the difference, and the tests prove the indexes **never change any query result**.

| Query | Without indexes | With `sql/indexes.sql` |
| --- | --- | --- |
| `SELECT * FROM orders WHERE customer_id = 5` | `SCAN orders` | `SEARCH orders USING INDEX idx_orders_customer (customer_id=?)` |
| `SELECT * FROM order_items WHERE product_id = 3` | `SCAN order_items` | `SEARCH order_items USING INDEX idx_items_product (product_id=?)` |

An index is not free (it uses space and slows writes), and it does not help every query: the plan for query 02 still scans `order_items` because it has to read every line item anyway. Reading the plan, not guessing, is the skill.

## How it is tested

In [`tests/test_queries.py`](tests/test_queries.py) I recompute each expected result with plain Python loops over the raw rows and compares it with the SQL output. This matters because a test that merely runs a query and checks that it "returns something" would pass even when the SQL is wrong.

- **Five datasets:** the default one, another seed, a small one, a large one (2,000 orders, many ties) and one with **no orders at all**, where every query must return an empty result, not an error.
- **The data is valid:** `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, every order has 1 to 4 items, the seed is deterministic and refuses impossible sizes.
- **Constraints work:** bad status, missing foreign key, zero quantity, negative price, duplicate category name, duplicate order line, deleting a customer who has orders.
- **Every query is read-only:** row counts are unchanged after running them, and none of the files contains `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER` or `CREATE`.
- **Indexes** change plans from `SCAN` to `SEARCH` without changing any answer.

## SQL pitfalls, proven by tests

| Pitfall | The test shows |
| --- | --- |
| `NOT IN` with a `NULL` in the list | `x NOT IN (1, NULL)` is never true, so it silently returns nothing. `NOT EXISTS` gives the right answer (which is why query 06 uses it) |
| `WHERE` versus `HAVING` | `WHERE` filters rows before grouping, `HAVING` filters groups after; an aggregate in `WHERE` is an error |
| `RANK` versus `DENSE_RANK` versus `ROW_NUMBER` | on a tie `RANK` leaves a gap (1, 1, 3), `DENSE_RANK` does not (1, 1, 2), `ROW_NUMBER` never repeats |
| Filtering on a window function | `WHERE r <= 2` on a window result fails; it needs a subquery or CTE (queries 03, 04 and 07 do this) |

## Safety

The queries contain no user input (they are static files), and the command line never uses the name you type as a file path. A name must match `[0-9A-Za-z_]+` and then match exactly one file in `sql/queries/`, so `../../etc/passwd`, `01.sql` or `%` are refused with a clear message (tested). The `bandit` security linter, `pip-audit` and CodeQL run in CI. See [`SECURITY.md`](SECURITY.md).

## Project structure

```
sql/
  schema.sql             tables, keys and CHECK constraints
  indexes.sql            optional indexes
  queries/01..07_*.sql   the seven queries, each with a comment explaining the concepts
lab/
  db.py                  connect, seed (fake data), safe query lookup
  cli.py                 run, format, show SQL, explain
tests/test_queries.py    71 tests
scripts/record_demo.py   regenerates docs/demo.svg
```

## Limitations

- The data is fake and small, so timings would not be meaningful; the point is correctness and reading query plans.
- SQLite dialect. Date functions (`strftime`, `julianday`) differ in PostgreSQL and MySQL; the rest is standard SQL, and `GROUP BY` lists are written so strict databases accept them too.
- I provide four indexes; a real workload would need measurement before adding more.

## Development timeline

| Date | Milestone |
| --- | --- |
| 28 Nov 2026 | Schema, data generator and the seven queries |
| 29 Nov 2026 | Command line, tests, documentation and CI |

## License

[MIT](LICENSE)
