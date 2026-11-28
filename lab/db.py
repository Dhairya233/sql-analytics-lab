import random
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUERY_DIR = ROOT / "sql" / "queries"
SCHEMA = ROOT / "sql" / "schema.sql"
INDEXES = ROOT / "sql" / "indexes.sql"
NAME_PATTERN = re.compile(r"[0-9A-Za-z_]+")


def connect(path: str = ":memory:", *, indexes: bool = False) -> sqlite3.Connection:
    """Open a database with the schema created. `indexes=True` also applies sql/indexes.sql."""
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    if indexes:
        con.executescript(INDEXES.read_text(encoding="utf-8"))
    return con


CATEGORY_TREE = [  # (id, name, parent_id)
    (1, "Electronics", None),
    (2, "Phones", 1),
    (3, "Laptops", 1),
    (4, "Gaming laptops", 3),
    (5, "Books", None),
    (6, "Fiction", 5),
    (7, "Science", 5),
    (8, "Home", None),
    (9, "Kitchen", 8),
]
LEAF_IDS = [2, 4, 6, 7, 9, 3]
CITIES = ["Ahmedabad", "Surat", "Pune", "Mumbai", "Delhi", "Chennai"]
NEVER_BUYING = 4  # the last customers never order, so the "customers without orders" query has something to find


def seed(con: sqlite3.Connection, rng_seed: int = 7, customers: int = 40, products: int = 36, orders: int = 400) -> None:
    """Deterministic fake shop data. The same arguments always produce the same rows."""
    if customers <= NEVER_BUYING:
        raise ValueError(f"customers must be more than {NEVER_BUYING} (the last {NEVER_BUYING} never order)")
    if products < 4:
        raise ValueError("products must be at least 4 (an order holds up to 4 different products)")
    if orders < 0:
        raise ValueError("orders cannot be negative")
    rng = random.Random(rng_seed)  # nosec B311 - reproducible fake data, not security
    con.executemany("INSERT INTO categories VALUES (?,?,?)", CATEGORY_TREE)
    for cid in range(1, customers + 1):
        signup = date(2024, 1, 1) + timedelta(days=rng.randrange(0, 365))
        city = rng.choice(CITIES)
        con.execute("INSERT INTO customers VALUES (?,?,?,?)", (cid, f"Customer {cid}", city, signup.isoformat()))
    for pid in range(1, products + 1):
        price = rng.randrange(199, 9999)
        con.execute("INSERT INTO products VALUES (?,?,?,?)", (pid, f"Product {pid}", rng.choice(LEAF_IDS), price))
    prices = dict(con.execute("SELECT id, price_cents FROM products").fetchall())
    buyers = list(range(1, customers - NEVER_BUYING + 1))
    for oid in range(1, orders + 1):
        day = date(2025, 1, 1) + timedelta(days=rng.randrange(0, 330))
        status = rng.choices(["paid", "shipped", "cancelled"], weights=[5, 4, 1])[0]
        con.execute("INSERT INTO orders VALUES (?,?,?,?)", (oid, rng.choice(buyers), day.isoformat(), status))
        for pid in rng.sample(range(1, products + 1), rng.randint(1, 4)):
            price = max(100, prices[pid] + rng.choice([-100, 0, 0, 150]))  # the price then can differ from today's
            con.execute("INSERT INTO order_items VALUES (?,?,?,?)", (oid, pid, rng.randint(1, 5), price))
    con.commit()


def query_names() -> list[str]:
    return sorted(f.stem for f in QUERY_DIR.glob("*.sql"))


def resolve_query(name: str) -> Path:
    """Map "03", "03_running" or the full name to exactly one file in sql/queries.

    Only names from that folder are ever accepted. The name is never used as a path, so input such as
    "../../secrets" cannot reach any other file. Raises ValueError for unknown or ambiguous names.
    """
    if not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
        raise ValueError(f"not a valid query name: {name!r}")
    names = query_names()
    matches = [n for n in names if n == name] or [n for n in names if n.startswith(name)]
    if len(matches) != 1:
        problem = "ambiguous" if matches else "unknown"
        raise ValueError(f"{problem} query {name!r}; choose one of: {', '.join(names)}")
    return QUERY_DIR / f"{matches[0]}.sql"


def query_text(name: str) -> str:
    return resolve_query(name).read_text(encoding="utf-8")


def run_query(con: sqlite3.Connection, name: str) -> list[sqlite3.Row]:
    return con.execute(query_text(name)).fetchall()
