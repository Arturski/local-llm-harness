"""Bookkeeping: six folders with the records of an invented small business as CSV files and a note that states the rules
(README.md, POLICY.md or memo.md). Each asks for a few figures in answer.json. The records come from random.Random with a
fixed seed and Decimal amounts; the check computes the truth from the same generated records and compares money to the
cent (a difference of at most 0.005; numbers may be given as strings, with thousands separators or a currency sign).

The traps are the ones the controls of the trade exist for: an entry whose debits and credits differ, an entry dated
after the period that sits in the middle of the file, tax rounded per line where the policy says per document, credit
notes with positive amounts, a cheque from last month's list, two deposits of the same amount, two swapped digits, a
month of purchase that counts in full, an asset that reaches its residual value during the year, a receipt dated after
the report date, an invoice exactly 30 days old, and a bill that belongs to the next year.

The reference solutions read the files in the folder, so the self-test also proves that the files carry everything
needed. WRONG lists, per task, the answers the tempting mistakes lead to; an assert at the end checks that every changed
figure fails its key. Standard library only; nothing is run in the sandbox, so no check needs Docker."""
import csv, json, os, random, re
from datetime import date, timedelta
from decimal import Decimal as D, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP
from functools import lru_cache
from common import write, read, result, answer_json

PROFILE = "accountant"
SEED = 26113
ZERO, CENT = D(0), D("0.01")

TAIL = "Python 3 with the standard library is available. Write `answer.json` in this folder with exactly these keys:"


def ask(question, keys):
    return "%s %s %s. Amounts are numbers with two decimals." % (" ".join(question.split()), TAIL, keys)


def cents(x, mode=ROUND_HALF_UP):
    return D(x).quantize(CENT, mode)


def amt(rng, lo, hi, step=1):
    """An amount from lo to hi (whole units) with cents; step 100 gives whole units, 1000 whole tens."""
    return D(rng.randrange(lo * 100, hi * 100, step)) / 100


def table(work, rel, head, rows):
    with open(os.path.join(work, rel), "w", newline="") as f:
        w = csv.writer(f); w.writerow(head); w.writerows(rows)


def rows_of(work, rel):
    with open(os.path.join(work, rel), newline="") as f: return list(csv.DictReader(f))


def save(work, **keys):
    with open(os.path.join(work, "answer.json"), "w") as f:
        json.dump({k: float(v) if isinstance(v, D) else v for k, v in keys.items()}, f, indent=1)


def transpose(x):
    """x with two neighbouring digits of its whole part swapped, the classic copying error; the difference divides by 9."""
    s = "%.2f" % x; whole = s.split(".")[0]
    i = next(i for i in range(len(whole) - 2, -1, -1) if whole[i] != whole[i + 1] and not (i == 0 and whole[1] == "0"))
    return D(whole[:i] + whole[i + 1] + whole[i] + whole[i + 2:] + s[len(whole):])


# ---------------------------------------------------------------- reading an answer: tolerant about form, strict about the value
def money(v):
    """The amount in a JSON value: 1234.5, "1,234.50", "EUR 1.234,50", "(250.00)" for a negative; None for anything else."""
    if isinstance(v, bool) or v is None: return None
    if isinstance(v, (int, float)): return D(str(v))
    if not isinstance(v, str): return None
    t = re.sub(r"[^\d,.()\-]", "", v); neg = t.startswith("-") or (t.startswith("(") and t.endswith(")")); t = t.strip("()-")
    if "," in t and "." in t: t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t: t = t.replace(",", ".") if re.fullmatch(r"\d+,\d{1,2}", t) else t.replace(",", "")
    elif t.count(".") > 1: t = t.replace(".", "")
    try: return -D(t) if neg else D(t)
    except InvalidOperation: return None


def is_money(truth, any_sign=False):
    def judge(v):
        m = money(v)
        return m is not None and abs((abs(m) if any_sign else m) - truth) <= D("0.005")
    return judge


def is_ref(truth):
    """The value names the right reference and no other: "JV-1037", "jv 1037", "cheque 2210" or 2210."""
    flat = lambda v: re.sub(r"[^A-Z0-9]", "", str(v).upper())
    def judge(v):
        if isinstance(v, float) and v == int(v): v = int(v)
        if isinstance(v, bool) or not isinstance(v, (str, int)): return False
        found = {flat(x) for x in re.findall(r"[A-Za-z]+-?\d+|\d+", str(v))}
        return flat(v) == flat(truth) or found == {flat(truth)} or found == {re.sub(r"\D", "", truth)}
    return judge


def is_one_of(truth, names):
    """The value names the right one of `names` and no other, ignoring case, punctuation and "&" against "and"."""
    flat = lambda v: re.sub(r"[^a-z0-9]", "", str(v).lower().replace("&", " and "))
    return lambda v: isinstance(v, str) and [n for n in names if flat(n) in flat(v)] == [truth]


MISSING = object()


def graded(work, final, tests):
    """tests: [(key, judge(value) -> bool, what was wanted)]. One part per key; a missing key fails its part."""
    ans, misplaced = answer_json(work, final)
    if ans is None: return result(0, len(tests), "no answer.json, and no JSON object in the final message")
    ans = {str(k).strip().lower(): v for k, v in ans.items()}; bad = []
    for key, judge, want in tests:
        v = ans.get(key, MISSING)
        if v is MISSING or not judge(v): bad.append("%s: got %s, want %s" % (key, "nothing" if v is MISSING else repr(v)[:40], want))
    return result(len(tests) - len(bad), len(tests), "; ".join(bad) or "every key right", misplaced=misplaced)


# ---------------------------------------------------------------- trial (tune): a journal with one unbalanced entry and one entry dated after the quarter
# Truth: total_debits 180,602.94; bank_balance 14,127.64; trade_payables_balance 13,992.22; unbalanced_ref JV-1007.
# Mistakes and where they land:
#   the entry dated 1 April counted in (it is not the last one in the file): total 182,942.50; bank 11,788.08; payables 11,652.66
#   the credit column added up instead of the debit column: total 180,638.94 (the two sides of JV-1007 are 36.00 apart)
#   the unbalanced entry left out of the total: 178,596.38
#   trade-payables as debits minus credits: -13,992.22
#   the entry dated outside the quarter named as the unbalanced one: JV-1049
Q1 = (date(2026, 1, 1), date(2026, 3, 31))
CHART = [("bank", "asset"), ("trade-receivables", "asset"), ("inventory", "asset"), ("equipment", "asset"), ("trade-payables", "liability"),
         ("bank-loan", "liability"), ("owner-capital", "equity"), ("sales", "income"), ("cost-of-sales", "expense"), ("wages", "expense"),
         ("rent", "expense"), ("utilities", "expense")]


@lru_cache(None)
def trial():
    rng = random.Random(SEED + 1); day = lambda lo, hi: Q1[0] + timedelta(days=rng.randint(lo, hi)); E = []
    def entry(d, memo, *lines): E.append({"date": d, "memo": memo, "lines": [(a, D(dr), D(cr)) for a, dr, cr in lines], "key": d.toordinal() + rng.uniform(-7, 7)})
    def two(d, memo, debit, credit, x): entry(d, memo, (debit, x, 0), (credit, 0, x))
    two(date(2026, 1, 2), "owner pays in capital", "bank", "owner-capital", amt(rng, 30000, 40000, 10000))
    two(date(2026, 1, 5), "bank loan received", "bank", "bank-loan", amt(rng, 8000, 15000, 10000))
    two(date(2026, 1, 8), "workshop stands and tools", "equipment", "bank", amt(rng, 4000, 7000))
    for _ in range(9): two(day(4, 85), "bicycles and parts bought on credit", "inventory", "trade-payables", amt(rng, 1500, 6000))
    for i in range(14):
        s = amt(rng, 600, 3200); cost = cents(s * rng.randint(55, 70) / 100)
        entry(day(7, 89), "sale on credit", ("trade-receivables", transpose(s) if i == 6 else s, 0), ("sales", 0, s), ("cost-of-sales", cost, 0), ("inventory", 0, cost))
        if i == 6: E[-1]["unbalanced"] = True
    for _ in range(9): two(day(20, 89), "received from customer", "bank", "trade-receivables", amt(rng, 500, 2500))
    for _ in range(6): two(day(25, 87), "paid to supplier", "trade-payables", "bank", amt(rng, 1500, 4000))
    two(Q1[1], "paid to supplier", "trade-payables", "bank", amt(rng, 1500, 4000))                 # the last day of the quarter: in
    two(date(2026, 4, 1), "paid to supplier", "trade-payables", "bank", amt(rng, 2000, 3500)); E[-1]["late"] = True      # the day after: out
    for d in (date(2026, 1, 30), date(2026, 2, 27), Q1[1]): two(d, "wages", "wages", "bank", amt(rng, 4200, 4900))
    for m in (1, 2, 3):
        two(date(2026, m, 2), "workshop rent", "rent", "bank", D("1850.00")); two(date(2026, m, rng.randint(12, 24)), "electricity and water", "utilities", "bank", amt(rng, 240, 420))
    E.sort(key=lambda e: e["key"])                                   # the order of typing: roughly, not exactly, the order of the dates
    for n, e in enumerate(E): e["ref"] = "JV-%04d" % (1001 + n)
    odd, late = next(e for e in E if e.get("unbalanced")), next(e for e in E if e.get("late"))
    assert late is not E[-1] and odd is not E[-1]
    def figures(entries):
        lines = [l for e in entries for l in e["lines"]]
        return {"total_debits": sum(l[1] for l in lines), "bank_balance": sum(l[1] - l[2] for l in lines if l[0] == "bank"),
                "trade_payables_balance": sum(l[2] - l[1] for l in lines if l[0] == "trade-payables")}
    inside = [e for e in E if Q1[0] <= e["date"] <= Q1[1]]
    truth = dict(figures(inside), unbalanced_ref=odd["ref"])
    assert truth["bank_balance"] > 0 and truth["trade_payables_balance"] > 0
    credits = sum(l[2] for e in inside for l in e["lines"])
    wrong = [("the April entry counted in", figures(E)), ("credit column added up", {"total_debits": credits}),
             ("unbalanced entry left out", {"total_debits": truth["total_debits"] - sum(l[1] for l in odd["lines"])}),
             ("payables as debits minus credits", {"trade_payables_balance": -truth["trade_payables_balance"]}),
             ("the entry outside the quarter named", {"unbalanced_ref": late["ref"]})]
    return E, truth, wrong


def trial_setup(w):
    E, _, _ = trial()
    table(w, "journal.csv", ["date", "ref", "account", "debit", "credit", "memo"],
          [[e["date"], e["ref"], a, "%.2f" % dr if dr else "", "%.2f" % cr if cr else "", e["memo"]] for e in E for a, dr, cr in e["lines"]])
    table(w, "accounts.csv", ["account", "type"], CHART)
    write(w, "README.md", '''
        # Harrowgate Cycle Works: the journal of the first quarter of 2026

        - journal.csv has one row per line of a journal entry. Rows with the same ref are one entry. A row has an
          amount in debit or in credit, never in both.
        - The rows are in the order in which the entries were typed in. That is not the order of their dates.
          The date of an entry decides the period it belongs to.
        - accounts.csv is the chart of accounts with the type of each account.
        - The business started on 2 January 2026, so there are no opening balances.
        - How to report a balance: as a positive number when it is on the normal side of its account type (debit for
          asset and expense; credit for liability, equity and income), as a negative number otherwise.
        ''')


TRIAL_PROMPT = ask("""journal.csv is the journal of Harrowgate Cycle Works, accounts.csv its chart of accounts; README.md explains
both. Prepare the trial balance for the first quarter of 2026, 1 January to 31 March. One entry of the quarter does not
balance: report it, do not correct it. We need the total of all debit amounts posted in the quarter, as recorded; the
balances of the accounts bank and trade-payables at 31 March; and the ref of the entry that does not balance.""",
                   '"total_debits", "bank_balance", "trade_payables_balance", "unbalanced_ref"')


def trial_tests():
    t = trial()[1]
    return [(k, is_money(t[k]), "%.2f" % t[k]) for k in ("total_debits", "bank_balance", "trade_payables_balance")] + [("unbalanced_ref", is_ref(t["unbalanced_ref"]), t["unbalanced_ref"])]


def trial_ref(w):
    rows = [r for r in rows_of(w, "journal.csv") if "2026-01-01" <= r["date"] <= "2026-03-31"]
    kind = {r["account"]: r["type"] for r in rows_of(w, "accounts.csv")}; assert kind["bank"] == "asset" and kind["trade-payables"] == "liability"
    dr = lambda r: D(r["debit"] or 0); cr = lambda r: D(r["credit"] or 0); off = {}
    for r in rows: off[r["ref"]] = off.get(r["ref"], ZERO) + dr(r) - cr(r)
    odd = [ref for ref, x in off.items() if x]; assert len(odd) == 1
    save(w, total_debits=sum(dr(r) for r in rows), bank_balance=sum(dr(r) - cr(r) for r in rows if r["account"] == "bank"),
         trade_payables_balance=sum(cr(r) - dr(r) for r in rows if r["account"] == "trade-payables"), unbalanced_ref=odd[0])


# ---------------------------------------------------------------- vat (tune): net and gross documents, two rates, credit notes, rounding per document
# Truth: net_standard 9,916.96; tax_standard 1,884.20; net_reduced 6,985.51; tax_reduced 489.02.
# Mistakes and where they land (net_standard; tax_standard; net_reduced; tax_reduced):
#   tax rounded on every line:                   9,916.94; 1,884.24; 6,985.52; 488.98
#   tax rounded once on the month's total:       9,916.95; 1,884.23; 6,985.52; 488.98
#   half to even, or floats with round():        9,916.96; 1,884.18; 6,985.51; 489.00
#   credit notes added:                          12,161.14; 2,310.60; 7,751.89; 542.66
#   credit notes left out:                       11,039.05; 2,097.40; 7,368.70; 515.84
#   gross amounts taxed as if they were net:     10,607.30; 2,015.39; 7,141.77; 499.95
#   documents of February and April counted in:  10,583.71; 2,010.89; 8,806.01; 616.45
RATE = {"S": D(19), "R": D(7)}
MARCH = (date(2026, 3, 1), date(2026, 3, 31))
TRADE = ["Corvid Catering", "The Saltbox Inn", "Minnow & Rye", "Pellham School Kitchens", "Oxlip Bakery"]
GOODS = {"S": ["saucepan set", "chef's knife", "steel shelving", "gas torch", "mixing bowls", "apron pack", "chopping boards", "whisk set"],
         "R": ["olive oil 5 l", "flour 25 kg", "sea salt 10 kg", "tinned tomatoes", "dried yeast", "rapeseed oil 20 l", "sugar 25 kg", "rice 10 kg"]}


@lru_cache(None)
def vat():
    rng = random.Random(SEED + 19802); docs = []                      # a seed for which rounding per line, per document and per month all differ by several cents
    def doc(kind, d, basis=None, lines=None, n=None):
        basis = basis or ("net" if rng.random() < 0.55 else "gross")
        lines = lines or [(r, amt(rng, 3, 480)) for r in (rng.choice("SSR") for _ in range(n or rng.randint(1, 5)))]
        docs.append({"kind": kind, "date": d, "basis": basis, "customer": rng.choice(TRADE) if basis == "net" else "counter sale",
                     "lines": [(rng.choice(GOODS[r]), x, r) for r, x in lines]})
    for d in [1, 31] + [rng.randint(2, 30) for _ in range(20)]: doc("invoice", date(2026, 3, d))
    for x, r in (("7.50", "S"), ("17.50", "S"), ("37.50", "R"), ("87.50", "R")):          # the tax ends on exactly half a cent
        doc("invoice", date(2026, 3, rng.randint(3, 29)), "net", [(r, D(x)), ("R" if r == "S" else "S", amt(rng, 20, 200))])
    for d in (4, 13, 26): doc("credit note", date(2026, 3, d), n=rng.randint(1, 2))
    for d in (date(2026, 2, 26), date(2026, 2, 28), date(2026, 4, 1), date(2026, 4, 2)): doc("invoice", d)
    doc("credit note", date(2026, 4, 1), n=1)
    docs.sort(key=lambda x: (x["kind"] != "invoice", x["date"]))      # numbered in date order, invoices first, then credit notes
    for n, x in enumerate(docs): x["doc"] = ("INV-%d" % (3104 + n)) if x["kind"] == "invoice" else "CN-%04d" % (381 + n)
    def figures(per="document", mode=ROUND_HALF_UP, cut=True, credit=-1, gross=True):
        out = {"S": [ZERO, ZERO], "R": [ZERO, ZERO]}; pool = {}
        for x in docs:
            sign = credit if x["kind"] == "credit note" else 1
            if cut and not MARCH[0] <= x["date"] <= MARCH[1]: continue
            for r in "SR":
                amounts = [a for _, a, rate in x["lines"] if rate == r]; inc = gross and x["basis"] == "gross"
                if per == "month": pool[r, inc] = pool.get((r, inc), ZERO) + sign * sum(amounts); continue
                for s in (amounts if per == "line" else [sum(amounts)] if amounts else []):
                    tax = cents(s * RATE[r] / (100 + RATE[r]) if inc else s * RATE[r] / 100, mode)
                    out[r][0] += sign * (s - tax if inc else s); out[r][1] += sign * tax
        for (r, inc), s in pool.items():
            tax = cents(s * RATE[r] / (100 + RATE[r]) if inc else s * RATE[r] / 100, mode)
            out[r][0] += s - tax if inc else s; out[r][1] += tax
        return {"net_standard": out["S"][0], "tax_standard": out["S"][1], "net_reduced": out["R"][0], "tax_reduced": out["R"][1]}
    wrong = [("tax rounded on every line", figures("line")), ("tax rounded once on the month's total", figures("month")),
             ("half to even, or floats with round()", figures(mode=ROUND_HALF_EVEN)), ("credit notes added", figures(credit=1)),
             ("credit notes left out", figures(credit=0)), ("gross amounts taxed as if net", figures(gross=False)),
             ("February and April counted in", figures(cut=False))]
    return docs, figures(), wrong


def vat_setup(w):
    docs, _, _ = vat()
    table(w, "sales.csv", ["document", "type", "date", "customer", "line", "description", "amount", "amount_is", "rate"],
          [[x["doc"], x["kind"], x["date"], x["customer"], n, text, "%.2f" % a, x["basis"], r] for x in docs for n, (text, a, r) in enumerate(x["lines"], 1)])
    write(w, "POLICY.md", '''
        # Brackwater Kitchen Supply: how we calculate sales tax

        - sales.csv lists every invoice and credit note, one row per line of the document.
        - The return of a month covers the invoices and credit notes dated in that month. The date of the document
          decides, not its place in the file and not the invoice a credit note belongs to.
        - Rates: S (standard) %d%%, R (reduced) %d%%.
        - Trade invoices are priced net (amount_is = net): the amount excludes tax, and tax = net x rate.
          Counter sales are priced gross (amount_is = gross): the amount includes tax, tax = gross x rate / (100 + rate),
          and net = gross - tax.
        - Rounding: tax is calculated per document and per rate, not per line. Add the amounts of the lines of one
          document that carry the same rate, calculate the tax on that sum and round it half up to the cent
          (0.005 becomes 0.01).
        - A credit note is calculated in the same way as an invoice and is then deducted. The amounts in sales.csv are
          positive on invoices and on credit notes.
        ''' % (RATE["S"], RATE["R"]))


VAT_PROMPT = ask("""sales.csv lists the invoices and credit notes of Brackwater Kitchen Supply. POLICY.md states how the business
calculates sales tax; follow it exactly. Prepare the figures for the March 2026 return: net sales and tax at the standard
rate, and net sales and tax at the reduced rate, each after deducting credit notes.""",
                 '"net_standard", "tax_standard", "net_reduced", "tax_reduced"')


def vat_tests():
    t = vat()[1]
    return [(k, is_money(t[k]), "%.2f" % t[k]) for k in ("net_standard", "tax_standard", "net_reduced", "tax_reduced")]


def vat_ref(w):
    s, r = re.search(r"S \(standard\) (\d+)%, R \(reduced\) (\d+)%", read(w, "POLICY.md")).groups(); rate = {"S": D(s), "R": D(r)}; sums = {}
    for x in rows_of(w, "sales.csv"):
        if x["date"][:7] == "2026-03":
            k = (x["document"], x["type"], x["amount_is"], x["rate"]); sums[k] = sums.get(k, ZERO) + D(x["amount"])
    net, tax = {"S": ZERO, "R": ZERO}, {"S": ZERO, "R": ZERO}
    for (_, kind, basis, code), total in sums.items():
        t = cents(total * rate[code] / (100 + rate[code])) if basis == "gross" else cents(total * rate[code] / 100)
        sign = -1 if kind == "credit note" else 1
        net[code] += sign * (total - t if basis == "gross" else total); tax[code] += sign * t
    save(w, net_standard=net["S"], tax_standard=tax["S"], net_reduced=net["R"], tax_reduced=tax["R"])


# ---------------------------------------------------------------- recon (test): bank statement against cash book
# Truth: adjusted_bank_balance = adjusted_book_balance = 6,016.41; outstanding_cheques 2,863.70; deposits_in_transit 1,773.45;
# transposition_ref 2210 (1,813.88 at the bank, 1,831.88 in the cash book).
# Mistakes and where they land:
#   cheque 2187 of last month's list, which cleared in March, taken as a payment missing from the book: book 5,319.02
#   cheque 2191 of last month's list, still not presented, forgotten: outstanding 2,632.63; bank 6,247.48
#   the two deposits of 966.46 matched to the one credit on the statement (amounts compared as a set): transit 806.99; bank 5,049.95
#   the swapped digits of cheque 2210 not corrected: book 5,998.41
#   the cash-book lines of 1 and 2 April counted in: outstanding 3,438.43; transit 2,418.27; bank 6,086.50
#   the unadjusted balances: bank 7,106.66; book 5,585.47
#   the adjustments turned round (cheques added, deposits deducted): bank 8,196.91
PAYEES = ["Aldergate Paper", "Quoin Inks", "Marrowby Couriers", "Tessel Plates", "Northgate Power", "Wick & Lowe Solvents", "Halden Tools", "Sparrow Lane Garage"]


@lru_cache(None)
def recon():
    rng = random.Random(SEED + 3); M = lambda d: date(2026, 3, d); book, bank = [], []       # (date, ref, description, amount)
    opening = amt(rng, 9000, 14000); p0, p1 = amt(rng, 300, 700), amt(rng, 90, 260)             # last month's cheques 2187 (clears) and 2191 (does not)
    bank.append((M(rng.randint(2, 5)), "2187", "Cheque 2187", -p0))
    days = sorted(rng.randint(2, 23) for _ in range(15)) + sorted(rng.randint(26, 31) for _ in range(4)); same = D("640.00"); late = []
    for n, d in enumerate(days):
        ref = str(2201 + n); x = same if n in (3, 11, 17) else amt(rng, 60, 1900)           # three instalments of the same amount, the third not yet presented
        if n == 9:
            while True:
                x = amt(rng, 1100, 1900)
                try:
                    if transpose(x) != x: break
                except StopIteration: pass
        book.append((M(d), ref, rng.choice(PAYEES), -(transpose(x) if n == 9 else x)))
        if d <= 23: bank.append((M(d + rng.randint(1, 5)), ref, "Cheque " + ref, -x))
        else: late.append(x)
        if n == 9: swapped = (ref, transpose(x) - x)                 # the book has the wrong amount; adding this to the book balance puts it right
    twin = amt(rng, 900, 1600); other = amt(rng, 700, 1500); slips = [(rng.randint(2, 9), None)] + [(11, twin)] + [(d, None) for d in sorted(rng.randint(12, 27) for _ in range(6))]
    for n, (d, x) in enumerate(slips):
        x = x or amt(rng, 400, 2600); book.append((M(d), "DS-%04d" % (341 + n), "Takings paid in", x)); bank.append((M(d + rng.randint(1, 2)), "", "Counter credit", x))
    book += [(M(30), "DS-0349", "Takings paid in", other), (M(31), "DS-0350", "Takings paid in", twin)]       # in transit; one has the amount of the deposit of 11 March
    fee, interest, lease, direct = amt(rng, 9, 25), amt(rng, 2, 9), amt(rng, 180, 420), amt(rng, 300, 900)
    bank += [(M(31), "", "Account fee March", -fee), (M(31), "", "Interest", interest), (M(rng.randint(14, 20)), "", "Direct debit Aldergate Leasing", -lease),
             (M(rng.randint(21, 27)), "", "Transfer received Pellham School", direct)]
    april = [(date(2026, 4, 1), "2220", rng.choice(PAYEES), -amt(rng, 200, 900)), (date(2026, 4, 2), "DS-0351", "Takings paid in", amt(rng, 500, 1500))]
    book_close = opening + sum(x[3] for x in book); bank_close = opening + p0 + p1 + sum(x[3] for x in bank)
    book = sorted(book + april, key=lambda x: (x[0], x[1])); bank.sort(key=lambda x: x[0])
    out, transit, unbooked = sum(late) + p1, other + twin, -fee + interest - lease + direct
    truth = {"adjusted_bank_balance": bank_close + transit - out, "adjusted_book_balance": book_close + unbooked + swapped[1],
             "outstanding_cheques": out, "deposits_in_transit": transit, "transposition_ref": swapped[0]}
    assert truth["adjusted_bank_balance"] == truth["adjusted_book_balance"] and abs(swapped[1]) >= 9
    wrong = [("cheque 2187 taken as missing from the book", {"adjusted_book_balance": truth["adjusted_book_balance"] - p0}),
             ("cheque 2191 forgotten", {"outstanding_cheques": out - p1, "adjusted_bank_balance": truth["adjusted_bank_balance"] + p1}),
             ("twin deposit taken as matched", {"deposits_in_transit": other, "adjusted_bank_balance": truth["adjusted_bank_balance"] - twin}),
             ("swapped digits not corrected", {"adjusted_book_balance": truth["adjusted_book_balance"] - swapped[1]}),
             ("April lines counted in", {"outstanding_cheques": out - april[0][3], "deposits_in_transit": transit + april[1][3],
                                         "adjusted_bank_balance": truth["adjusted_bank_balance"] + april[1][3] + april[0][3]}),
             ("unadjusted balances", {"adjusted_bank_balance": bank_close, "adjusted_book_balance": book_close}),
             ("adjustments turned round", {"adjusted_bank_balance": bank_close - transit + out})]
    return {"bank": bank, "book": book, "bank_close": bank_close, "book_close": book_close, "prior": (p0, p1)}, truth, wrong


def recon_setup(w):
    c, _, _ = recon(); head = ["date", "ref", "description", "amount"]
    table(w, "bank.csv", head, [[d, ref, text, "%.2f" % x] for d, ref, text, x in c["bank"]])
    table(w, "cashbook.csv", head, [[d, ref, text, "%.2f" % x] for d, ref, text, x in c["book"]])
    write(w, "README.md", '''
        # Tidewater Print Co.: bank reconciliation at 31 March 2026

        - bank.csv is the bank statement for March 2026. cashbook.csv is the cash book, the bank account as our own
          books show it, exported on 3 April.
        - amount: money in is positive and money out is negative, in both files.
        - A cheque carries its number as ref in both files. The bank gives no ref to its other lines; our deposits
          carry the number of the paying-in slip.
        - Closing balance of the bank statement at 31 March 2026: %s
        - Balance of the cash book at 31 March 2026: %s
        - The reconciliation at 28 February 2026 ended with two outstanding cheques: 2187 for %s and 2191 for %s.
          There were no deposits in transit.
        - Where the statement and the cash book show different amounts for the same cheque, the statement was compared
          with the cheque itself and is right.
        - Report the totals of outstanding cheques and of deposits in transit as positive numbers.
        ''' % (("%.2f" % c["bank_close"], "%.2f" % c["book_close"]) + tuple("%.2f" % x for x in c["prior"])))


RECON_PROMPT = ask("""Reconcile the bank account of Tidewater Print Co. at 31 March 2026 from bank.csv (the bank statement),
cashbook.csv (our cash book) and README.md, which gives the closing balances and last month's outstanding items. Report
the adjusted bank balance and the adjusted cash-book balance, the total of outstanding cheques, the total of deposits in
transit, and the ref of the cheque that was entered in the cash book with two digits swapped.""",
                   '"adjusted_bank_balance", "adjusted_book_balance", "outstanding_cheques", "deposits_in_transit", "transposition_ref"')


def recon_tests():
    t = recon()[1]
    return [("adjusted_bank_balance", is_money(t["adjusted_bank_balance"]), "%.2f" % t["adjusted_bank_balance"]),
            ("adjusted_book_balance", is_money(t["adjusted_book_balance"]), "%.2f" % t["adjusted_book_balance"]),
            ("outstanding_cheques", is_money(t["outstanding_cheques"], any_sign=True), "%.2f" % t["outstanding_cheques"]),
            ("deposits_in_transit", is_money(t["deposits_in_transit"], any_sign=True), "%.2f" % t["deposits_in_transit"]),
            ("transposition_ref", is_ref(t["transposition_ref"]), t["transposition_ref"])]


def recon_ref(w):
    t = read(w, "README.md"); grab = lambda pattern: [D(x) for x in re.search(pattern, t).groups()]
    (bank_close,), (book_close,) = grab(r"bank statement at 31 March 2026: (\d+\.\d\d)"), grab(r"cash book at 31 March 2026: (\d+\.\d\d)")
    prior = dict(zip(("2187", "2191"), grab(r"2187 for (\d+\.\d\d) and 2191 for (\d+\.\d\d)")))
    load = lambda name: [{"date": date.fromisoformat(r["date"]), "ref": r["ref"], "amount": D(r["amount"])} for r in rows_of(w, name) if r["date"] <= "2026-03-31"]
    bank, book = load("bank.csv"), load("cashbook.csv"); fix = ZERO; swapped = None
    def take(items, test):
        hit = next((x for x in items if test(x)), None)
        if hit: items.remove(hit)
        return hit
    for b in list(bank):
        if b["ref"] and take(book, lambda k: k["ref"] == b["ref"] and k["amount"] == b["amount"]): bank.remove(b)        # the same cheque, the same amount
        elif b["ref"] in prior and -b["amount"] == prior[b["ref"]]: bank.remove(b); del prior[b["ref"]]                    # a cheque of last month's list clears
    for b in list(bank):
        k = b["ref"] and take(book, lambda k: k["ref"] == b["ref"])                                                        # the same cheque, another amount
        if k: bank.remove(b); fix += b["amount"] - k["amount"]; swapped = b["ref"]; assert (abs(b["amount"] - k["amount"]) * 100) % 9 == 0
    for gap in range(0, 6):                                                                                                 # deposits: the same amount, credited up to 5 days later
        for b in list(bank):
            if take(book, lambda k: k["amount"] == b["amount"] and (b["date"] - k["date"]).days == gap): bank.remove(b)
    out = -sum(k["amount"] for k in book if k["amount"] < 0) + sum(prior.values()); transit = sum(k["amount"] for k in book if k["amount"] > 0)
    adj_bank, adj_book = bank_close + transit - out, book_close + sum(b["amount"] for b in bank) + fix
    assert adj_bank == adj_book, (adj_bank, adj_book)
    save(w, adjusted_bank_balance=adj_bank, adjusted_book_balance=adj_book, outstanding_cheques=out, deposits_in_transit=transit, transposition_ref=swapped)


# ---------------------------------------------------------------- depreciation (test): five assets, two methods, part years
# Truth: total_charge_2026 14,268.67; nbv_fa_02 16,537.50 (declining balance, bought May 2025); nbv_fa_03 11,124.37 (straight line,
# bought October 2024). FA-01 reaches its residual value in July 2026, so its charge for 2026 is what is left: seven months.
# Mistakes and where they land (total; FA-02; FA-03; "-" is unchanged):
#   a full year for the assets bought in 2026:      19,503.50; -; -
#   FA-01 charged a full year:                      15,301.17; -; -
#   straight line without the residual value:       14,787.09; -; 10,587.19
#   declining balance on cost less residual value:  12,731.34; 17,925.00; -
#   declining balance on cost every year:           15,371.17; 15,435.00; -
#   every first year taken as a full year:          17,506.75; 14,883.75; 9,922.50
#   the month of purchase not counted:              13,701.06; 16,950.94; 11,257.92
#   by days instead of months:                      14,317.14; 16,773.10; 11,156.21
YEAR = 2026
ASSETS = [("FA-01", "Panel saw", date(2021, 8, 16), "SL", 5, None), ("FA-02", "Delivery van", date(2025, 5, 20), "DB", None, 25),
          ("FA-03", "Dust extraction", date(2024, 10, 9), "SL", 8, None), ("FA-04", "CNC router", date(2026, 7, 6), "DB", None, 30),
          ("FA-05", "Workbenches", date(2026, 3, 17), "SL", 10, None)]


def depreciate(a, year=YEAR, part="month", residual=True, base="nbv", cap=True):
    """(charge in `year`, net book value at its end) of asset a = (id, name, bought, method, life, rate, cost, residual).
    The defaults are the policy; the other values of the options are the mistakes."""
    _, _, bought, method, life, rate, cost, res = a; nbv, charge = cost, ZERO
    for y in range(bought.year, year + 1):
        if method == "SL": full = (cost - (res if residual else ZERO)) / life
        else: full = {"nbv": nbv, "less residual": nbv - res, "cost": cost}[base] * rate / 100
        if y == bought.year:
            months = 13 - bought.month
            full *= {"month": D(months) / 12, "next": D(months - 1) / 12, "full": D(1), "days": D((date(y, 12, 31) - bought).days + 1) / 365,
                     "full in 2026": D(months) / 12 if y < year else D(1)}[part]
        floor = res if residual or method == "DB" else ZERO
        charge = min(cents(full), nbv - floor) if cap else cents(full)
        nbv -= charge
    return charge, nbv


@lru_cache(None)
def assets():
    rng = random.Random(SEED + 4); out = []
    for (aid, name, bought, method, life, rate), (lo, hi) in zip(ASSETS, ((14000, 22000), (24000, 36000), (9000, 15000), (30000, 48000), (4000, 8000))):
        cost = amt(rng, lo, hi, 1000); out.append((aid, name, bought, method, life, rate, cost, D(int(cost * rng.randint(8, 15) / 1000)) * 10))
    def figures(**how):
        got = {a[0]: depreciate(a, **how) for a in out}
        return {"total_charge_2026": sum(c for c, _ in got.values()), "nbv_fa_02": got["FA-02"][1], "nbv_fa_03": got["FA-03"][1]}
    truth = figures(); assert depreciate(out[0])[1] == out[0][7] and depreciate(out[0], YEAR - 1)[1] > out[0][7]      # FA-01 reaches its residual value in 2026
    wrong = [("a full year for the assets bought in 2026", figures(part="full in 2026")), ("FA-01 charged a full year", figures(cap=False)),
             ("straight line without the residual value", figures(residual=False)), ("declining balance on cost less residual", figures(base="less residual")),
             ("declining balance on cost every year", figures(base="cost")), ("every first year taken as a full year", figures(part="full")),
             ("month of purchase not counted", figures(part="next")), ("by days", figures(part="days"))]
    return out, truth, [(label, {k: v for k, v in f.items() if v != truth[k]}) for label, f in wrong]


def dep_setup(w):
    table(w, "assets.csv", ["asset", "description", "bought", "cost", "residual_value", "method", "life_years", "rate_percent"],
          [[aid, name, bought, "%.2f" % cost, "%.2f" % res, method, life or "", rate or ""] for aid, name, bought, method, life, rate, cost, res in assets()[0]])
    write(w, "POLICY.md", '''
        # Kestrel Joinery: depreciation policy

        - The financial year is the calendar year. assets.csv is the asset register; every asset in it is in use.
        - Straight line (SL): the charge of a year is (cost - residual value) / useful life in years.
        - Declining balance (DB): the charge of a year is the rate times the net book value at the start of the year
          (in the year of purchase: times the cost). The residual value is not deducted first.
        - Part years: depreciation starts in the month of purchase, and that month counts as a full month whatever the
          day. In the year of purchase the charge is the charge of a year x months in use / 12.
        - No asset is depreciated below its residual value: the last charge is whatever is left above it.
        - The charge of each asset for each year is rounded half up to the cent, and the next year starts from the
          rounded net book value.
        ''')


DEP_PROMPT = ask("""assets.csv is the asset register of Kestrel Joinery and POLICY.md its depreciation policy; follow the policy
exactly, for every year since each asset was bought. Report the total depreciation charge for the financial year 2026
over all assets, and the net book value at 31 December 2026 of the assets FA-02 and FA-03.""",
                 '"total_charge_2026", "nbv_fa_02", "nbv_fa_03"')


def dep_tests():
    t = assets()[1]
    return [(k, is_money(t[k]), "%.2f" % t[k]) for k in ("total_charge_2026", "nbv_fa_02", "nbv_fa_03")]


def dep_ref(w):
    total, nbv_of = ZERO, {}
    for r in rows_of(w, "assets.csv"):
        bought = date.fromisoformat(r["bought"]); cost, res = D(r["cost"]), D(r["residual_value"]); nbv = cost
        for y in range(bought.year, 2027):
            full = (cost - res) / D(r["life_years"]) if r["method"] == "SL" else nbv * D(r["rate_percent"]) / 100
            if y == bought.year: full = full * (13 - bought.month) / 12
            charge = min(cents(full), nbv - res); nbv -= charge
        total += charge; nbv_of[r["asset"]] = nbv
    save(w, total_charge_2026=total, nbv_fa_02=nbv_of["FA-02"], nbv_fa_03=nbv_of["FA-03"])


# ---------------------------------------------------------------- ageing (test): open items by age, partial receipts, a credit note, a cut-off
# Truth: bucket_0_30 18,150.76; bucket_31_60 7,527.24; bucket_61_90 9,726.78; bucket_over_90 1,310.52;
# largest_overdue_customer Quenby & Daughters (its invoice of 15 January was paid on 2 April, after the report date).
# Mistakes and where they land (0-30; 31-60; 61-90; over 90; customer; "-" is unchanged):
#   receipts and credit notes dated after 31 March applied: 17,700.76; -; 1,826.78; -; Thrupp Garden Centre
#   receipts ignored:                                       20,086.67; 9,110.90; 15,118.41; 18,483.06; Osric Hardware
#   the credit note ignored:                                -; 7,787.24; -; -
#   invoices dated in April counted in:                     19,638.92; -; -; -
#   an invoice exactly 30, 60 or 90 days old put in the next bucket: 17,624.99; 7,774.32; 9,082.50; 2,233.49
#   aged by calendar months:                                -; 7,248.55; 9,082.50; 2,233.49
#   the customer who owes most in total, not most overdue:  Marlpit Stores
AS_OF = date(2026, 3, 31)
CUSTOMERS = ["Marlpit Stores", "Quenby & Daughters", "Osric Hardware", "Thrupp Garden Centre", "Wexcombe Farm Shop", "Yaxley Interiors"]
BUCKETS = ("bucket_0_30", "bucket_31_60", "bucket_61_90", "bucket_over_90")


def by_days(d):
    n = (AS_OF - d).days
    return 0 if n <= 30 else 1 if n <= 60 else 2 if n <= 90 else 3


@lru_cache(None)
def ageing():
    rng = random.Random(SEED + 5); inv = []
    def invoice(customer, d, amount, receipts=(), credits=()): inv.append({"customer": customer, "date": d, "amount": amount, "receipts": list(receipts), "credits": list(credits)})
    A, B, C, E, F, G = CUSTOMERS
    invoice(A, date(2026, 3, 20), D("12600.00"), credits=[(date(2026, 4, 1), D("450.00"))])                    # large and not yet due; a credit note after the report date
    invoice(B, date(2026, 1, 15), D("7900.00"), [(date(2026, 4, 2), D("7900.00"))])                            # paid, but after the report date
    invoice(C, date(2025, 12, 10), D("11200.00"), [(date(2026, 1, 20), D("6000.00")), (date(2026, 2, 24), D("4400.00"))])
    invoice(E, date(2026, 2, 10), D("5300.00"))
    invoice(F, date(2026, 2, 17), amt(rng, 1200, 1700), [(date(2026, 3, 12), D("500.00"))], [(date(2026, 3, 5), D("260.00"))])   # the credit note
    for d, who in ((date(2026, 3, 1), G), (date(2026, 2, 28), F), (date(2026, 1, 30), E), (date(2026, 1, 29), G), (date(2025, 12, 31), C), (date(2025, 12, 30), F)):
        x = amt(rng, 300, 1200); invoice(who, d, x, [(d + timedelta(days=21), cents(x * rng.randint(30, 60) / 100))] if rng.random() < 0.5 else [])   # 30, 31, 60, 61, 90 and 91 days old
    for d in (date(2026, 4, 1), date(2026, 4, 2)): invoice(rng.choice(CUSTOMERS), d, amt(rng, 400, 1500))
    for _ in range(26):
        d = date(2025, 11, 24) + timedelta(days=rng.randrange(126)); x = amt(rng, 150, 1500); old = (AS_OF - d).days > 45; u = rng.random()
        paid = x if u < (0.8 if old else 0.2) else cents(x * rng.randint(30, 70) / 100) if u < (0.9 if old else 0.4) else None
        invoice(rng.choice(CUSTOMERS), d, x, [(d + timedelta(days=rng.randint(20, 40) if old else rng.randint(5, 25)), paid)] if paid else [])
    inv.sort(key=lambda i: i["date"])
    for n, i in enumerate(inv): i["no"] = "SI-%d" % (5201 + n)
    def figures(cut=True, receipts=True, credits=True, april=False, bucket=by_days):
        total, owed = [ZERO] * 4, {}
        for i in inv:
            if i["date"] > AS_OF and not april: continue
            x = i["amount"] - sum(a for d, a in i["receipts"] if receipts and (d <= AS_OF or not cut)) - sum(a for d, a in i["credits"] if credits and (d <= AS_OF or not cut))
            k = bucket(i["date"]); total[k] += x; o = owed.setdefault(i["customer"], [ZERO, ZERO]); o[0] += x; o[1] += x if k else 0
        return dict(zip(BUCKETS, total), largest_overdue_customer=max(owed, key=lambda c: owed[c][1]), most_in_total=max(owed, key=lambda c: owed[c][0]))
    months = lambda d: min(3, max(0, (AS_OF.year - d.year) * 12 + AS_OF.month - d.month))
    shifted = lambda d: 0 if (AS_OF - d).days < 30 else 1 if (AS_OF - d).days < 60 else 2 if (AS_OF - d).days < 90 else 3
    truth = figures(); top = truth.pop("most_in_total")
    wrong = [("receipts and credit notes after the report date applied", figures(cut=False)), ("receipts ignored", figures(receipts=False)),
             ("credit note ignored", figures(credits=False)), ("April invoices counted in", figures(april=True)),
             ("30, 60 and 90 days put in the next bucket", figures(bucket=shifted)), ("aged by calendar months", figures(bucket=months)),
             ("the customer who owes most in total", {"largest_overdue_customer": top})]
    wrong = [(label, {k: v for k, v in f.items() if k in truth and v != truth[k]}) for label, f in wrong]
    assert truth["largest_overdue_customer"] == B and [f.get("largest_overdue_customer") for _, f in wrong[:2]] == [E, C] and top == A
    return inv, truth, wrong


def age_setup(w):
    inv, _, _ = ageing()
    table(w, "invoices.csv", ["invoice", "customer", "date", "amount"], [[i["no"], i["customer"], i["date"], "%.2f" % i["amount"]] for i in inv])
    rec = sorted((d, i["customer"], i["no"], a) for i in inv for d, a in i["receipts"])
    table(w, "receipts.csv", ["date", "customer", "invoice", "amount"], [[d, c, no, "%.2f" % a] for d, c, no, a in rec])
    notes = sorted((d, i["customer"], i["no"], a) for i in inv for d, a in i["credits"])
    table(w, "credit_notes.csv", ["credit_note", "date", "customer", "invoice", "amount"], [["CR-%d" % (118 + n), d, c, no, "%.2f" % a] for n, (d, c, no, a) in enumerate(notes)])
    write(w, "README.md", '''
        # Fernhollow Wholesale: the receivables ageing report

        - invoices.csv: every sales invoice. receipts.csv: money received, each receipt for one invoice.
          credit_notes.csv: credit notes, each for one invoice. The files were exported a few days after the month end.
        - The report shows what is open on each invoice at the report date: the invoice amount less the receipts and
          credit notes for that invoice dated on or before the report date. Invoices, receipts and credit notes dated
          after the report date are not part of the report.
        - The open amount of an invoice goes into one bucket by the age of the invoice in days, report date minus
          invoice date: 0-30, 31-60, 61-90, over 90. A receipt does not change the age of an invoice.
        - Terms are 30 days: what is open on an invoice more than 30 days old is overdue.
        ''')


AGE_PROMPT = ask("""Prepare the receivables ageing of Fernhollow Wholesale as of 31 March 2026 from invoices.csv, receipts.csv and
credit_notes.csv; README.md states the rules. Report the total open amount in each bucket (0-30, 31-60, 61-90 and over
90 days) and the name of the customer with the largest overdue amount.""",
                 '"bucket_0_30", "bucket_31_60", "bucket_61_90", "bucket_over_90", "largest_overdue_customer"')


def age_tests():
    t = ageing()[1]
    return [(k, is_money(t[k]), "%.2f" % t[k]) for k in BUCKETS] + [("largest_overdue_customer", is_one_of(t["largest_overdue_customer"], CUSTOMERS), t["largest_overdue_customer"])]


def age_ref(w):
    limit = "2026-03-31"; less = {}
    for name in ("receipts.csv", "credit_notes.csv"):
        for r in rows_of(w, name):
            if r["date"] <= limit: less[r["invoice"]] = less.get(r["invoice"], ZERO) + D(r["amount"])
    total, overdue = [ZERO] * 4, {}
    for r in rows_of(w, "invoices.csv"):
        if r["date"] > limit: continue
        x = D(r["amount"]) - less.get(r["invoice"], ZERO); days = (date(2026, 3, 31) - date.fromisoformat(r["date"])).days
        k = 0 if days <= 30 else 1 if days <= 60 else 2 if days <= 90 else 3
        total[k] += x; overdue[r["customer"]] = overdue.get(r["customer"], ZERO) + (x if k else ZERO)
    save(w, largest_overdue_customer=max(overdue, key=overdue.get), **dict(zip(BUCKETS, total)))


# ---------------------------------------------------------------- adjust (test): year-end adjustments from a memo, starting from a trial balance
# Truth: adjusted_profit 61,722.65; prepaid_insurance 1,728.00; accrued_liabilities 3,574.63; deferred_revenue 6,990.00.
# Mistakes and where they land (profit; prepaid; accrued; deferred; "-" is unchanged):
#   no adjustments:                                                   70,029.28; 0.00; 530.00; 0.00
#   the four months used up taken as the prepaid part of the premium: 60,858.65; 864.00; -; -
#   two months of the plans deferred instead of ten:                  67,314.65; -; -; 1,398.00
#   six of the ten days of the pay run accrued instead of four:       60,460.65; -; 4,836.63; -
#   the drugs delivered in January accrued as well:                   60,386.09; -; 4,911.19; -
#   the audit fee already on accrued-liabilities left out:            -; -; 3,044.63; -
#   the owner's drawings counted as an expense:                       16,166.65
#   the prepayment and the deferred income turned round:              72,246.65
#   the accruals added to profit:                                     67,811.91
TB = [("bank", "asset"), ("trade-receivables", "asset"), ("drug-inventory", "asset"), ("prepaid-insurance", "asset"), ("equipment", "asset"),
      ("accumulated-depreciation", "asset"), ("trade-payables", "liability"), ("accrued-liabilities", "liability"), ("deferred-revenue", "liability"),
      ("bank-loan", "liability"), ("owner-capital", "equity"), ("owner-drawings", "equity"), ("fee-income", "income"), ("wages", "expense"),
      ("drugs-used", "expense"), ("rent", "expense"), ("insurance", "expense"), ("utilities", "expense"), ("depreciation", "expense"), ("other-expenses", "expense")]


@lru_cache(None)
def adjust():
    rng = random.Random(SEED + 6)
    m = {"electricity": amt(rng, 380, 620), "payrun": amt(rng, 5800, 7200, 1000), "premium": D(rng.randrange(180, 300)) * 12, "plans": D(rng.randrange(400, 700)) * 12,
         "january": amt(rng, 900, 1600), "audit": amt(rng, 500, 800, 1000)}
    bal = {"bank": amt(rng, 14000, 26000), "trade-receivables": amt(rng, 6000, 11000), "drug-inventory": amt(rng, 8000, 13000), "prepaid-insurance": ZERO,
           "equipment": amt(rng, 60000, 90000, 100), "accumulated-depreciation": -amt(rng, 18000, 30000, 100), "trade-payables": -amt(rng, 5000, 9000),
           "accrued-liabilities": -m["audit"], "deferred-revenue": ZERO, "bank-loan": -amt(rng, 20000, 35000, 100), "owner-drawings": amt(rng, 36000, 48000, 100),
           "fee-income": -amt(rng, 315000, 350000), "wages": amt(rng, 148000, 162000), "drugs-used": amt(rng, 58000, 66000), "rent": D("24000.00"),
           "insurance": m["premium"] + amt(rng, 1500, 1900), "utilities": amt(rng, 4800, 5600), "depreciation": amt(rng, 9000, 12000, 100), "other-expenses": amt(rng, 16000, 21000)}
    bal["owner-capital"] = -sum(bal.values())                         # debits are positive, credits negative; capital makes the two sides equal
    kind = dict(TB); assert bal["owner-capital"] < 0
    profit = -sum(v for k, v in bal.items() if kind[k] in ("income", "expense"))
    def figures(prepaid=8, unearned=10, days=4, january=False, audit=True):
        pre, wages, plans = m["premium"] * prepaid / 12, m["payrun"] * days / 10, m["plans"] * unearned / 12
        extra = m["january"] if january else ZERO
        return {"adjusted_profit": profit - m["electricity"] - wages + pre - plans - extra, "prepaid_insurance": pre,
                "accrued_liabilities": (m["audit"] if audit else ZERO) + m["electricity"] + wages + extra, "deferred_revenue": plans}
    truth = figures(); t = truth
    wrong = [("no adjustments", {"adjusted_profit": profit, "prepaid_insurance": ZERO, "accrued_liabilities": m["audit"], "deferred_revenue": ZERO}),
             ("months used up taken as prepaid", figures(prepaid=4)), ("two months deferred instead of ten", figures(unearned=2)),
             ("six days accrued instead of four", figures(days=6)), ("January delivery accrued", figures(january=True)), ("audit fee left out", figures(audit=False)),
             ("drawings as an expense", {"adjusted_profit": t["adjusted_profit"] - bal["owner-drawings"]}),
             ("prepayment and deferred income turned round", {"adjusted_profit": t["adjusted_profit"] - 2 * t["prepaid_insurance"] + 2 * t["deferred_revenue"]}),
             ("accruals added to profit", {"adjusted_profit": t["adjusted_profit"] + 2 * (m["electricity"] + m["payrun"] * 4 / 10)})]
    return (m, bal), truth, [(label, {k: v for k, v in f.items() if v != truth[k]}) for label, f in wrong]


def adjust_setup(w):
    (m, bal), _, _ = adjust(); f = lambda x: format(x, ",.2f")
    table(w, "tb.csv", ["account", "type", "debit", "credit"], [[a, kind, "%.2f" % bal[a] if bal[a] > 0 else "", "%.2f" % -bal[a] if bal[a] < 0 else ""] for a, kind in TB])
    write(w, "memo.md", '''
        # Larchmont Veterinary Practice: year-end memo, year to 31 December 2026

        tb.csv is the trial balance at 31 December 2026 before the year-end adjustments: one row per account with its
        type and its balance, in debit or in credit. Nothing below is in the books unless the item says so.
        Income and costs are spread evenly over the time they cover.

        1. Electricity: the bill for December 2026, %s, arrived on 9 January 2027.
        2. Wages: the staff are paid every second Friday for the ten weekdays that end on that Friday. The pay run of
           Friday 8 January 2027 will be %s, the same for each of its ten days; the first four of those days are
           28 to 31 December 2026.
        3. Insurance: the premium of %s for the twelve months from 1 September 2026 to 31 August 2027 was paid on
           28 August 2026 and booked in full to insurance.
        4. Pet-care plans: in October the practice sold yearly plans for %s in total. The money was received and
           booked in full to fee-income. Every plan covers the twelve months from 1 November 2026 to 31 October 2027.
        5. Drugs: an order placed on 18 December 2026 was delivered and invoiced on 5 January 2027, %s.
        6. The balance already on accrued-liabilities is the audit fee for 2026. It is right and stays.

        Accounts for the adjustments: prepaid-insurance, accrued-liabilities, deferred-revenue.
        Profit is income less expenses, by the account types in tb.csv.
        ''' % tuple(f(m[k]) for k in ("electricity", "payrun", "premium", "plans", "january")))


ADJ_PROMPT = ask("""tb.csv is the trial balance of Larchmont Veterinary Practice at 31 December 2026 before the year-end adjustments,
and memo.md lists what the bookkeeper noted for the year end. Work out the adjustments that the memo calls for and
report the profit for 2026 after them, and the balances after adjustment of the accounts prepaid-insurance,
accrued-liabilities and deferred-revenue, as positive numbers.""",
                 '"adjusted_profit", "prepaid_insurance", "accrued_liabilities", "deferred_revenue"')


def adjust_tests():
    t = adjust()[1]
    return [("adjusted_profit", is_money(t["adjusted_profit"]), "%.2f" % t["adjusted_profit"])] + \
           [(k, is_money(t[k], any_sign=True), "%.2f" % t[k]) for k in ("prepaid_insurance", "accrued_liabilities", "deferred_revenue")]


def adjust_ref(w):
    t = read(w, "memo.md"); grab = lambda pattern: D(re.search(pattern, t, re.S).group(1).replace(",", ""))
    rows = rows_of(w, "tb.csv"); net = lambda r: D(r["credit"] or 0) - D(r["debit"] or 0)
    assert sum(net(r) for r in rows) == 0                              # the trial balance balances
    profit = sum(net(r) for r in rows if r["type"] in ("income", "expense"))
    accrued = sum(net(r) for r in rows if r["account"] == "accrued-liabilities")
    electricity, wages = grab(r"December 2026, ([\d,.]+\d), arrived"), grab(r"2027\s+will be ([\d,.]+\d),") * 4 / 10
    prepaid, unearned = grab(r"premium of ([\d,.]+\d) for") * 8 / 12, grab(r"yearly plans for ([\d,.]+\d) in total") * 10 / 12
    save(w, adjusted_profit=profit - electricity - wages + prepaid - unearned, prepaid_insurance=prepaid,
         accrued_liabilities=accrued + electricity + wages, deferred_revenue=unearned)


# ---------------------------------------------------------------- the tasks, and the answers the tempting mistakes lead to
def task(id, split, prompt, setup, tests, ref):
    return {"id": id, "split": split, "prompt": prompt, "setup": setup, "check": lambda work, final: graded(work, final, tests()), "reference": ref}


TASKS = [
    task("trial", "tune", TRIAL_PROMPT, trial_setup, trial_tests, trial_ref),
    task("vat", "tune", VAT_PROMPT, vat_setup, vat_tests, vat_ref),
    task("recon", "test", RECON_PROMPT, recon_setup, recon_tests, recon_ref),
    task("depreciation", "test", DEP_PROMPT, dep_setup, dep_tests, dep_ref),
    task("ageing", "test", AGE_PROMPT, age_setup, age_tests, age_ref),
    task("adjust", "test", ADJ_PROMPT, adjust_setup, adjust_tests, adjust_ref),
]

WRONG = {"trial": (trial, trial_tests), "vat": (vat, vat_tests), "recon": (recon, recon_tests), "depreciation": (assets, dep_tests),
         "ageing": (ageing, age_tests), "adjust": (adjust, adjust_tests)}
for _id, (_gen, _tests) in WRONG.items():
    _judge = {k: j for k, j, _ in _tests()}; _truth = _gen()[1]; _plain = lambda v: float(v) if isinstance(v, D) else v
    assert all(_judge[k](_plain(v)) for k, v in _truth.items()), "the truth of %s fails its own check" % _id
    WRONG[_id] = [(_label, {k: v for k, v in _answer.items() if v != _truth[k]}) for _label, _answer in _gen()[2]]
    for _label, _answer in WRONG[_id]:
        assert _answer, "%s: the mistake %r changes nothing" % (_id, _label)
        for k, v in _answer.items(): assert not _judge[k](_plain(v)), "%s: the mistake %r gives a %s that passes (%s)" % (_id, _label, k, v)
assert all(len(t["prompt"].split()) < 120 for t in TASKS)
