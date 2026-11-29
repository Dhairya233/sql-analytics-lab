"""Run the example queries:  python -m lab.cli [query] [--format table|csv|json] [--sql] [--explain] [--indexed]"""

import argparse
import csv
import json
import os
import sys

from .db import connect, query_names, query_text, run_query, seed


def render_table(columns, rows) -> str:
    cells = [[("" if v is None else str(v)) for v in row] for row in rows]
    widths = [max([len(c)] + [len(r[i]) for r in cells]) for i, c in enumerate(columns)]
    numeric = [all(r[i].lstrip("-").isdigit() or r[i] == "" for r in cells) for i in range(len(columns))]

    def line(values):
        return " | ".join(v.rjust(w) if num else v.ljust(w) for v, w, num in zip(values, widths, numeric, strict=True))

    return "\n".join([line(columns), "-+-".join("-" * w for w in widths), *(line(r) for r in cells)]).rstrip()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m lab.cli", description="Run an example query on generated shop data.")
    p.add_argument("query", nargs="?", help="query number or name prefix, for example 03")
    p.add_argument("--format", choices=["table", "csv", "json"], default="table")
    p.add_argument("--sql", action="store_true", help="print the query text instead of running it")
    p.add_argument("--explain", action="store_true", help="also print SQLite's query plan")
    p.add_argument("--indexed", action="store_true", help="create the optional indexes first (see sql/indexes.sql)")
    args = p.parse_args(argv)

    if not args.query:
        print("Available queries:\n  " + "\n  ".join(query_names()))
        return 0
    try:
        text = query_text(args.query)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.sql:
        print(text.rstrip())
        return 0

    con = connect(indexes=args.indexed)
    seed(con)
    if args.explain:
        print("Query plan" + (" (with indexes):" if args.indexed else " (no indexes):"))
        for row in con.execute("EXPLAIN QUERY PLAN " + text):
            print("  " + row[3])
        print()
    rows = run_query(con, args.query)
    columns = list(rows[0].keys()) if rows else [d[0] for d in con.execute(text).description]
    data = [tuple(r) for r in rows]
    if args.format == "json":
        print(json.dumps([dict(zip(columns, r, strict=True)) for r in data], indent=2))
    elif args.format == "csv":
        csv.writer(sys.stdout, lineterminator="\n").writerows([columns, *data])
    else:
        print(render_table(columns, data))
        print(f"\n{len(rows)} rows")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BrokenPipeError:  # for example `... | head`: the reader stopped early, which is not an error
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        raise SystemExit(0) from None
