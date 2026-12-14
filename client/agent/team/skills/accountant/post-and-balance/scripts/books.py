#!/usr/bin/env python3
"""books - a small double-entry ledger kept in a CSV journal. Standard library only; money is decimal.Decimal.

  books.py post --date 2026-03-14 --ref INV-17 --memo "sale" Dr:receivables:1190.00 Cr:sales:1000.00 Cr:tax-payable:190.00
  books.py check [--from D] [--to D]       entries whose debits and credits differ, unknown accounts, entries outside the period
  books.py tb [--as-of D]                  trial balance with the zero check
  books.py ledger ACCOUNT [--as-of D]      the lines of one account in date order with a running balance
  books.py statements --from D --to D      income statement, balance sheet and the accounting-equation check

The journal (--journal, default journal.csv) has one row per line of an entry, with the columns date, ref, account,
debit, credit and optionally memo, in any order; rows with the same ref are one entry. The chart of accounts
(--accounts, default accounts.csv, optional) has the columns account, type; type is asset, liability, equity, income
or expense. Dates are YYYY-MM-DD. A balance is debits minus credits and is printed with its side, Dr or Cr.
Exit status 1 when an entry is refused or a check fails.
"""
import argparse, csv, os, sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

TYPES = ("asset", "liability", "equity", "income", "expense")
NORMAL = {"asset": "Dr", "expense": "Dr", "liability": "Cr", "equity": "Cr", "income": "Cr"}
ZERO = Decimal(0)


def money(text):
    t = (text or "").strip().replace(",", "")
    return Decimal(t) if t else ZERO


def fmt(x):
    return format(Decimal(x).quantize(Decimal("0.01"), ROUND_HALF_UP), ",.2f")


def side(x):
    return "%s %s" % (fmt(abs(x)), "Dr" if x >= 0 else "Cr")


def clean(row):
    return {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}


def load(path):
    """The journal as a list of lines, in file order."""
    rows = []
    if not os.path.exists(path): return rows
    with open(path, newline="") as f:
        for n, r in enumerate(csv.DictReader(f), 2):
            r = clean(r)
            try:
                rows.append({"line": n, "date": date.fromisoformat(r["date"]), "ref": r.get("ref", ""), "account": r["account"],
                             "debit": money(r.get("debit")), "credit": money(r.get("credit")), "memo": r.get("memo", "")})
            except (KeyError, ValueError, InvalidOperation) as e:
                sys.exit("books: %s line %d cannot be read (%s: %s); columns needed: date, ref, account, debit, credit" % (path, n, type(e).__name__, e))
    return rows


def chart(path):
    """{account: type}, or None when there is no chart of accounts."""
    if not os.path.exists(path): return None
    out = {}
    with open(path, newline="") as f:
        for n, r in enumerate(csv.DictReader(f), 2):
            r = clean(r)
            if r.get("type", "").lower() not in TYPES: sys.exit("books: %s line %d: type must be one of %s" % (path, n, ", ".join(TYPES)))
            out[r["account"]] = r["type"].lower()
    return out


def entries(rows):
    out = {}
    for r in rows: out.setdefault(r["ref"] or "(no ref, %s)" % r["date"], []).append(r)
    return out


def problems(rows, accounts, start=None, end=None):
    """What is wrong with the journal, one line each."""
    bad = []
    for ref, lines in entries(rows).items():
        dr, cr = sum(l["debit"] for l in lines), sum(l["credit"] for l in lines)
        days = sorted({l["date"] for l in lines})
        if dr != cr:
            diff = abs(dr - cr); hint = ""
            if (diff * 100) % 9 == 0: hint = "; the difference divides by 9: look for two swapped digits or a shifted decimal point"
            elif any(diff / 2 in (l["debit"], l["credit"]) for l in lines): hint = "; a line of %s may be on the wrong side" % fmt(diff / 2)
            bad.append("UNBALANCED %s (%s): debits %s, credits %s, difference %s%s" % (ref, days[0], fmt(dr), fmt(cr), fmt(diff), hint))
        if len(days) > 1: bad.append("TWO DATES %s: %s" % (ref, ", ".join(map(str, days))))
        if (start and days[0] < start) or (end and days[-1] > end): bad.append("OUTSIDE THE PERIOD %s: dated %s" % (ref, days[0] if start and days[0] < start else days[-1]))
        for l in lines:
            if l["debit"] < 0 or l["credit"] < 0 or (l["debit"] and l["credit"]) or not (l["debit"] or l["credit"]):
                bad.append("BAD LINE %d (%s): one positive amount, in debit or in credit" % (l["line"], ref))
            if accounts is not None and l["account"] not in accounts: bad.append("UNKNOWN ACCOUNT %r in line %d (%s)" % (l["account"], l["line"], ref))
    return bad


def balances(rows, start=None, end=None):
    out = {}
    for r in rows:
        if (start and r["date"] < start) or (end and r["date"] > end): continue
        out[r["account"]] = out.get(r["account"], ZERO) + r["debit"] - r["credit"]
    return out


def cmd_post(a, rows, accounts):
    lines, why = [], []
    for item in a.lines:
        try:
            which, rest = item.split(":", 1); account, amount = rest.rsplit(":", 1); amount = money(amount)
            assert which.lower() in ("dr", "cr") and account
        except (ValueError, AssertionError, InvalidOperation):
            sys.exit("books: cannot read %r; write Dr:account:amount or Cr:account:amount" % item)
        if amount <= 0 or amount != amount.quantize(Decimal("0.01")): why.append("%s: the amount must be positive, in whole cents" % item)
        if accounts is not None and account not in accounts: why.append("unknown account %r (accounts: %s)" % (account, ", ".join(sorted(accounts))))
        lines.append((which.lower(), account, amount))
    dr, cr = sum(x for w, _, x in lines if w == "dr"), sum(x for w, _, x in lines if w == "cr")
    if dr != cr: why.append("debits %s, credits %s, difference %s" % (fmt(dr), fmt(cr), fmt(abs(dr - cr))))
    if any(r["ref"] == a.ref for r in rows): why.append("ref %s is already in the journal" % a.ref)
    try: day = date.fromisoformat(a.date)
    except ValueError: why.append("date %r is not YYYY-MM-DD" % a.date)
    if why:
        print("REFUSED, nothing written: " + "; ".join(why)); return 1
    cols = ["date", "ref", "account", "debit", "credit", "memo"]; new = not os.path.exists(a.journal)
    if not new:
        with open(a.journal, newline="") as f: head = next(csv.reader(f), cols)
        cols = [c.strip().lower() for c in head]
    with open(a.journal, "a", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore", restval="")
        if new: w.writeheader()
        for which, account, amount in lines:
            w.writerow({"date": day.isoformat(), "ref": a.ref, "account": account, "memo": a.memo,
                        "debit": "%.2f" % amount if which == "dr" else "", "credit": "%.2f" % amount if which == "cr" else ""})
    total = sum(balances(load(a.journal)).values())
    print("posted %s on %s: debits = credits = %s; journal total %s" % (a.ref, day, fmt(dr), "0.00 OK" if not total else fmt(total) + " NOT ZERO, run check"))
    return 0 if not total else 1


def cmd_check(a, rows, accounts):
    bad = problems(rows, accounts, a.start, a.end)
    for b in bad: print(b)
    print("%d entries, %d lines, %d problems" % (len(entries(rows)), len(rows), len(bad)))
    return 1 if bad else 0


def cmd_tb(a, rows, accounts):
    used = [r for r in rows if not a.as_of or r["date"] <= a.as_of]
    bal = balances(used); dr = cr = ZERO
    print("Trial balance%s (%d of %d journal lines)" % (" as of %s" % a.as_of if a.as_of else "", len(used), len(rows)))
    print("%-34s %-10s %14s %14s" % ("account", "type", "debit", "credit"))
    for acc in sorted(bal, key=lambda k: (TYPES.index(accounts[k]) if accounts and k in accounts else 9, k)):
        b = bal[acc]; dr += max(b, ZERO); cr += max(-b, ZERO)
        print("%-34s %-10s %14s %14s" % (acc[:34], (accounts or {}).get(acc, "?" if accounts is not None else ""), fmt(b) if b > 0 else "", fmt(-b) if b < 0 else ""))
    print("%-34s %-10s %14s %14s" % ("total of balances", "", fmt(dr), fmt(cr)))
    print("%-34s %-10s %14s %14s" % ("total posted", "", fmt(sum(r["debit"] for r in used)), fmt(sum(r["credit"] for r in used))))
    if dr == cr: print("CHECK debits = credits: OK"); return 0
    print("CHECK debits = credits: FAILED, difference %s" % fmt(abs(dr - cr)))
    for b in problems(used, None): print("  " + b)
    return 1


def cmd_ledger(a, rows, accounts):
    lines = sorted((r for r in rows if r["account"] == a.account and (not a.as_of or r["date"] <= a.as_of)), key=lambda r: r["date"])
    if not lines: print("no lines for account %r%s" % (a.account, "; accounts: " + ", ".join(sorted({r["account"] for r in rows})) if rows else "")); return 1
    run = ZERO
    print("%-10s %-12s %12s %12s %16s  %s" % ("date", "ref", "debit", "credit", "balance", "memo"))
    for r in lines:
        run += r["debit"] - r["credit"]
        print("%-10s %-12s %12s %12s %16s  %s" % (r["date"], r["ref"][:12], fmt(r["debit"]) if r["debit"] else "", fmt(r["credit"]) if r["credit"] else "", side(run), r["memo"][:40]))
    kind = (accounts or {}).get(a.account)
    note = "" if not kind or not run else " (normal side for %s)" % kind if side(run)[-2:] == NORMAL[kind] else " (NOT the normal side for %s: check it)" % kind
    print("balance of %s: %s%s" % (a.account, side(run), note))
    return 0


def cmd_statements(a, rows, accounts):
    if accounts is None: sys.exit("books: statements need the chart of accounts (%s with the columns account, type)" % a.accounts)
    bad = problems([r for r in rows if r["date"] <= a.end], accounts)
    period, before, close = balances(rows, a.start, a.end), balances(rows, None, a.start.fromordinal(a.start.toordinal() - 1)), balances(rows, None, a.end)
    def block(title, kind, bal, sign):
        total = ZERO; print(title)
        for acc in sorted(k for k in bal if accounts.get(k) == kind and bal[k]):
            print("  %-34s %14s" % (acc[:34], fmt(sign * bal[acc]))); total += sign * bal[acc]
        print("  %-34s %14s" % ("total", fmt(total)))
        return total
    print("Income statement %s to %s" % (a.start, a.end))
    income, expense = block("Income", "income", period, -1), block("Expenses", "expense", period, 1)
    profit = income - expense
    print("PROFIT for the period %31s" % fmt(profit))
    print("\nBalance sheet as of %s" % a.end)
    assets, liabilities, equity = block("Assets", "asset", close, 1), block("Liabilities", "liability", close, -1), block("Equity accounts", "equity", close, -1)
    earlier = -sum(v for k, v in before.items() if accounts.get(k) in ("income", "expense"))
    print("  %-34s %14s\n  %-34s %14s" % ("profit of earlier periods", fmt(earlier), "profit for the period", fmt(profit)))
    right = liabilities + equity + earlier + profit
    print("assets %s; liabilities + equity %s" % (fmt(assets), fmt(right)))
    for b in bad: print("  " + b)
    if assets == right and not bad: print("CHECK assets = liabilities + equity: OK"); return 0
    print("CHECK assets = liabilities + equity: FAILED, difference %s" % fmt(abs(assets - right)))
    return 1


def main():
    day = date.fromisoformat
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--journal", default="journal.csv"); p.add_argument("--accounts", default="accounts.csv")
    files = argparse.ArgumentParser(add_help=False)                 # so that both options also work after the command
    files.add_argument("--journal", default=argparse.SUPPRESS); files.add_argument("--accounts", default=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True); add = lambda name: sub.add_parser(name, parents=[files])
    s = add("post"); s.add_argument("--date", required=True); s.add_argument("--ref", required=True); s.add_argument("--memo", default="")
    s.add_argument("lines", nargs="+", metavar="Dr:account:amount")
    s = add("check"); s.add_argument("--from", dest="start", type=day); s.add_argument("--to", dest="end", type=day)
    s = add("tb"); s.add_argument("--as-of", type=day)
    s = add("ledger"); s.add_argument("account"); s.add_argument("--as-of", type=day)
    s = add("statements"); s.add_argument("--from", dest="start", type=day, required=True); s.add_argument("--to", dest="end", type=day, required=True)
    a = p.parse_args()
    return {"post": cmd_post, "check": cmd_check, "tb": cmd_tb, "ledger": cmd_ledger, "statements": cmd_statements}[a.cmd](a, load(a.journal), chart(a.accounts))


if __name__ == "__main__":
    sys.exit(main())
