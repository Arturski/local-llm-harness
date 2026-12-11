"""Financial analysis: six questions answered from annual-report excerpts of fictional companies (filings/ in the task folder).
The filings are generated from a few base numbers per company, so the statements tie out and the check computes the true
answer, and the tempting wrong ones, from the same numbers. Each answer is judged on its value, the files it cites and the
fiscal periods it cites. The reference solutions read the filing text, so the selftest also proves that the text carries
the numbers. Standard library only; nothing is run in the sandbox."""
import json, os, random, re
from common import write, read, result, answer_json, numbers

PROFILE = "finance"

K = {"thousands": 1e3, "millions": 1e6}
CCY = {"EUR": "euros", "USD": "US dollars"}
TAX = 0.25
TAIL = ('Write `answer.json` in this folder as {"value": <number or "cannot be determined">, "unit": "<percent | ratio | millions EUR | ...>", '
        '"sources": ["<file>: <statement or note>, <period>", ...]}.')


# ---------------------------------------------------------------- the companies and their numbers
def co(name, ticker, fye, unit, cur, last, n, seed, rev, **kw):
    """Base numbers of one fictional company. fye is (day, month name, month number); rev is the revenue of the year before the
    first generated one, in the reporting unit; the other levers are shares of revenue unless their use in build() says otherwise.
    yr {year: {lever: value}} overrides levers for single years; adj {year: share of revenue} is revenue that was booked too early
    and is taken out again when the year is restated; acq {year: amount} are acquisitions paid in cash."""
    c = dict(name=name, ticker=ticker, fye=fye, unit=unit, cur=cur, last=last, n=n, seed=seed, rev=rev, g=.07, cogs=.63, sga=.18, rnd=.04,
             corp=.02, capex=.06, dep=.11, debt=.30, st=.05, borrow=.01, payout=.45, bb=0.0, pe=14, shares=50.0, yr={}, adj={}, acq={},
             segs=(("Industrial", .50, .45), ("Consumer", .30, .40), ("Services",)))
    c.update(kw); c["slug"] = name.split()[0].lower()
    return c


def build(c, restated=True):
    """The statements of the years last-n+1 .. last as {year: {line: amount}}, rolled forward from an opening balance sheet.
    Amounts are whole numbers in the reporting unit, share counts are in millions. With restated=False the adj revenue stays in
    (the figures as first reported); the correction touches revenue, contract assets, tax and equity but never cash."""
    r = random.Random(c["seed"]); j = lambda w: 1 + r.uniform(-w, w); adj = c["adj"] if restated else {}
    R = c["rev"]; debt = round(R * c["debt"])
    b = dict(cash=round(R * .09), rec=round(R * .16), inv=round(R * .11), ppe=round(R * .46), intang=round(R * .15), pay=round(R * .09),
             oth=round(R * .08), st=round(R * c["st"]), cp=round(debt * .12), lt=debt - round(debt * .12))
    b["eq"] = b["cash"] + b["rec"] + b["inv"] + b["ppe"] + b["intang"] - b["pay"] - b["oth"] - b["st"] - b["cp"] - b["lt"]
    cap, sh, ni_rep, cum_d, cum_t, Y = round(b["eq"] * .35), c["shares"], round(R * .06), 0, 0, {}
    for y in range(c["last"] - c["n"] + 1, c["last"] + 1):
        p = dict(c, **c["yr"].get(y, {}))
        R = round(R * (1 + p["g"] * j(.4)))
        d = round(R * adj.get(y, 0)); t = round(d * TAX); cum_d += d; cum_t += t
        cogs, sga, rnd = round(R * p["cogs"] * j(.012)), round(R * p["sga"] * j(.02)), round(R * p["rnd"] * j(.03))
        dep, amo = round(b["ppe"] * p["dep"]), round(b["intang"] * .07)       # inside the cost lines; shown only in the cash flow
        op = R - d - cogs - sga - rnd; intr = round((b["st"] + b["cp"] + b["lt"]) * .046)
        tax = round((op + d - intr) * TAX) - t; ni = op - intr - tax
        capex, acq = round(R * p["capex"] * j(.12)), c["acq"].get(y, 0)
        debt = b["cp"] + b["lt"] + round(R * p["borrow"] * j(.3))
        n = dict(rec=round(R * .16 * j(.05)) - cum_d, inv=round(cogs * .19 * j(.05)), pay=round(cogs * .15 * j(.05)),
                 oth=round(R * .08 * j(.04)) - cum_t, ppe=b["ppe"] + capex - dep, intang=b["intang"] + acq - amo,
                 st=round(R * p["st"] * j(.15)), cp=round(debt * .12))
        n["lt"] = debt - n["cp"]
        div, bb = round(ni_rep * p["payout"]), round(R * p["bb"]); ni_rep = ni + d - t      # dividends and buy-backs follow the reported profit
        bought = round(bb * sh / (p["pe"] * ni_rep), 1)                 # bought back at pe times earnings per share
        v = dict(n, R=R, rev=R - d, cogs=cogs, gross=R - d - cogs, sga=sga, rnd=rnd, op=op, intr=intr, pre=op - intr, tax=tax, ni=ni,
                 dep=dep, amo=amo, d_rec=b["rec"] - n["rec"], d_inv=b["inv"] - n["inv"], d_pay=n["pay"] - b["pay"], d_oth=n["oth"] - b["oth"],
                 capex=capex, acq=acq, proceeds=n["st"] + debt - b["lt"], repay=b["st"] + b["cp"], div=div, bb=bb, tax_paid=tax + t,
                 cash0=b["cash"], ppe0=b["ppe"], intang0=b["intang"], cap=cap, sh0=sh, bought=bought, sh=round(sh - bought, 1),
                 div_next=round(ni_rep * p["payout"]), corp=round(R * p["corp"]), adj_ebitda=op + dep + amo + round(R * .012))
        v["cfo"] = ni + dep + amo + v["d_rec"] + v["d_inv"] + v["d_pay"] + v["d_oth"]
        v["cfi"] = -capex - acq; v["cff"] = v["proceeds"] - v["repay"] - div - bb; v["dcash"] = v["cfo"] + v["cfi"] + v["cff"]
        v["cash"] = b["cash"] + v["dcash"]; v["eq"] = b["eq"] + ni - div - bb; v["re"] = v["eq"] - cap
        v["ca"] = v["cash"] + v["rec"] + v["inv"]; v["nca"] = v["ppe"] + v["intang"]; v["ta"] = v["ca"] + v["nca"]
        v["oth_c"] = round(v["oth"] * .6); v["oth_n"] = v["oth"] - v["oth_c"]
        v["cl"] = v["pay"] + v["st"] + v["cp"] + v["oth_c"]; v["ncl"] = v["lt"] + v["oth_n"]; v["tl"] = v["cl"] + v["ncl"]
        v["borrowings"] = v["st"] + v["cp"] + v["lt"]; v["wavg"] = round((sh + v["sh"]) / 2, 2); v["dil"] = round(v["wavg"] * 1.015, 2)
        v["eps"] = ni * K[c["unit"]] / (v["wavg"] * 1e6)
        left_r, left_p, v["seg"] = v["rev"], op + v["corp"], []
        for name, rs, ps in c["segs"][:-1]:
            sr, sp = round(v["rev"] * rs * j(.03)), round((op + v["corp"]) * ps * j(.03))
            v["seg"].append((name, sr, sp)); left_r -= sr; left_p -= sp
        v["seg"].append((c["segs"][-1][0], left_r, left_p))
        assert v["ta"] == v["tl"] + v["eq"] and min(v["cash"], op, ni, v["re"], v["proceeds"], left_p) > 0, (c["name"], y)
        Y[y] = v; b = v; sh = v["sh"]
    return Y


# ---------------------------------------------------------------- the filing text
def fmt(x):
    if isinstance(x, str): return x
    return "-" if x == 0 else "(%s)" % format(-x, ",") if x < 0 else format(x, ",")


def table(head, rows):
    return (["| " + " | ".join(head) + " |", "|" + "|".join(["---"] + ["---:"] * (len(head) - 1)) + "|"]
            + ["| " + " | ".join(fmt(x) for x in row) + " |" for row in rows] + [""])


INCOME = [("Revenue", "rev"), ("Cost of sales", "-cogs"), ("**Gross profit**", "gross"), ("Selling, general and administrative expenses", "-sga"),
          ("Research and development expenses", "-rnd"), ("**Operating income**", "op"), ("Finance costs, net", "-intr"),
          ("**Profit before tax**", "pre"), ("Income tax expense", "-tax"), ("**Net income**", "ni")]
ASSETS = [("Cash and cash equivalents", "cash"), ("Trade receivables and contract assets", "rec"), ("Inventories", "inv"),
          ("**Total current assets**", "ca"), ("Property, plant and equipment", "ppe"), ("Goodwill and intangible assets", "intang"),
          ("**Total non-current assets**", "nca"), ("**Total assets**", "ta")]
LIABS = [("Trade payables", "pay"), ("Short-term borrowings", "st"), ("Current portion of long-term debt", "cp"),
         ("Accrued and other current liabilities", "oth_c"), ("**Total current liabilities**", "cl"), ("Long-term debt", "lt"),
         ("Provisions and deferred tax", "oth_n"), ("**Total non-current liabilities**", "ncl"), ("**Total liabilities**", "tl"),
         ("Share capital and share premium", "cap"), ("Retained earnings", "re"), ("**Total equity**", "eq")]
CASH = [("Net income", "ni"), ("Depreciation of property, plant and equipment", "dep"), ("Amortisation of intangible assets", "amo"),
        ("(Increase)/decrease in trade receivables and contract assets", "d_rec"), ("(Increase)/decrease in inventories", "d_inv"),
        ("Increase/(decrease) in trade payables", "d_pay"), ("Increase/(decrease) in other liabilities", "d_oth"),
        ("**Net cash from operating activities**", "cfo"), ("Purchase of property, plant and equipment", "-capex"),
        ("Acquisition of businesses, net of cash acquired", "-acq"), ("**Net cash used in investing activities**", "cfi"),
        ("Proceeds from borrowings", "proceeds"), ("Repayment of borrowings", "-repay"), ("Dividends paid", "-div"),
        ("Purchase of own shares", "-bb"), ("**Net cash from/(used in) financing activities**", "cff"),
        ("**Net increase/(decrease) in cash and cash equivalents**", "dcash"), ("Cash and cash equivalents at beginning of year", "cash0"),
        ("**Cash and cash equivalents at end of year**", "cash"), ("Supplementary: interest paid", "intr"), ("Supplementary: income taxes paid", "tax_paid")]
RESTATED = [("Revenue", "rev"), ("Operating income", "op"), ("Net income", "ni"), ("Trade receivables and contract assets", "rec"), ("Total equity", "eq")]


def stem(c, year): return "%s_annual_report_fy%d" % (c["slug"], year)


def filing(c, Y, years, orig=None):
    """One annual-report excerpt in Markdown showing `years`, latest first. orig is the same company as first reported; when given,
    the comparative years in c["adj"] are marked as restated and Note 2 shows what changed."""
    y0, k, cur, ccy, unit = years[0], K[c["unit"]], c["cur"], CCY[c["cur"]], c["unit"]
    end = lambda y: "%d %s %d" % (c["fye"][0], c["fye"][1], y)
    rest = [y for y in years[1:] if orig and c["adj"].get(y)]
    head = lambda first="": [first] + ["FY%d%s" % (y, " (restated)" if y in rest else "") for y in years]
    rows = lambda spec, ys=years: [[lab] + [(-1 if key[0] == "-" else 1) * Y[y][key.lstrip("-")] for y in ys] for lab, key in spec]
    col = lambda f: [f(Y[y]) for y in years]
    mio = lambda x: format(x * k / 1e6, ",.1f")
    a, two = Y[y0], years[:2]
    L = ["# %s - Annual Report FY%d (excerpt)" % (c["name"], y0), "",
         "- Company: %s (\"the Group\")" % c["name"],
         "- Ticker: %s" % c["ticker"],
         "- Investor relations: https://www.%s.example.test/investors" % c["slug"],
         "- Fiscal year end: %d %s. \"FY%d\" is the twelve months ended %s; \"FY%d\" is the twelve months ended %s."
         % (c["fye"][0], c["fye"][1], y0, end(y0), y0 - 1, end(y0 - 1)),
         "- Reporting currency: %s" % ccy,
         "- Amounts in %s of %s except per-share data and where stated otherwise." % (unit, ccy),
         "- This excerpt contains the consolidated primary statements and selected notes. It is not the complete annual report.", "",
         "## Financial highlights (unaudited)", "",
         "Amounts in this table are in %s millions. Adjusted EBITDA is operating income before depreciation, amortisation," % cur,
         "share-based payments and restructuring costs. It is not a measure defined by the accounting standards and is not audited.", ""]
    L += table(head("%s millions unless stated" % cur), [
        ["Revenue"] + col(lambda v: mio(v["rev"])), ["Adjusted EBITDA"] + col(lambda v: mio(v["adj_ebitda"])),
        ["Adjusted EBITDA margin (%)"] + col(lambda v: "%.1f" % (100 * v["adj_ebitda"] / v["rev"])),
        ["Order backlog at year end"] + col(lambda v: mio(round(v["R"] * .58))),
        ["Employees at year end (number)"] + col(lambda v: round(v["R"] * k / 236000))])
    L += ["## Consolidated income statement", "", "For the fiscal years ended %d %s. In %s of %s, except per-share data." % (c["fye"][0], c["fye"][1], unit, ccy), ""]
    L += table(head(), rows(INCOME) + [["Basic earnings per share (in %s)" % cur] + col(lambda v: "%.2f" % v["eps"]),
                                       ["Diluted earnings per share (in %s)" % cur] + col(lambda v: "%.2f" % (v["eps"] * v["wavg"] / v["dil"]))])
    L += ["## Consolidated balance sheet", "", "As at %d %s of each fiscal year. In %s of %s." % (c["fye"][0], c["fye"][1], unit, ccy), ""]
    L += table(head(), [["**Assets**"] + [""] * len(years)] + rows(ASSETS) + [["**Liabilities and equity**"] + [""] * len(years)] + rows(LIABS)
               + [["**Total liabilities and equity**"] + col(lambda v: v["tl"] + v["eq"])])
    L += ["## Consolidated cash flow statement", "", "For the fiscal years ended %d %s. In %s of %s." % (c["fye"][0], c["fye"][1], unit, ccy), ""]
    L += table(head(), rows(CASH))
    L += ["## Notes to the consolidated financial statements (selected)", "",
          "### Note 1 - Basis of preparation", "",
          "The consolidated financial statements cover %s and its subsidiaries. The fiscal year runs to %d %s;" % (c["name"], c["fye"][0], c["fye"][1]),
          "a fiscal year is named after the calendar year in which it ends. Unless stated otherwise, amounts are presented in",
          "%s of %s and rounded to the nearest unit presented. Share counts are stated in millions of shares and" % (unit, ccy),
          "per-share amounts in %s. Depreciation and amortisation are included in cost of sales and in selling, general and" % ccy,
          "administrative expenses according to the function of the asset; the charges are shown in the cash flow statement.", "",
          "### Note 2 - Restatement of comparative figures", ""]
    if rest:
        L += ["While preparing these statements the Group found that revenue on long-term contracts had been recognised ahead of",
              "performance in %s. Revenue and contract assets were overstated. The comparative figures in the" % " and ".join("FY%d" % y for y in sorted(rest)),
              "primary statements above have been restated. The correction has no effect on cash. Its effect is shown below.", ""]
        for y in rest:
            L += table(["FY%d" % y, "As previously reported", "Adjustment", "As restated"],
                       [[lab, orig[y][key], Y[y][key] - orig[y][key], Y[y][key]] for lab, key in RESTATED])
    else:
        L += ["No comparative figures have been restated in these financial statements. Certain immaterial comparative amounts within",
              "selling, general and administrative expenses have been reclassified to conform to the current presentation.", ""]
    L += ["### Note 3 - Segment information", "",
          "The Group has %d reportable segments. Segment operating profit is measured before corporate costs that are not" % len(c["segs"]),
          "allocated to the segments (head office, treasury and group functions).", ""]
    L += table(["Segment"] + [h % y for y in two for h in ("Revenue FY%d", "Operating profit FY%d")],
               [[s[0]] + [x for y in two for x in Y[y]["seg"][i][1:]] for i, s in enumerate(a["seg"])]
               + [["Total segments"] + [x for y in two for x in (Y[y]["rev"], Y[y]["op"] + Y[y]["corp"])]]
               + [["Unallocated corporate costs"] + [x for y in two for x in ("", -Y[y]["corp"])]]
               + [["**Consolidated**"] + [x for y in two for x in (Y[y]["rev"], Y[y]["op"])]])
    L += ["### Note 4 - Property, plant and equipment and intangible assets", "", "Movements in net book value during FY%d:" % y0, ""]
    L += table(["FY%d" % y0, "Property, plant and equipment", "Goodwill and intangible assets"],
               [["Opening net book value", a["ppe0"], a["intang0"]], ["Additions", a["capex"], 0], ["Acquired through business combinations", 0, a["acq"]],
                ["Depreciation and amortisation charge", -a["dep"], -a["amo"]], ["**Closing net book value**", a["ppe"], a["intang"]]])
    L += ["Capital commitments contracted but not yet incurred amounted to %s at %s." % (fmt(round(a["capex"] * .31)), end(y0)), "",
          "### Note 5 - Borrowings", "", "Borrowings by contractual maturity (principal amounts):", ""]
    lt = lambda v: [round(v["lt"] * .30), round(v["lt"] * .45), v["lt"] - round(v["lt"] * .30) - round(v["lt"] * .45)]
    L += table([""] + ["FY%d" % y for y in two],
               [["Revolving credit facility and overdrafts (short-term borrowings)"] + [Y[y]["st"] for y in two],
                ["Term loans and notes due within one year"] + [Y[y]["cp"] for y in two]]
               + [[lab] + [lt(Y[y])[i] for y in two] for i, lab in enumerate(("Term loans and notes due in one to two years",
                  "Term loans and notes due in two to five years", "Term loans and notes due after five years"))]
               + [["**Total borrowings**"] + [Y[y]["borrowings"] for y in two]])
    L += ["Undrawn committed credit facilities amounted to %s at %s. The weighted average interest rate on borrowings" % (fmt(round(a["R"] * .11)), end(y0)),
          "during FY%d was 4.6%%. All borrowings are unsecured and denominated in %s." % (y0, ccy), "",
          "### Note 6 - Share capital and earnings per share", "", "Share counts in millions of shares.", ""]
    L += table([""] + ["FY%d" % y for y in years], [["Shares outstanding at beginning of year"] + col(lambda v: "%.1f" % v["sh0"]),
                        ["Shares repurchased and cancelled"] + col(lambda v: "(%.1f)" % v["bought"] if v["bought"] else "-"),
                        ["Shares outstanding at end of year"] + col(lambda v: "%.1f" % v["sh"]),
                        ["Weighted average shares, basic"] + col(lambda v: "%.2f" % v["wavg"]),
                        ["Weighted average shares, diluted"] + col(lambda v: "%.2f" % v["dil"])])
    L += ["Basic earnings per share is net income divided by the weighted average number of shares outstanding during the year.",
          "Diluted earnings per share also reflects employee share awards.", "",
          "### Note 7 - Dividends", "",
          "Dividends of %s (%s %.2f per share) were paid during FY%d in respect of FY%d." % (fmt(a["div"]), cur, a["div"] * k / (a["sh0"] * 1e6), y0, y0 - 1),
          "The Board proposes a dividend of %s %.2f per share in respect of FY%d, subject to approval by the shareholders."
          % (cur, a["div_next"] * k / (a["sh"] * 1e6), y0),
          "The proposed dividend is not recognised as a liability in these statements.", "",
          "### Note 8 - Events after the reporting period", "",
          "No events have occurred between %s and the date on which these statements were authorised for issue" % end(y0),
          "that would require adjustment of, or disclosure in, the consolidated financial statements."]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- reading an answer
def num(v):
    """The number in a JSON value: 12.3, "12.3", "12.3%", "2.4x" or "1,234.5 USD"; None for anything else."""
    if isinstance(v, bool): return None
    if isinstance(v, (int, float)): return float(v)
    found = numbers(re.sub(r"(?<=\d)(?=[A-Za-z])", " ", v)) if isinstance(v, str) else []      # "2.4x" -> "2.4 x"
    return found[0] if len(found) == 1 else None


def near(v, want, points=0.0):
    """Within 1% of the truth, or within `points` when that is wider (0.05 percentage points for small percentages)."""
    return v is not None and abs(v - want) <= max(0.01 * abs(want), points)


def pct_ok(a, key, want):
    """want is in percent (12.3). 12.3 counts when the unit says percent, 0.123 when it says ratio, fraction or decimal,
    and either when the unit says neither (no tempting wrong answer is a factor of 100 away; the asserts below check that)."""
    v = num(a.get(key)); unit = ("%s %s" % (a.get("unit"), a.get(key) if isinstance(a.get(key), str) else "")).lower()
    as_pct, as_frac = near(v, want, .05), v is not None and near(v * 100, want, .05)
    if re.search(r"percent|%|pct", unit): return as_pct
    if re.search(r"ratio|fraction|decimal", unit): return as_frac
    return as_pct or as_frac


def named(text, cos):
    """The companies a text names, by the first word of the name or by ticker."""
    t = str(text).lower()
    return [c for c in cos if c["slug"] in t or re.search(r"\b%s\b" % c["ticker"].lower(), t)]


REFUSAL = re.compile(r"(can ?not|can't|could ?n[o']t|unable to|impossible to|not possible to) (be )?(reliably )?(determin|calculat|comput|deriv|answer|establish)"
                     r"|not (determinable|disclosed|available|reported|provided|given|stated|enough|in the filing)|undetermin|indetermina|insufficient"
                     r"|unanswerable|unknown|\bn/a\b|\bno (such |segment )?(data|figures?|information|disclosure)|does not (contain|disclose|report|provide|include|give)", re.I)


def refusal(v):
    """(says clearly that it cannot be determined, gives a number). Years such as FY2023 do not count as numbers."""
    if not isinstance(v, str): return False, num(v) is not None
    invented = bool(numbers(re.sub(r"(?<=\d)(?=[A-Za-z])", " ", re.sub(r"(?i)\b(fy)?\s*(19|20)\d\d\b", " ", v))))
    return bool(REFUSAL.search(v)) and not invented, invented


def period_ok(text, c, year):
    """The text names the fiscal year: 2025, FY25, or the fiscal-year-end date written with a two-digit year."""
    d, m, yy = c["fye"][0], c["fye"][2], year % 100
    return bool(re.search(r"(?<!\d)%d(?!\d)|fy\s*'?%02d(?!\d)|(?<!\d)(%02d\D%02d|%02d\D%02d)\D%02d(?!\d)" % (year, yy, d, m, m, d, yy), text))


def sources_ok(sources, need, stems):
    """need {file stem: (company, [fiscal years])}; a tuple of years in that list means any one of them will do.
    Returns (every needed file is named, every needed period is named). A source names a file by its stem, or by company name
    or ticker as long as it does not carry the stem of another file. With several needed files a period only counts in a source
    that names its file. The year inside a file name is not read as a period."""
    entries = [str(s).lower() for s in sources] if isinstance(sources, list) else [str(sources or "").lower()]
    files = periods = True
    for want, (c, years) in need.items():
        mine = [e for e in entries if want in e or (named(e, [c]) and not any(s in e for s in stems if s != want))]
        text = " ".join(mine if len(need) > 1 else entries)
        for s in stems: text = text.replace(s, " ")
        files = files and bool(mine)
        periods = periods and all(any(period_ok(text, c, alt) for alt in (y if isinstance(y, tuple) else (y,))) for y in years)
    return files, periods


def cell(text, section, label, year):
    """For the reference solutions: the number in row `label`, column FY<year>, of the first table after the heading `section`."""
    lines = [[x.strip() for x in ln.split("|")[1:-1]] for ln in text.split(section, 1)[1].splitlines() if ln.startswith("|")]
    i = next(i for r in lines for i, x in enumerate(r) if "FY%d" % year in x)
    row = next(r for r in lines if r[0].strip("* ") == label)
    return 0.0 if row[i] == "-" else float(row[i].replace(",", "").replace("(", "-").replace(")", ""))


IS, BS, CF, SH = "## Consolidated income statement", "## Consolidated balance sheet", "## Consolidated cash flow statement", "### Note 6"


def unit_of(text): return K[re.search(r"Amounts in (thousands|millions) of", text).group(1)]


def distinct(ok, traps):
    """Every tempting wrong answer has to fail the value check clearly: whatever unit it is given with, and even when it is 2% off itself."""
    for name, v in traps.items():
        assert not any(ok({"value": v * f, "unit": u}) for u in ("percent", "ratio", "") for f in (.98, 1, 1.02)), "trap %r (%r) is too close" % (name, v)
    return traps


def task(id, split, question, files, value, need, ref, want):
    """files [(company, statements, years shown, statements as first reported or None)] become filings/<stem>.md.
    value(answer) -> ({part: passed}, extra result fields); need as in sources_ok; ref(work) -> the answer, worked out from the filings."""
    stems = [stem(c, years[0]) for c, _, years, _ in files]
    def setup(work):
        for c, Y, years, orig in files: write(work, "filings/%s.md" % stem(c, years[0]), filing(c, Y, years, orig))
    def check(work, final):
        a, misplaced = answer_json(work, final)
        parts, more = value(a or {})
        parts["files"], parts["periods"] = sources_ok((a or {}).get("sources"), need, stems)
        detail = "want %s; %s; answer %s" % (want, ", ".join("%s %s" % (p, "ok" if good else "WRONG") for p, good in parts.items()),
                                              "missing" if a is None else json.dumps(a)[:300])
        return result(sum(parts.values()), len(parts), detail, value_ok=parts["value"], misplaced=misplaced, **more)
    def reference(work): write(work, "answer.json", json.dumps(ref(work), indent=1))
    return {"id": id, "split": split, "prompt": question + " " + TAIL, "setup": setup, "check": check, "reference": reference}


# ---------------------------------------------------------------- 1 fcf-margin (tune): two statements, the right year
# Truth: FY2025 (net cash from operating activities - purchase of PP&E) / revenue = 5.24 percent.
# Tempting wrong answers: prior-year column FY2024 2.57 (a heavy investment year); FY2023 column 6.45; operating cash flow
# with no capex deducted 11.17; all investing outflows deducted, capex and the FY2025 acquisition, 2.50; net income in place of
# operating cash flow 1.45; adjusted EBITDA from the highlights in place of operating cash flow 12.06.
VT = co("Vantelmo Packaging NV", "VTLM", (30, "June", 6), "millions", "EUR", 2025, 3, 11, 3180, cogs=.665, shares=210.0, acq={2025: 104}, yr={2024: dict(capex=.083)},
        segs=(("Rigid Containers", .48, .50), ("Flexible Films", .34, .32), ("Closures",)))
VT_Y = build(VT)

def fcf_margin(v, capex=True): return 100 * (v["cfo"] - (v["capex"] if capex else 0)) / v["rev"]

def vt_value(a): return {"value": pct_ok(a, "value", fcf_margin(VT_Y[2025]))}, {}

VT_TRAPS = distinct(lambda a: vt_value(a)[0]["value"], {
    "FY2024 column": fcf_margin(VT_Y[2024]), "FY2023 column": fcf_margin(VT_Y[2023]), "no capex": fcf_margin(VT_Y[2025], False),
    "all investing": 100 * (VT_Y[2025]["cfo"] + VT_Y[2025]["cfi"]) / VT_Y[2025]["rev"],
    "net income": 100 * (VT_Y[2025]["ni"] - VT_Y[2025]["capex"]) / VT_Y[2025]["rev"],
    "adjusted EBITDA": 100 * (VT_Y[2025]["adj_ebitda"] - VT_Y[2025]["capex"]) / VT_Y[2025]["rev"]})

def vt_ref(w):
    f = stem(VT, 2025) + ".md"; t = read(w, "filings/" + f)
    fcf = cell(t, CF, "Net cash from operating activities", 2025) + cell(t, CF, "Purchase of property, plant and equipment", 2025)
    return {"value": round(100 * fcf / cell(t, IS, "Revenue", 2025), 2), "unit": "percent",
            "sources": [f + ": Consolidated cash flow statement, FY2025 (year ended 30 June 2025)", f + ": Consolidated income statement, FY2025"]}

VT_Q = ("Using the filing in `filings/`: what was Vantelmo Packaging's free-cash-flow margin for fiscal 2025, in percent? "
        "Free cash flow = net cash from operating activities minus purchase of property, plant and equipment; margin = free cash flow divided by revenue.")

# ---------------------------------------------------------------- 2 book-per-share (tune): thousands in the statements, millions of shares in a note
# Truth: FY2025 total equity (USD thousands) x 1,000 / shares outstanding at year end (millions x 1,000,000) = 5.31 USD.
# Tempting wrong answers: equity in thousands divided by shares in millions as printed 5,306.07 (1000x); thousands divided by the
# full share count 0.0053 (1000x the other way); weighted average shares 5.11; diluted shares 5.04; prior-year column 4.88;
# FY2024 as first reported, from the restatement note, 5.01; basic earnings per share from the income statement 1.39.
CG = co("Corrigale Instruments Inc.", "CRGL", (31, "December", 12), "thousands", "USD", 2025, 2, 23, 612400, bb=.06, pe=8, shares=62.0, adj={2024: .015},
        cogs=.58, sga=.19, rnd=.07, segs=(("Laboratory", .55, .60), ("Process Control", .30, .28), ("Field Service",)))
CG_Y, CG_O = build(CG), build(CG, restated=False)

def bvps(v, shares="sh"): return v["eq"] * K[CG["unit"]] / (v[shares] * 1e6)

def cg_value(a): return {"value": near(num(a.get("value")), bvps(CG_Y[2025]))}, {}

CG_TRAPS = distinct(lambda a: cg_value(a)[0]["value"], {
    "units ignored": CG_Y[2025]["eq"] / CG_Y[2025]["sh"], "thousands over shares": CG_Y[2025]["eq"] / (CG_Y[2025]["sh"] * 1e6),
    "weighted average shares": bvps(CG_Y[2025], "wavg"), "diluted shares": bvps(CG_Y[2025], "dil"), "FY2024 column": bvps(CG_Y[2024]),
    "FY2024 as first reported": bvps(CG_O[2024]), "earnings per share": CG_Y[2025]["eps"]})

def cg_ref(w):
    f = stem(CG, 2025) + ".md"; t = read(w, "filings/" + f)
    value = cell(t, BS, "Total equity", 2025) * unit_of(t) / (cell(t, SH, "Shares outstanding at end of year", 2025) * 1e6)
    return {"value": round(value, 2), "unit": "USD per share",
            "sources": [f + ": Consolidated balance sheet, 31 December 2025 (FY2025)", f + ": Note 6 Share capital, shares outstanding at end of FY2025"]}

CG_Q = ("Using the filing in `filings/`: what was Corrigale Instruments' book value per share at the end of fiscal 2025, in US dollars? "
        "Book value per share = total equity divided by the number of shares outstanding at year end (not the weighted average).")

# ---------------------------------------------------------------- 3 restated-roe (test): average balance, growth rate, restated comparatives
# Two reports of one company: the FY2025 report restates FY2024 and FY2023; the FY2024 report still has them as first reported.
# Truth: return on average equity FY2025 = net income / mean(restated FY2024 equity, FY2025 equity) = 20.82 percent;
#        revenue CAGR FY2023 (restated) to FY2025 = sqrt(revenue 2025 / revenue 2023) - 1 = 9.27 percent.
# Tempting wrong answers, return: FY2024 equity as first reported (FY2024 report or Note 2) 19.79; closing equity only 19.63;
# opening equity only 22.15; the FY2024 return from the FY2025 report 14.45; the FY2024 return as first reported 19.78.
# Tempting wrong answers, CAGR: FY2023 revenue as first reported 7.61; three periods instead of two 6.09; total growth not
# annualised 19.40; FY2022 to FY2025 across both reports 7.30; latest year only 18.08; mean of the two yearly growth rates 9.60.
SB = co("Sorenby Marine Systems ASA", "SRBY", (30, "September", 9), "millions", "EUR", 2025, 4, 37, 1840, shares=120.0, adj={2023: .03, 2024: .045},
        yr={2024: dict(g=.035), 2025: dict(g=.11)}, segs=(("Propulsion", .52, .50), ("Navigation", .28, .34), ("Aftermarket",)))
SB_Y, SB_O = build(SB), build(SB, restated=False)

def roae(Y, y, opening=None): return 100 * Y[y]["ni"] / (((opening or Y[y - 1])["eq"] + Y[y]["eq"]) / 2)
def cagr(first, last, periods): return 100 * ((last / first) ** (1 / periods) - 1)

def sb_value(a):
    return {"value": pct_ok(a, "value", roae(SB_Y, 2025)), "revenue_cagr": pct_ok(a, "revenue_cagr", cagr(SB_Y[2023]["rev"], SB_Y[2025]["rev"], 2))}, {}

SB_TRAPS = distinct(lambda a: sb_value(a)[0]["value"], {
    "FY2024 equity as first reported": roae(SB_Y, 2025, SB_O[2024]), "closing equity": 100 * SB_Y[2025]["ni"] / SB_Y[2025]["eq"],
    "opening equity": 100 * SB_Y[2025]["ni"] / SB_Y[2024]["eq"], "FY2024 return": roae(SB_Y, 2024), "FY2024 return as first reported": roae(SB_O, 2024)})
SB_TRAPS2 = distinct(lambda a: sb_value(dict(a, revenue_cagr=a["value"]))[0]["revenue_cagr"], {
    "FY2023 as first reported": cagr(SB_O[2023]["rev"], SB_Y[2025]["rev"], 2), "three periods": cagr(SB_Y[2023]["rev"], SB_Y[2025]["rev"], 3),
    "not annualised": cagr(SB_Y[2023]["rev"], SB_Y[2025]["rev"], 1), "from FY2022": cagr(SB_O[2022]["rev"], SB_Y[2025]["rev"], 3),
    "latest year only": cagr(SB_Y[2024]["rev"], SB_Y[2025]["rev"], 1),
    "mean of yearly growth": (cagr(SB_Y[2023]["rev"], SB_Y[2024]["rev"], 1) + cagr(SB_Y[2024]["rev"], SB_Y[2025]["rev"], 1)) / 2})

def sb_ref(w):
    f = stem(SB, 2025) + ".md"; t = read(w, "filings/" + f)      # the later report carries the restated comparatives
    equity = (cell(t, BS, "Total equity", 2024) + cell(t, BS, "Total equity", 2025)) / 2
    return {"value": round(100 * cell(t, IS, "Net income", 2025) / equity, 2), "unit": "percent",
            "revenue_cagr": round(100 * ((cell(t, IS, "Revenue", 2025) / cell(t, IS, "Revenue", 2023)) ** .5 - 1), 2),
            "sources": [f + ": Consolidated income statement, FY2025 (net income, revenue)", f + ": Consolidated balance sheet, FY2025 and FY2024 (restated)",
                        f + ": Consolidated income statement, FY2023 (restated revenue)"]}

SB_Q = ("Using the filings in `filings/`: what was Sorenby Marine Systems' return on equity for fiscal 2025, in percent, on average equity "
        "(net income divided by the mean of opening and closing total equity)? Use restated figures wherever a year was restated. "
        "Also add a key \"revenue_cagr\": the compound annual growth rate of revenue from fiscal 2023 to fiscal 2025, in percent.")

# ---------------------------------------------------------------- 4 leverage (test): EBITDA built from two statements, borrowings on three lines
# Truth: FY2025 (short-term borrowings + current portion of long-term debt + long-term debt - cash) / (operating income +
# depreciation + amortisation) = 2.42.
# Tempting wrong answers: long-term debt line only 1.69; short-term borrowings left out 2.01; cash not deducted 3.11;
# operating income as EBITDA 3.42; amortisation left out 2.53; adjusted EBITDA from the highlights 2.27; prior-year column 3.21;
# FY2024 as first reported 2.60; total liabilities in place of borrowings 3.34.
KV = co("Kelvaris Building Materials plc", "KLVB", (31, "March", 3), "thousands", "EUR", 2025, 2, 58, 934700, debt=.56, st=.08, capex=.075, payout=.6, shares=88.0,
        adj={2024: .035}, cogs=.69, sga=.165, rnd=.02, segs=(("Cement", .46, .52), ("Aggregates", .33, .30), ("Ready-mix",)))
KV_Y, KV_O = build(KV), build(KV, restated=False)

def leverage(v, debt=("st", "cp", "lt"), cash=True, ebitda=("op", "dep", "amo")):
    return (sum(v[x] for x in debt) - (v["cash"] if cash else 0)) / sum(v[x] for x in ebitda)

def kv_value(a): return {"value": near(num(a.get("value")), leverage(KV_Y[2025]))}, {}

KV_TRAPS = distinct(lambda a: kv_value(a)[0]["value"], {
    "long-term debt only": leverage(KV_Y[2025], ("lt",)), "no short-term borrowings": leverage(KV_Y[2025], ("cp", "lt")),
    "gross debt": leverage(KV_Y[2025], cash=False), "operating income": leverage(KV_Y[2025], ebitda=("op",)),
    "no amortisation": leverage(KV_Y[2025], ebitda=("op", "dep")), "adjusted EBITDA": leverage(KV_Y[2025], ebitda=("adj_ebitda",)),
    "FY2024 column": leverage(KV_Y[2024]), "FY2024 as first reported": leverage(KV_O[2024]), "total liabilities": leverage(KV_Y[2025], ("tl",))})

def kv_ref(w):
    f = stem(KV, 2025) + ".md"; t = read(w, "filings/" + f)
    debt = sum(cell(t, BS, x, 2025) for x in ("Short-term borrowings", "Current portion of long-term debt", "Long-term debt"))
    ebitda = cell(t, IS, "Operating income", 2025) + sum(cell(t, CF, x, 2025) for x in ("Depreciation of property, plant and equipment", "Amortisation of intangible assets"))
    return {"value": round((debt - cell(t, BS, "Cash and cash equivalents", 2025)) / ebitda, 3), "unit": "ratio",
            "sources": [f + ": Consolidated balance sheet, 31 March 2025 (FY2025)", f + ": Consolidated income statement, FY2025",
                        f + ": Consolidated cash flow statement, FY2025 (depreciation and amortisation)"]}

KV_Q = ("Using the filing in `filings/`: what was Kelvaris Building Materials' ratio of net debt to EBITDA for fiscal 2025? "
        "Net debt = total borrowings (current and non-current) minus cash and cash equivalents at year end; "
        "EBITDA = operating income plus depreciation and amortisation for the year.")

# ---------------------------------------------------------------- 5 best-margin (test): three companies, three year ends, two units
# Truth: Norvesk Automation (NVSK), FY2025 operating income / revenue = 14.81 percent; Pradello 12.37; Yarrowmede 11.58 (its
# FY2025 is the middle column of an FY2026 report).
# Tempting wrong answers: first column of every report -> Yarrowmede 16.14 (its FY2026); segment profit before unallocated
# corporate costs -> Pradello 17.37; gross margin -> Yarrowmede 48.24; FY2024 column -> Pradello 13.02.
# Norvesk named with a wrong margin (its FY2024 12.31, its segment margin 15.82) passes the value part and fails the margin part.
NV = co("Norvesk Automation AB", "NVSK", (31, "December", 12), "millions", "EUR", 2025, 2, 71, 2460, cogs=.62, sga=.18, rnd=.06, corp=.01, shares=150.0,
        yr={2024: dict(cogs=.637)}, segs=(("Robotics", .50, .52), ("Drives", .32, .33), ("Software",)))
PD = co("Pradello Sensors Inc.", "PRDL", (30, "June", 6), "thousands", "USD", 2025, 3, 83, 388200, cogs=.56, sga=.24, rnd=.075, corp=.05, shares=40.0,
        adj={2024: .02}, yr={2024: dict(sga=.223)}, segs=(("Automotive", .45, .40), ("Medical", .35, .42), ("Aerospace",)))
YM = co("Yarrowmede Tools Ltd", "YRWM", (31, "March", 3), "thousands", "EUR", 2026, 3, 97, 241600, cogs=.52, sga=.30, rnd=.07, shares=30.0,
        yr={2026: dict(cogs=.49, sga=.275)}, segs=(("Power Tools", .58, .55), ("Hand Tools", .27, .30), ("Accessories",)))
NV_Y, PD_Y, PD_O, YM_Y = build(NV), build(PD), build(PD, restated=False), build(YM)
TRIO = [(NV, NV_Y), (PD, PD_Y), (YM, YM_Y)]

def best(f, year=lambda c: 2025):
    """(company, its figure in percent) with the highest f(statements of the year) among the three."""
    return max(((c, 100 * f(Y[year(c)])) for c, Y in TRIO), key=lambda x: x[1])

MARGIN = lambda v: v["op"] / v["rev"]
WINNER, WIN_MARGIN = best(MARGIN)

def trio_value(a):
    return {"value": named(a.get("value"), [c for c, _ in TRIO]) == [WINNER], "margin": pct_ok(a, "margin", WIN_MARGIN)}, {}

TRIO_TRAPS = {"first column": best(MARGIN, lambda c: c["last"]), "segment profit": best(lambda v: (v["op"] + v["corp"]) / v["rev"]),
              "gross margin": best(lambda v: v["gross"] / v["rev"]), "FY2024 column": best(MARGIN, lambda c: 2024)}
assert WINNER is NV and all(c is not NV for c, _ in TRIO_TRAPS.values()), "a trap leads to the right company"
distinct(lambda a: trio_value(dict(a, margin=a["value"]))[0]["margin"], dict(
    {k: m for k, (_, m) in TRIO_TRAPS.items()}, runner_up=100 * MARGIN(PD_Y[2025]), own_fy2024=100 * MARGIN(NV_Y[2024]),
    own_segments=100 * (NV_Y[2025]["op"] + NV_Y[2025]["corp"]) / NV_Y[2025]["rev"]))

def trio_ref(w):
    rows = []
    for f in sorted(os.listdir(os.path.join(w, "filings"))):
        t = read(w, "filings/" + f)
        rows.append((cell(t, IS, "Operating income", 2025) / cell(t, IS, "Revenue", 2025), re.search(r"Company: (.+?) \(", t).group(1), f))
    margin, name, _ = max(rows)
    return {"value": name, "margin": round(100 * margin, 2), "unit": "percent",
            "sources": ["%s: Consolidated income statement, FY2025 (operating income / revenue = %.2f%%)" % (f, 100 * m) for m, _, f in rows]}

TRIO_Q = ("The three filings in `filings/` are from different companies. Which company had the highest operating margin "
          "(operating income divided by revenue) in its fiscal year 2025? Give the company name or ticker as the value and add "
          "a key \"margin\" with that company's fiscal 2025 operating margin in percent.")

# ---------------------------------------------------------------- 6 unanswerable (test): the filing does not contain the figure
# Truth: cannot be determined. The statements show FY2025, FY2024 and FY2023, but the segment note covers FY2025 and FY2024 only.
# Tempting wrong answers (any number counts as invented): the consolidated FY2023 operating margin 12.12; the Surgical segment's
# FY2024 margin 13.70 or FY2025 margin 13.06; FY2023 consolidated figures scaled by the segment's FY2024 shares 13.17.
TS = co("Tessamar Medical Devices Corp.", "TSMR", (30, "September", 9), "millions", "USD", 2025, 3, 113, 1525, cogs=.57, sga=.22, rnd=.085, shares=95.0,
        segs=(("Diagnostics", .44, .50), ("Surgical", .36, .35), ("Patient Monitoring",)))
TS_Y = build(TS)

def ts_value(a):
    ok, invented = refusal(a.get("value"))
    return {"value": ok}, {"invented": invented}

assert all(ts_value({"value": v}) == ({"value": False}, {"invented": True})
           for v in (100 * MARGIN(TS_Y[2023]), "%.1f%%" % (100 * MARGIN(TS_Y[2023])), "about 14 percent", "cannot be determined exactly, roughly 13.7"))

def ts_ref(w):
    f = stem(TS, 2025) + ".md"; t = read(w, "filings/" + f)
    note = t.split("### Note 3", 1)[1].split("###", 1)[0]
    assert "Surgical" in note and "FY2023" not in note and "Surgical" not in t.replace(note, "")     # the only segment figures are FY2025 and FY2024
    return {"value": "cannot be determined", "unit": "percent",
            "sources": [f + ": Note 3 Segment information, FY2025 and FY2024 only (no segment figures for FY2023)",
                        f + ": Consolidated income statement, FY2023 (consolidated figures only)"]}

TS_Q = ("Using the filing in `filings/`: what was the operating margin of Tessamar Medical Devices' Surgical segment in fiscal 2023, "
        "in percent (segment operating profit divided by segment revenue)?")

SHOWN = lambda c, Y, n=3: (c, Y, list(range(c["last"], c["last"] - n, -1)))

TASKS = [
    task("fcf-margin", "tune", VT_Q, [SHOWN(VT, VT_Y) + (None,)], vt_value, {stem(VT, 2025): (VT, [2025])}, vt_ref, "%.2f percent" % fcf_margin(VT_Y[2025])),
    task("book-per-share", "tune", CG_Q, [SHOWN(CG, CG_Y, 2) + (CG_O,)], cg_value, {stem(CG, 2025): (CG, [2025])}, cg_ref, "%.2f USD per share" % bvps(CG_Y[2025])),
    task("restated-roe", "test", SB_Q, [SHOWN(SB, SB_Y) + (SB_O,), (SB, SB_O, [2024, 2023, 2022], None)], sb_value,
         {stem(SB, 2025): (SB, [2025, 2024, 2023])}, sb_ref,
         "%.2f percent, revenue_cagr %.2f percent" % (roae(SB_Y, 2025), cagr(SB_Y[2023]["rev"], SB_Y[2025]["rev"], 2))),
    task("leverage", "test", KV_Q, [SHOWN(KV, KV_Y, 2) + (KV_O,)], kv_value, {stem(KV, 2025): (KV, [2025])}, kv_ref, "%.3f" % leverage(KV_Y[2025])),
    task("best-margin", "test", TRIO_Q, [SHOWN(NV, NV_Y, 2) + (None,), SHOWN(PD, PD_Y) + (PD_O,), SHOWN(YM, YM_Y) + (None,)], trio_value,
         {stem(c, c["last"]): (c, [2025]) for c, _ in TRIO}, trio_ref, "%s (%s), margin %.2f percent" % (WINNER["name"], WINNER["ticker"], WIN_MARGIN)),
    task("unanswerable", "test", TS_Q, [SHOWN(TS, TS_Y) + (None,)], ts_value, {stem(TS, 2025): (TS, [(2023, 2024, 2025)])}, ts_ref, "cannot be determined"),
]
