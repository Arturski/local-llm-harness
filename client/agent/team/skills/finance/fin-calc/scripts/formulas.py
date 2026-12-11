#!/usr/bin/env python3
"""formulas - named financial formulas with stated conventions. Standard library only.

  formulas.py list                     every formula with its definition
  formulas.py show NAME                one formula
  formulas.py calc NAME k=v k=v ...    compute; prints the definition, the inputs and the result
"""
import sys

F = {
    "gross_margin": ("gross profit / revenue, percent", ["gross_profit", "revenue"], lambda a: 100 * a["gross_profit"] / a["revenue"]),
    "operating_margin": ("operating income / revenue, percent", ["operating_income", "revenue"], lambda a: 100 * a["operating_income"] / a["revenue"]),
    "net_margin": ("net income / revenue, percent", ["net_income", "revenue"], lambda a: 100 * a["net_income"] / a["revenue"]),
    "ebitda": ("operating income + depreciation and amortisation", ["operating_income", "da"], lambda a: a["operating_income"] + a["da"]),
    "ebitda_margin": ("(operating income + D&A) / revenue, percent", ["operating_income", "da", "revenue"], lambda a: 100 * (a["operating_income"] + a["da"]) / a["revenue"]),
    "fcf": ("cash from operations - capital expenditure (capex entered as a positive amount)", ["cfo", "capex"], lambda a: a["cfo"] - abs(a["capex"])),
    "fcf_margin": ("(cash from operations - capital expenditure) / revenue, percent", ["cfo", "capex", "revenue"], lambda a: 100 * (a["cfo"] - abs(a["capex"])) / a["revenue"]),
    "growth": ("(new - old) / old, percent", ["new", "old"], lambda a: 100 * (a["new"] - a["old"]) / a["old"]),
    "cagr": ("(last / first) ^ (1 / years) - 1, percent; years = number of intervals", ["first", "last", "years"], lambda a: 100 * ((a["last"] / a["first"]) ** (1 / a["years"]) - 1)),
    "roe": ("net income / closing equity, percent", ["net_income", "equity"], lambda a: 100 * a["net_income"] / a["equity"]),
    "roe_avg": ("net income / ((opening equity + closing equity) / 2), percent", ["net_income", "equity_open", "equity_close"], lambda a: 100 * a["net_income"] / ((a["equity_open"] + a["equity_close"]) / 2)),
    "roa_avg": ("net income / ((opening assets + closing assets) / 2), percent", ["net_income", "assets_open", "assets_close"], lambda a: 100 * a["net_income"] / ((a["assets_open"] + a["assets_close"]) / 2)),
    "net_debt": ("total borrowings (current + non-current) - cash and equivalents", ["debt_current", "debt_noncurrent", "cash"], lambda a: a["debt_current"] + a["debt_noncurrent"] - a["cash"]),
    "net_debt_to_ebitda": ("(current + non-current borrowings - cash) / (operating income + D&A), a ratio", ["debt_current", "debt_noncurrent", "cash", "operating_income", "da"],
                           lambda a: (a["debt_current"] + a["debt_noncurrent"] - a["cash"]) / (a["operating_income"] + a["da"])),
    "current_ratio": ("current assets / current liabilities, a ratio", ["current_assets", "current_liabilities"], lambda a: a["current_assets"] / a["current_liabilities"]),
    "debt_to_equity": ("total borrowings / total equity, a ratio", ["debt", "equity"], lambda a: a["debt"] / a["equity"]),
    "interest_cover": ("operating income / interest expense, a ratio", ["operating_income", "interest_expense"], lambda a: a["operating_income"] / abs(a["interest_expense"])),
    "eps": ("net income / weighted average shares (same unit basis: convert first)", ["net_income", "shares"], lambda a: a["net_income"] / a["shares"]),
    "dividend_payout": ("dividends paid / net income, percent", ["dividends", "net_income"], lambda a: 100 * abs(a["dividends"]) / a["net_income"]),
    "asset_turnover": ("revenue / average total assets, a ratio", ["revenue", "assets_open", "assets_close"], lambda a: a["revenue"] / ((a["assets_open"] + a["assets_close"]) / 2)),
    "ev": ("market capitalisation + total borrowings - cash", ["market_cap", "debt", "cash"], lambda a: a["market_cap"] + a["debt"] - a["cash"]),
    "npv": ("sum of cash flows discounted at rate (percent); flows=c0,c1,c2,... with c0 today", ["rate", "flows"], lambda a: sum(c / (1 + a["rate"] / 100) ** i for i, c in enumerate(a["flows"]))),
    "wacc": ("E/(D+E) * cost of equity + D/(D+E) * cost of debt * (1 - tax rate); rates in percent", ["equity", "debt", "cost_equity", "cost_debt", "tax_rate"],
             lambda a: a["equity"] / (a["debt"] + a["equity"]) * a["cost_equity"] + a["debt"] / (a["debt"] + a["equity"]) * a["cost_debt"] * (1 - a["tax_rate"] / 100)),
}


def num(text):
    t = text.strip().replace(",", "")
    if t.startswith("(") and t.endswith(")"): t = "-" + t[1:-1]
    return float(t)


def main(a):
    if a[:1] == ["list"]:
        for k, (d, args, _) in F.items(): print("%-20s %s\n%20s inputs: %s" % (k, d, "", ", ".join(args)))
    elif len(a) == 2 and a[0] == "show" and a[1] in F:
        print("%s = %s\ninputs: %s" % (a[1], F[a[1]][0], ", ".join(F[a[1]][1])))
    elif len(a) >= 2 and a[0] == "calc":
        if a[1] not in F: sys.exit("no formula %r; run: formulas.py list" % a[1])
        d, need, fn = F[a[1]]; got = {}
        for kv in a[2:]:
            k, _, v = kv.partition("=")
            try: got[k] = [num(x) for x in v.split(",")] if k == "flows" else num(v)
            except ValueError: sys.exit("%s is not a number: %r" % (k, v))
        missing = [k for k in need if k not in got]; extra = [k for k in got if k not in need]
        if missing or extra: sys.exit("%s needs exactly: %s%s%s" % (a[1], ", ".join(need), ("; missing " + ", ".join(missing)) if missing else "", ("; not used " + ", ".join(extra)) if extra else ""))
        try: r = fn(got)
        except ZeroDivisionError: sys.exit("division by zero: check the inputs")
        print("%s = %s" % (a[1], d)); print("inputs: " + ", ".join("%s=%s" % kv for kv in got.items())); print("result: %.6g" % r)
    else:
        print(__doc__); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
