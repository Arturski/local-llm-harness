#!/usr/bin/env python3
"""recon - match a bank statement against the cash book and classify what is left. Standard library only; decimal money.

  recon.py BANK.csv BOOK.csv --bank-balance 8412.07 --book-balance 7630.55 [--to 2026-03-31] [--days 7]
           [--prior OUTSTANDING.csv] [--trust bank|book]

Both files have the columns date (YYYY-MM-DD) and amount (signed: money in is positive, money out negative), and
optionally ref and description, in any order. --prior lists the book items that were still outstanding at the last
reconciliation (columns ref, amount). The balances are the closing balances of the statement and of the cash book.

Matching, each line used once: 1 same ref and amount; 2 a bank line that clears an item of --prior; 3 same ref but
another amount (reported as an error; --trust says which side is right, default bank); 4 same amount with dates at
most --days apart, nearest first. What is left on the book side adjusts the bank balance (outstanding payments,
deposits in transit); what is left on the bank side adjusts the book balance (charges, interest, direct debits).
Exit status 1 when the two adjusted balances differ.
"""
import argparse, csv, sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

ZERO = Decimal(0)


def money(text):
    t = (text or "").strip().replace(",", "")
    if t.startswith("(") and t.endswith(")"): t = "-" + t[1:-1]
    return Decimal(t)


def fmt(x):
    return format(Decimal(x).quantize(Decimal("0.01"), ROUND_HALF_UP), ",.2f")


def load(path, end=None, dated=True):
    out = []
    with open(path, newline="") as f:
        for n, r in enumerate(csv.DictReader(f), 2):
            r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
            try:
                day = date.fromisoformat(r["date"]) if dated or r.get("date") else None
                item = {"date": day, "ref": r.get("ref", "").upper(), "amount": money(r["amount"]), "text": r.get("description", ""), "used": False}
            except (KeyError, ValueError, InvalidOperation) as e:
                sys.exit("recon: %s line %d cannot be read (%s: %s); columns needed: date, amount; optional: ref, description" % (path, n, type(e).__name__, e))
            if not (end and day and day > end): out.append(item)
    return out


def show(x):
    return "%s %-10s %12s  %s" % (x["date"] or "          ", x["ref"][:10], fmt(x["amount"]), x["text"][:40])


def nines(a, b):
    d = abs(a - b)
    return bool(d) and (d * 100) % 9 == 0


def pair(left, right, same):
    """Pair each unused item of left with the first unused item of right for which same(l, r); returns the pairs."""
    out = []
    for l in left:
        if l["used"]: continue
        for r in right:
            if not r["used"] and same(l, r):
                l["used"] = r["used"] = True; out.append((l, r)); break
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bank"); p.add_argument("book")
    p.add_argument("--bank-balance", type=money); p.add_argument("--book-balance", type=money)
    p.add_argument("--to", type=date.fromisoformat, help="ignore lines dated after this day")
    p.add_argument("--days", type=int, default=7); p.add_argument("--prior"); p.add_argument("--trust", choices=("bank", "book"), default="bank")
    a = p.parse_args()
    bank, book = load(a.bank, a.to), load(a.book, a.to)
    prior = load(a.prior, dated=False) if a.prior else []

    by_ref = pair(bank, book, lambda b, k: b["ref"] and b["ref"] == k["ref"] and b["amount"] == k["amount"])
    cleared = pair(bank, prior, lambda b, o: b["amount"] == o["amount"] and (b["ref"] == o["ref"] or not (b["ref"] and o["ref"])))
    differ = pair(bank, book, lambda b, k: b["ref"] and b["ref"] == k["ref"] and (b["amount"] > 0) == (k["amount"] > 0))
    by_amount = []
    for gap in range(a.days + 1):                                    # nearest dates first
        by_amount += pair(bank, book, lambda b, k: b["amount"] == k["amount"] and abs((b["date"] - k["date"]).days) == gap)
    book_only = [k for k in book if not k["used"]] + [o for o in prior if not o["used"]]
    bank_only = [b for b in bank if not b["used"]]
    payments, deposits = [k for k in book_only if k["amount"] < 0], [k for k in book_only if k["amount"] > 0]

    print("matched: %d by ref and amount, %d by amount within %d days; bank lines %d, book lines %d" % (len(by_ref), len(by_amount), a.days, len(bank), len(book)))
    for b, k in by_amount: print("  by amount, check the pair: bank %s | book %s" % (show(b).strip(), show(k).strip()))
    if cleared:
        print("\ncleared now, outstanding at the last reconciliation (no adjustment):")
        for b, _ in cleared: print("  " + show(b))
    fix = ZERO                                                       # what the errors add to the side that is wrong
    if differ:
        print("\nSAME REF, DIFFERENT AMOUNT (an error; %s taken as right, check the source document):" % a.trust)
        for b, k in differ:
            d = b["amount"] - k["amount"]; fix += d if a.trust == "bank" else -d
            print("  %-10s bank %s, book %s, difference %s%s" % (b["ref"], fmt(b["amount"]), fmt(k["amount"]), fmt(abs(d)),
                                                               " (divides by 9: transposed digits or a shifted decimal point)" if nines(b["amount"], k["amount"]) else ""))
    for title, items in (("book only, payments not yet presented (outstanding cheques)", payments), ("book only, deposits in transit", deposits),
                         ("bank only, not yet in the book (charges, interest, direct debits and credits)", bank_only)):
        print("\n%s: %d lines, total %s" % (title, len(items), fmt(sum((x["amount"] for x in items), ZERO))))
        for x in items: print("  " + show(x))
    for b in bank_only:
        for k in book_only:
            if (b["amount"] > 0) == (k["amount"] > 0) and nines(b["amount"], k["amount"]) and sorted(fmt(b["amount"])) == sorted(fmt(k["amount"])):
                print("\npossible transposition, not adjusted: bank %s against book %s" % (show(b).strip(), show(k).strip()))
    if a.bank_balance is None or a.book_balance is None:
        print("\nno adjusted balances: give --bank-balance and --book-balance (the closing balances)"); return 0
    out, dep, unbooked = sum((x["amount"] for x in payments), ZERO), sum((x["amount"] for x in deposits), ZERO), sum((x["amount"] for x in bank_only), ZERO)
    adj_bank = a.bank_balance + dep + out + (fix if a.trust == "book" else ZERO)
    adj_book = a.book_balance + unbooked + (fix if a.trust == "bank" else ZERO)
    print("\nbank balance %s + deposits in transit %s - outstanding payments %s%s" % (fmt(a.bank_balance), fmt(dep), fmt(-out), " + corrections %s" % fmt(fix) if a.trust == "book" and fix else ""))
    print("  ADJUSTED BANK BALANCE %s" % fmt(adj_bank))
    print("book balance %s + bank-only lines %s%s" % (fmt(a.book_balance), fmt(unbooked), " + corrections %s" % fmt(fix) if a.trust == "bank" and fix else ""))
    print("  ADJUSTED BOOK BALANCE %s" % fmt(adj_book))
    if adj_bank == adj_book: print("CHECK adjusted balances agree: OK"); return 0
    d = adj_bank - adj_book
    print("CHECK adjusted balances agree: FAILED, bank - book = %s%s" % (fmt(d), "; divides by 9: look for transposed digits" if nines(adj_bank, adj_book) else ""))
    print("  look for: a wrong closing balance, a line matched to the wrong partner, an item of last month's list (--prior), a line after the cut-off (--to)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
