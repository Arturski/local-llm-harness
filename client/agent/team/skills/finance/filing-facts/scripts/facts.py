#!/usr/bin/env python3
"""facts - a small table of figures taken from filings, each with where it came from. Kept in facts.jsonl here.

  facts.py add --company C --period P --item I --value V --unit U --source S     (all required)
  facts.py list [--company C]
"""
import argparse, json, sys

FILE = "facts.jsonl"


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    for f in ("company", "period", "item", "value", "unit", "source"): a.add_argument("--" + f, required=True)
    l = sub.add_parser("list"); l.add_argument("--company")
    args = ap.parse_args()
    try: rows = [json.loads(x) for x in open(FILE) if x.strip()]
    except OSError: rows = []
    if args.cmd == "add":
        try: value = float(str(args.value).replace(",", "").replace("(", "-").replace(")", ""))
        except ValueError: sys.exit("value must be a number as printed in the filing (got %r)" % args.value)
        if not any(c.isdigit() for c in args.period): sys.exit("period must name a year or date, for example FY2025 or 2025-06-30")
        if ":" not in args.source and "," not in args.source: sys.exit("source must say file and place, for example 'acme-2025.md: balance sheet, line 88'")
        row = {"id": "N%d" % (len(rows) + 1), "company": args.company, "period": args.period, "item": args.item, "value": value, "unit": args.unit, "source": args.source}
        for r in rows:
            if (r["company"], r["period"], r["item"].lower()) == (row["company"], row["period"], row["item"].lower()) and r["value"] != value:
                print("note: %s already has %s %s = %g (%s); check which one is right (restated? segment? other unit?)" % (r["id"], r["period"], r["item"], r["value"], r["source"]))
        with open(FILE, "a") as f: f.write(json.dumps(row) + "\n")
        print("%s  %s %s %s = %g %s  [%s]" % (row["id"], row["company"], row["period"], row["item"], value, row["unit"], row["source"]))
    else:
        for r in rows:
            if not args.company or args.company.lower() in r["company"].lower():
                print("%-4s %-18s %-8s %-28s %14g %-16s %s" % (r["id"], r["company"][:18], r["period"], r["item"][:28], r["value"], r["unit"], r["source"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
