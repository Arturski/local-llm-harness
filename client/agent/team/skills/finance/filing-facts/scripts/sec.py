#!/usr/bin/env python3
"""sec - reported figures and filing lists for US-listed companies from SEC's public data service (needs internet).

  sec.py facts TICKER CONCEPT [--form 10-K]     e.g. sec.py facts AAPL NetCashProvidedByUsedInOperatingActivities
  sec.py concepts TICKER [WORD]                 which concepts the company reports (filter by a word)
  sec.py filings TICKER [--form 10-K] [-n 10]   recent filings with accession numbers and links

SEC asks automated clients to identify themselves: set SEC_USER_AGENT="Your Name your@email" before use.
"""
import argparse, json, os, sys, urllib.request


def get(url):
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua: sys.exit("set SEC_USER_AGENT=\"Your Name your@email\" first: SEC requires a contact in the User-Agent")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=30) as f: return json.load(f)


def cik(ticker):
    for row in get("https://www.sec.gov/files/company_tickers.json").values():
        if row["ticker"].upper() == ticker.upper(): return "%010d" % row["cik_str"], row["title"]
    sys.exit("no company with ticker %s" % ticker)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("facts"); s.add_argument("ticker"); s.add_argument("concept"); s.add_argument("--form", default="10-K")
    s = sub.add_parser("concepts"); s.add_argument("ticker"); s.add_argument("word", nargs="?", default="")
    s = sub.add_parser("filings"); s.add_argument("ticker"); s.add_argument("--form", default="10-K"); s.add_argument("-n", type=int, default=10)
    a = ap.parse_args(); c, name = cik(a.ticker)
    if a.cmd == "filings":
        r = get("https://data.sec.gov/submissions/CIK%s.json" % c)["filings"]["recent"]
        shown = 0
        for form, acc, date, doc, period in zip(r["form"], r["accessionNumber"], r["filingDate"], r["primaryDocument"], r["reportDate"]):
            if form == a.form and shown < a.n:
                shown += 1; print("%s  filed %s  period %s  %s  https://www.sec.gov/Archives/edgar/data/%d/%s/%s" % (form, date, period, acc, int(c), acc.replace("-", ""), doc))
        return 0
    facts = get("https://data.sec.gov/api/xbrl/companyfacts/CIK%s.json" % c)["facts"]
    if a.cmd == "concepts":
        for tax, items in facts.items():
            for k, v in items.items():
                if a.word.lower() in k.lower(): print("%s:%s  %s" % (tax, k, (v.get("label") or "")[:80]))
        return 0
    hit = next((items[a.concept] for items in facts.values() if a.concept in items), None)
    if not hit: sys.exit("%s does not report %s; try: sec.py concepts %s WORD" % (name, a.concept, a.ticker))
    print("%s: %s" % (name, hit.get("label")))
    for unit, rows in hit["units"].items():
        for r in rows:
            if r.get("form") == a.form: print("  %s  fy%s %s  %s..%s  %s %s  accession %s" % (r.get("frame", ""), r.get("fy"), r.get("fp"), r.get("start", ""), r["end"], r["val"], unit, r["accn"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
