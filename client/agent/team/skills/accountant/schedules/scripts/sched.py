#!/usr/bin/env python3
"""sched - depreciation, loan, receivables-ageing and tax schedules. Standard library only; money is decimal.Decimal,
rounded half up to the cent at the point each command states.

  sched.py dep --cost 18400 --residual 2400 --life 5 --method sl --bought 2026-03-17 --first-year month
  sched.py dep --cost 26000 --residual 3000 --method db --rate 25 --bought 2025-05-20 --first-year month --years 4
        --first-year (the part-year rule, it must come from the policy): month = from the month of purchase, that month
        counted in full; next-month = from the month after; half = half a year; full = a full year; days = by days
        --year-end MM-DD (default 12-31). sl: (cost - residual) / life a year. db: rate % of the net book value at the
        start of the year, never below the residual value. Each year's charge is rounded and the next year starts
        from the rounded net book value.
  sched.py loan --principal 24000 --rate 6.5 --payments 36 [--per-year 12]
        level payment rounded to the cent, interest rounded each period, the last payment takes the difference
  sched.py age INVOICES.csv --as-of 2026-03-31 [--credits FILE ...] [--basis date|due]
        INVOICES.csv: customer, invoice, date, amount (and due for --basis due); a credits file (payments, credit
        notes): invoice, amount, date. Buckets by days from the invoice date (or due date) to --as-of: 0-30, 31-60,
        61-90, over 90. Anything dated after --as-of is left out and counted in a note.
  sched.py tax --rate 19 --net 10.99 4.49 7.25      or      --gross 119.00 21.40
        tax on each amount and on their sum, so the difference between rounding per line and once on the total shows
"""
import argparse, csv, sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

ZERO, CENT = Decimal(0), Decimal("0.01")


def money(text):
    return Decimal(str(text).strip().replace(",", ""))


def cents(x):
    return Decimal(x).quantize(CENT, ROUND_HALF_UP)


def fmt(x):
    return format(cents(x), ",.2f")


def year_end(day, mmdd):
    """The end of the fiscal year that contains day."""
    m, d = (int(x) for x in mmdd.split("-"))
    end = date(day.year, m, d)
    return end if day <= end else date(day.year + 1, m, d)


def first_fraction(bought, end, rule):
    if rule == "full": return Decimal(1)
    if rule == "half": return Decimal(1) / 2
    if rule == "days": return Decimal((end - bought).days + 1) / ((end - date(end.year - 1, end.month, end.day)).days)
    months = (end.year - bought.year) * 12 + end.month - bought.month + 1          # the month of purchase counts
    return Decimal(months - (rule == "next-month")) / 12


def cmd_dep(a):
    if a.method == "db" and a.rate is None: sys.exit("sched: declining balance needs --rate (percent a year); the policy must state it")
    if a.method == "sl" and a.life is None: sys.exit("sched: straight line needs --life (years)")
    if a.first_year is None: sys.exit("sched: give --first-year month, next-month, half, full or days; if the policy does not state the part-year rule, say that it is missing")
    end = year_end(a.bought, a.year_end); frac = first_fraction(a.bought, end, a.first_year)
    nbv, total, n = a.cost, ZERO, 0
    years = a.years or (int(a.life) + 2 if a.life else 8)
    print("%s, cost %s, residual %s, bought %s, first year %s of a year" % ("straight line over %s years" % a.life if a.method == "sl" else "declining balance %s%%" % a.rate,
                                                                          fmt(a.cost), fmt(a.residual), a.bought, frac.quantize(Decimal("0.0001"))))
    print("%-12s %14s %14s %14s %14s" % ("year to", "opening", "charge", "accumulated", "net book value"))
    while n < years and nbv > a.residual:
        full = (a.cost - a.residual) / a.life if a.method == "sl" else nbv * a.rate / 100
        charge = min(cents(full * (frac if n == 0 else 1)), nbv - a.residual)
        if a.method == "sl" and nbv - a.residual - charge <= CENT * int(a.life): charge = nbv - a.residual      # the last year takes the rounding cents
        total += charge; print("%-12s %14s %14s %14s %14s" % (end, fmt(nbv), fmt(charge), fmt(total), fmt(nbv - charge)))
        nbv -= charge; n += 1; end = date(end.year + 1, end.month, end.day)
    ok = a.cost - total == nbv and nbv >= a.residual
    print("CHECK cost - accumulated = net book value, not below residual: %s" % ("OK" if ok else "FAILED"))
    return 0 if ok else 1


def cmd_loan(a):
    r = a.rate / 100 / a.per_year
    pay = cents(a.principal * r / (1 - (1 + r) ** -a.payments)) if r else cents(a.principal / a.payments)
    bal, interest_total, paid = a.principal, ZERO, ZERO
    print("payment %s, %d payments, %s%% a year, %d a year" % (fmt(pay), a.payments, a.rate, a.per_year))
    print("%4s %14s %12s %12s %14s" % ("no", "payment", "interest", "principal", "balance"))
    for n in range(1, a.payments + 1):
        interest = cents(bal * r); amount = bal + interest if n == a.payments else pay
        bal -= amount - interest; interest_total += interest; paid += amount
        print("%4d %14s %12s %12s %14s" % (n, fmt(amount), fmt(interest), fmt(amount - interest), fmt(bal)))
    print("total paid %s = principal %s + interest %s" % (fmt(paid), fmt(a.principal), fmt(interest_total)))
    ok = bal == 0 and paid == a.principal + interest_total
    print("CHECK balance ends at zero: %s" % ("OK" if ok else "FAILED"))
    return 0 if ok else 1


def rows(path):
    with open(path, newline="") as f:
        return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def cmd_age(a):
    names = ("0-30", "31-60", "61-90", "over 90"); col = "due" if a.basis == "due" else "date"
    try:
        inv = {r["invoice"]: {"customer": r["customer"], "day": date.fromisoformat(r[col]), "issued": date.fromisoformat(r["date"]),
                              "amount": money(r["amount"]), "open": money(r["amount"])} for r in rows(a.invoices)}
        credits = [(r["invoice"], money(r["amount"]), date.fromisoformat(r["date"]), path) for path in a.credits or [] for r in rows(path)]
    except (KeyError, ValueError, InvalidOperation) as e:
        sys.exit("sched: cannot read the files (%s: %s); invoices need customer, invoice, date, amount; credits need invoice, amount, date" % (type(e).__name__, e))
    late = [i for i, v in inv.items() if v["issued"] > a.as_of]; skipped = 0; credited = ZERO
    for i in late: del inv[i]
    for i, amount, day, path in credits:
        if day > a.as_of: skipped += 1
        elif i not in inv: print("WARNING %s: %s for invoice %r, which is not an open invoice at %s" % (path, fmt(amount), i, a.as_of))
        else: inv[i]["open"] -= abs(amount); credited += abs(amount)
    table = {}
    for i, v in sorted(inv.items()):
        if v["open"] < 0: print("WARNING invoice %s is credited by more than its amount: open %s" % (i, fmt(v["open"])))
        days = (a.as_of - v["day"]).days
        k = 0 if days <= 30 else 1 if days <= 60 else 2 if days <= 90 else 3
        row = table.setdefault(v["customer"], [ZERO] * 4); row[k] += v["open"]
    print("Open items as of %s, by days from the %s date" % (a.as_of, "due" if a.basis == "due" else "invoice"))
    print("%-28s" % "customer" + "".join("%13s" % n for n in names) + "%13s%13s" % ("total", "over 30"))
    for c in sorted(table):
        if any(table[c]): print("%-28s" % c[:28] + "".join("%13s" % fmt(x) for x in table[c]) + "%13s%13s" % (fmt(sum(table[c])), fmt(sum(table[c][1:]))))
    tot = [sum((table[c][k] for c in table), ZERO) for k in range(4)]
    print("%-28s" % "TOTAL" + "".join("%13s" % fmt(x) for x in tot) + "%13s%13s" % (fmt(sum(tot)), fmt(sum(tot[1:]))))
    print("left out because dated after %s: %d invoices, %d payments or credit notes" % (a.as_of, len(late), skipped))
    ok = sum(tot) == sum((v["amount"] for v in inv.values()), ZERO) - credited
    print("CHECK buckets = invoiced - paid and credited: %s" % ("OK" if ok else "FAILED"))
    return 0 if ok else 1


def cmd_tax(a):
    amounts, gross = (a.gross, True) if a.gross else (a.net, False)
    if not amounts: sys.exit("sched: give --net or --gross amounts")
    part = lambda x: x * a.rate / (100 + a.rate) if gross else x * a.rate / 100
    print("rate %s%%, amounts are %s; tax = amount x %s" % (a.rate, "gross (tax included)" if gross else "net", "rate / (100 + rate)" if gross else "rate / 100"))
    print("%14s %12s %14s" % ("gross" if gross else "net", "tax", "net" if gross else "gross"))
    per_line = ZERO
    for x in amounts:
        t = cents(part(x)); per_line += t
        print("%14s %12s %14s" % (fmt(x), fmt(t), fmt(x - t if gross else x + t)))
    total = sum(amounts, ZERO); once = cents(part(total))
    print("rounded per line:      tax %s" % fmt(per_line))
    print("rounded once on %s: tax %s, %s %s" % (fmt(total), fmt(once), "net" if gross else "gross", fmt(total - once if gross else total + once)))
    if per_line != once: print("THE TWO DIFFER by %s: the stated rounding rule decides which one applies" % fmt(abs(per_line - once)))
    return 0


def main():
    day = date.fromisoformat
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("dep"); s.add_argument("--cost", type=money, required=True); s.add_argument("--residual", type=money, default=ZERO)
    s.add_argument("--life", type=money); s.add_argument("--method", choices=("sl", "db"), required=True); s.add_argument("--rate", type=money)
    s.add_argument("--bought", type=day, required=True); s.add_argument("--first-year", choices=("month", "next-month", "half", "full", "days"))
    s.add_argument("--year-end", default="12-31"); s.add_argument("--years", type=int)
    s = sub.add_parser("loan"); s.add_argument("--principal", type=money, required=True); s.add_argument("--rate", type=money, required=True)
    s.add_argument("--payments", type=int, required=True); s.add_argument("--per-year", type=int, default=12)
    s = sub.add_parser("age"); s.add_argument("invoices"); s.add_argument("--as-of", type=day, required=True)
    s.add_argument("--credits", nargs="+"); s.add_argument("--basis", choices=("date", "due"), default="date")
    s = sub.add_parser("tax"); s.add_argument("--rate", type=money, required=True)
    s.add_argument("--net", type=money, nargs="+"); s.add_argument("--gross", type=money, nargs="+")
    a = p.parse_args()
    return {"dep": cmd_dep, "loan": cmd_loan, "age": cmd_age, "tax": cmd_tax}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
