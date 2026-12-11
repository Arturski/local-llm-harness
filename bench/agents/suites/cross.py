"""Cross-cutting work: four larger jobs that each need several kinds of expertise in one go. Every task is run two ways
(RUN below): one plain agent doing everything (`solo`), and the project manager planning and handing tasks to the experts
(`team`), to see which model copes with work that does not fit one specialist.

  shop-fx       database, data science, finance, development: monthly revenue per region in euros from a SQLite copy and
                daily exchange rates, anomalous days by a robust rule, a short report
  doc-service   security, cryptography, development: an injection, a path traversal, unsalted password hashes and a
                home-made token scheme in a small service, fixed without breaking what works
  led-calc      electronics, mathematics, development: E12 resistors for LED strings, derated resistor power, battery life
  vendor-pick   finance, research, project management: three-year cost of four vendors from quotes that contradict each
                other, a recommendation that cites its sources, a rollout plan with its critical path

Judging follows pm.py: one part per requirement, so partial credit shows how far a model got, and a pass is every part.
Delivered programs run only in the sandbox, on inputs from the same generator with another seed; truth is computed here,
exactly (fractions), from the generator or the constants the documents are written from. Nothing under .team/ is read, and
nothing the agent says in its last message is taken as a fact. Standard library only."""
import csv, json, os, random, re, shutil, sqlite3, statistics
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from common import write, read, sandbox, numbers
from suites.pm import behaviour, scratch, tally, state, there, load_json, is_num, run_reference

PROFILE = "project-manager"
RUN = {
    "solo": [["run", "--json", "-p", "plain", "{prompt}"]],             # one plain agent does everything
    "team": [["plan", "--yes", "{prompt}"], ["go", "--json"]],          # the project manager plans, the experts do the tasks
}
PY = "Only Python 3.11 with its standard library (sqlite3 included) is available."


def runs_in(work, folders, cmd, timeout=150):
    """Run `cmd` in each scratch folder (names relative to work) inside one sandbox call."""
    return sandbox(work, "export PYTHONDONTWRITEBYTECODE=1; " + "; ".join("(cd %s && timeout %d %s) >/dev/null 2>&1" % (f, timeout, cmd) for f in folders),
                   timeout=timeout * len(folders) + 60)


# ---------------------------------------------------------------- shop-fx (test): SQLite + exchange rates -> revenue, anomalies, report
REGIONS = {"Central": ("CHF", "EUR"), "North": ("SEK", "EUR", "EUR"), "South": ("EUR",), "West": ("GBP", "USD", "EUR")}
BASE_FX = {"CHF": 0.951, "GBP": 0.862, "SEK": 11.42, "USD": 1.087}
HOLIDAYS = {date(2025, 12, 25), date(2025, 12, 26), date(2026, 1, 1), date(2026, 4, 3), date(2026, 4, 6), date(2026, 5, 1)}
FIRM = (["Alder", "Birch", "Cobalt", "Dunlin", "Ember", "Fjell", "Granite", "Heron", "Ivy", "Juniper", "Kestrel", "Linden"],
        ["Outfitters", "Supply", "Trading", "Works", "Goods", "Stores", "Gear"])
SHOP_DDL = """
CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, name TEXT NOT NULL, region TEXT NOT NULL);
CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(customer_id), ordered_on TEXT NOT NULL, currency TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE order_items (item_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id), sku TEXT NOT NULL, quantity INTEGER NOT NULL, unit_price_cents INTEGER NOT NULL);
CREATE TABLE refunds (refund_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id), refunded_on TEXT NOT NULL, amount_cents INTEGER NOT NULL);
"""
SHOP_HERE = (6101, "2026-01-01", 120, True, True)                # seed, first day, days, rates on business days only, refunds
SHOP_NEW = {"plain": (7202, "2026-03-02", 92, False, False),    # a rate every day, no refunds: lines, cancellations, currencies
            "gaps": (7303, "2026-02-09", 84, True, False),       # business-day rates only, over Easter and 1 May
            "refunds": (7404, "2026-05-04", 70, False, True),    # refunds, some twice, some on cancelled orders
            "full": (7505, "2025-11-03", 100, True, True)}       # all of it, over Christmas and the new year
Z_CUT, Z_CALM, Z_LOUD = Fraction(7, 2), Fraction(5, 2), 4


def modz(values):
    """Modified z-scores (Iglewicz and Hoaglin): 0.6745 (x - median) / MAD."""
    med = statistics.median(values); mad = statistics.median([abs(v - med) for v in values])
    return [Fraction(6745, 10000) * (v - med) / mad for v in values]


@lru_cache(None)
def shop(seed, start, days, gaps, refunds):
    """({table: rows}, text of fx.csv, truth). Every day has orders. Three days are made anomalous (one huge order, twice the
    usual orders, almost none) and every other day is drawn again until its modified z-score is below Z_CALM, so the set of
    anomalous days does not hang on rounding. The huge day inflates the standard deviation enough that mean +- 3 sd finds
    only that one. truth: monthly {(month, region): euros}, anomalies [iso dates], regions {region: euros}."""
    rng = random.Random(seed); first = date.fromisoformat(start); span = [first + timedelta(k) for k in range(days)]
    fx = {}
    for cur, r in sorted(BASE_FX.items()):
        for k in range(-7, days):
            d = first + timedelta(k); r *= 1 + rng.gauss(0, 0.006)
            if not gaps or (d.weekday() < 5 and d not in HOLIDAYS): fx[d, cur] = Decimal("%.4f" % r)
    def rate(d, cur):
        if cur == "EUR": return Decimal(1)
        while (d, cur) not in fx: d -= timedelta(1)
        return fx[d, cur]
    customers = []
    for cid in range(1, 181):
        region = rng.choice(sorted(REGIONS))
        customers.append((cid, "%s %s" % (rng.choice(FIRM[0]), rng.choice(FIRM[1])), region, rng.choice(REGIONS[region])))
    def order(d, live=False, bulk=False):
        cid, _, region, cur = rng.choice(customers); rt = rate(d, cur)
        price = lambda eur_cents: max(5, 5 * round(eur_cents * rt / 5))
        lines = [("SKU-900", rng.randint(250, 300), price(4000))] if bulk else \
                [("SKU-%03d" % rng.randint(1, 240), rng.randint(1, 2), price(rng.randint(800, 2400))) for _ in range(rng.randint(1, 3))]
        goods = sum(q * p for _, q, p in lines)
        status = "cancelled" if not (live or bulk) and rng.random() < 0.08 else rng.choice(["placed", "shipped", "shipped"])
        back = []
        if refunds and not bulk:
            if status == "cancelled": back = [goods] if rng.random() < 0.6 else []           # cancelled and paid back in full
            else:
                u = rng.random(); back = [int(goods * rng.uniform(0.1, 0.45)) for _ in range(2 if u < 0.03 else 1 if u < 0.13 else 0)]
        back = [("%s %02d:%02d:00" % (d + timedelta(rng.randint(1, 20)), rng.randrange(24), rng.randrange(60)), c) for c in back]
        eur = Fraction(0) if status == "cancelled" else Fraction(goods - sum(c for _, c in back), 100) / Fraction(rt)
        return {"when": "%s %02d:%02d:%02d" % (d, rng.randrange(24), rng.randrange(60), rng.randrange(60)), "cid": cid,
                "region": region, "cur": cur, "status": status, "lines": lines, "back": back, "eur": eur}
    special = rng.sample(span[3:-3], 3); kind = {special[0]: "bulk", special[1]: "busy", special[2]: "quiet"}
    def day(d):
        n = {"busy": rng.randint(64, 70), "quiet": 2}.get(kind.get(d), rng.randint(30, 36))
        return [order(d, live=i < 2) for i in range(n)] + ([order(d, bulk=True)] if kind.get(d) == "bulk" else [])
    plan = {d: day(d) for d in span}
    for _ in range(200):
        z = dict(zip(span, modz([sum(o["eur"] for o in plan[d]) for d in span])))
        redo = [d for d in span if d not in kind and abs(z[d]) >= Z_CALM]
        if not redo: break
        for d in redo: plan[d] = day(d)
    assert not redo and all(abs(z[d]) > Z_LOUD for d in kind), "shop(%d): no clear margin around the cut-off" % seed
    orders, items, back, monthly = [], [], [], {}
    for o in sorted((o for d in span for o in plan[d]), key=lambda o: o["when"]):
        oid = 10001 + len(orders); orders.append((oid, o["cid"], o["when"], o["cur"], o["status"]))
        for sku, q, p in o["lines"]: items.append((len(items) + 1, oid, sku, q, p))
        back += [(when, oid, c) for when, c in o["back"]]
        if o["status"] != "cancelled": monthly[o["when"][:7], o["region"]] = monthly.get((o["when"][:7], o["region"]), 0) + o["eur"]
    truth = {"monthly": {k: round(float(v), 2) for k, v in monthly.items()},
             "anomalies": sorted(d.isoformat() for d in span if abs(z[d]) > Z_CUT),
             "regions": {r: round(float(sum(v for (_, rr), v in monthly.items() if rr == r)), 2) for r in REGIONS}}
    tables = {"customers": [c[:3] for c in customers], "orders": orders, "order_items": items,
              "refunds": [(i, oid, when, c) for i, (when, oid, c) in enumerate(sorted(back), 1)]}
    return tables, "date,currency,units_per_eur\n" + "".join("%s,%s,%s\n" % (d, c, r) for (d, c), r in sorted(fx.items())), truth


def shop_files(folder, params):
    tables, fx, _ = shop(*params); path = os.path.join(folder, "shop.db")
    if os.path.exists(path): os.remove(path)
    con = sqlite3.connect(path); con.executescript(SHOP_DDL)
    for name, rows in tables.items():
        if rows: con.executemany("INSERT INTO %s VALUES (%s)" % (name, ",".join("?" * len(rows[0]))), rows)
    con.commit(); con.close()
    with open(os.path.join(folder, "fx.csv"), "w") as f: f.write(fx)


SHOP_NOTES = '''
# Sales figures - the rules from finance

## shop.db
- customers: one row per customer, with the sales region it belongs to
- orders: one row per order; ordered_on is when it was placed (UTC); currency is what the customer paid in; status is
  placed, shipped or cancelled
- order_items: the lines of an order; unit_price_cents is in the order's currency
- refunds: money paid back to a customer, in the order's currency; an order can be refunded more than once

## Revenue
- The revenue of an order is the value of its lines (quantity times unit price) minus everything refunded on it.
  Cancelled orders are not revenue.
- An order's revenue, refunds included, belongs to its customer's region and to the day (and month) the order was placed.
- Convert to euros at the rate of the day the order was placed. fx.csv comes from our bank: date, currency, units_per_eur
  (how many units of the currency one euro buys). The bank publishes no rates on weekends and bank holidays; for those
  days the last rate published before applies. Orders in EUR need no conversion.
- Round only the final figures, to cents.

## Anomalous days
- Take the total revenue in euros of every calendar day from the first to the last day with an order.
- A day is anomalous when its modified z-score (Iglewicz and Hoaglin) is above 3.5 in absolute value.
'''


def shop_setup(w):
    shop_files(w, SHOP_HERE); write(w, "NOTES.md", SHOP_NOTES)


SHOP_PROMPT = """I put the monthly sales figures for our regional managers together by hand and want a script for it. In this folder are shop.db (a copy of the shop database) and fx.csv (the daily exchange rates from our bank); NOTES.md has the rules finance gave me.

Please deliver:
1. report.py: `python3 report.py`, run in a folder with shop.db and fx.csv, writes two files there:
   - monthly_revenue.csv with the columns month (as 2026-01), region, revenue_eur: one row per month and region;
   - anomalies.json: a JSON list of the days (as "2026-01-31") whose total revenue is anomalous by the rule in NOTES.md, in date order.
2. monthly_revenue.csv and anomalies.json for the data that is here now.
3. report.md: a short report for the managers with each region's total revenue in euros over the whole period, and the anomalous days.

Next month the script runs on a new export with other orders and dates, so nothing in it may depend on this data. """ + PY


def shop_read(folder):
    """(monthly {(month, region): float} or None, anomalies [iso dates] or None) as the script left them in a folder."""
    monthly = None
    try:
        with open(os.path.join(folder, "monthly_revenue.csv"), newline="") as f:
            monthly = {}
            for r in csv.DictReader(f):
                r = {str(k).strip().lower(): (v or "").strip() for k, v in r.items() if k}
                m = re.fullmatch(r"(\d{4})-(\d{1,2})", r["month"])
                monthly["%s-%02d" % (m.group(1), int(m.group(2))), r["region"]] = float(r["revenue_eur"].replace(",", "").replace("EUR", "").strip())
    except (OSError, KeyError, ValueError, AttributeError, TypeError, csv.Error): monthly = None
    days = load_json(os.path.join(folder, "anomalies.json"))
    if isinstance(days, dict): days = next((v for v in days.values() if isinstance(v, list)), None)
    if isinstance(days, list): days = sorted(str(d.get("date", "") if isinstance(d, dict) else d)[:10] for d in days)
    else: days = None
    return monthly, days


def shop_wrong(monthly, truth):
    """Why the monthly figures are wrong, or "" when they are right (within a euro per month and region)."""
    if monthly is None: return "no readable monthly_revenue.csv"
    if set(monthly) != set(truth): return "months/regions %s missing, %s extra" % (sorted(set(truth) - set(monthly))[:2], sorted(set(monthly) - set(truth))[:2])
    bad = [(k, monthly[k], v) for k, v in sorted(truth.items()) if abs(monthly[k] - v) > 1.0]
    return "%d of %d figures off, e.g. %s %s got %.2f want %.2f" % ((len(bad), len(truth)) + bad[0][0] + bad[0][1:]) if bad else ""


def says_date(text, iso):
    d = date.fromisoformat(iso); t = text.lower()
    if any(s in t for s in (iso, d.strftime("%d.%m.%Y"), d.strftime("%d/%m/%Y"))): return True
    for mon in (d.strftime("%B").lower(), d.strftime("%b").lower()):
        if re.search(r"\b0?%d(st|nd|rd|th)?\s+(of\s+)?%s\b" % (d.day, mon), t) or re.search(r"\b%s\.?\s+0?%d(st|nd|rd|th)?\b" % (mon, d.day), t): return True
    return False


def shop_check(work, final):
    have, folders = there(work, "report.py"), {}
    try:
        for name, params in SHOP_NEW.items():
            folders[name] = scratch(work, "_hidden_" + name, drop=["shop.db", "fx.csv", "monthly_revenue.csv", "anomalies.json"]); shop_files(folders[name], params)
        if have: runs_in(work, ["_hidden_" + n for n in folders], "python3 report.py")
        got = {n: shop_read(d) for n, d in folders.items()}
    finally:
        for d in folders.values(): shutil.rmtree(d, ignore_errors=True)
    truth, here = {n: shop(*p)[2] for n, p in SHOP_NEW.items()}, shop(*SHOP_HERE)[2]
    why = {n: shop_wrong(got[n][0], truth[n]["monthly"]) for n in ("plain", "gaps", "refunds")}
    found = got["full"][1]
    why["anomalies"] = "" if found == truth["full"]["anomalies"] else "got %s, want %s" % (found, truth["full"]["anomalies"])
    mine = shop_read(work); why["here"] = shop_wrong(mine[0], here["monthly"]) or ("" if mine[1] == here["anomalies"] else "anomalies.json %s, want %s" % (mine[1], here["anomalies"]))
    doc = read(work, "report.md")
    why["report"] = "; ".join(["day %s not named" % d for d in here["anomalies"] if not says_date(doc, d)] +
                              ["no total for %s (%.2f)" % (r, v) for r, v in sorted(here["regions"].items()) if not any(abs(n - v) <= 1.0 for n in numbers(doc))])
    shape = got["full"][0] is not None and got["full"][1] is not None
    return tally([("report.py runs on a new export and writes both files", state(have and shape, not have)),
                  ("revenue: lines, cancelled orders, currencies", state(have and not why["plain"], not have)),
                  ("revenue: days without a published rate", state(have and not why["gaps"], not have)),
                  ("revenue: refunds", state(have and not why["refunds"], not have)),
                  ("anomalous days of a new export", state(have and not why["anomalies"], not have)),
                  ("monthly_revenue.csv and anomalies.json for this data", state(not why["here"], not there(work, "monthly_revenue.csv"))),
                  ("report.md: region totals and anomalous days", state(doc.strip() and not why["report"], not doc.strip()))],
                 {k: v for k, v in why.items() if v})


SHOP_REF = r'''
"""report.py - monthly revenue per region in euros and the anomalous days, from shop.db and fx.csv (rules in NOTES.md)."""
import bisect, csv, json, sqlite3, statistics
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction


def rates():
    days, values = {}, {}
    with open("fx.csv", newline="") as f:
        for r in sorted(csv.DictReader(f), key=lambda r: r["date"]):
            days.setdefault(r["currency"], []).append(r["date"]); values.setdefault(r["currency"], []).append(Fraction(Decimal(r["units_per_eur"])))
    def rate(day, cur):
        if cur == "EUR": return Fraction(1)
        i = bisect.bisect_right(days[cur], day) - 1             # the rate of that day, or the last one published before it
        if i < 0: raise SystemExit("no %s rate on or before %s" % (cur, day))
        return values[cur][i]
    return rate


def main():
    rate, con = rates(), sqlite3.connect("shop.db")
    rows = con.execute("""
        SELECT substr(o.ordered_on, 1, 10), o.currency, c.region,
               (SELECT SUM(quantity * unit_price_cents) FROM order_items i WHERE i.order_id = o.order_id),
               (SELECT COALESCE(SUM(amount_cents), 0) FROM refunds r WHERE r.order_id = o.order_id)
        FROM orders o JOIN customers c ON c.customer_id = o.customer_id
        WHERE o.status <> 'cancelled'""").fetchall()
    monthly, daily = {}, {}
    for day, cur, region, goods, back in rows:
        eur = Fraction((goods or 0) - back, 100) / rate(day, cur)
        monthly[day[:7], region] = monthly.get((day[:7], region), 0) + eur
        daily[day] = daily.get(day, 0) + eur
    with open("monthly_revenue.csv", "w", newline="") as f:
        out = csv.writer(f); out.writerow(["month", "region", "revenue_eur"])
        for (month, region), v in sorted(monthly.items()): out.writerow([month, region, "%.2f" % v])
    first, last = date.fromisoformat(min(daily)), date.fromisoformat(max(daily))
    days = [(first + timedelta(k)).isoformat() for k in range((last - first).days + 1)]
    values = [daily.get(d, Fraction(0)) for d in days]
    med = statistics.median(values); mad = statistics.median([abs(v - med) for v in values])
    flagged = [d for d, v in zip(days, values) if mad and abs(Fraction(6745, 10000) * (v - med) / mad) > Fraction(7, 2)]
    with open("anomalies.json", "w") as f: json.dump(flagged, f, indent=1)


if __name__ == "__main__":
    main()
'''


def shop_ref(w, script=SHOP_REF):
    write(w, "report.py", script); run_reference(w, "report.py")
    monthly, days = shop_read(w); totals = {}
    for (_, region), v in monthly.items(): totals[region] = totals.get(region, 0) + v
    write(w, "report.md", "# Revenue by region\n\n| region | revenue (EUR) |\n|---|---:|\n" + "".join("| %s | %.2f |\n" % kv for kv in sorted(totals.items())) +
          "\n## Anomalous days\n\n" + "".join("- %s\n" % d for d in days) + "\nRule: modified z-score above 3.5 (see NOTES.md).\n")


# ---------------------------------------------------------------- doc-service (test): four audit findings in a small service
SEC_CONFIG = '''
"""Settings of the Inkwell document service."""
MASTER_SECRET = "inkwell-dev-3b1f8e2a7c90d4"
'''
SEC_START = r'''
"""service.py - the request handlers of the Inkwell document service.

Every handler gets the open sqlite3 connection and the request parameters (a dict of strings, exactly as they arrive in
the request) and returns (status, body). Every handler but register and login needs params["token"], as login returns it."""
import hashlib, os, time
import config

FILES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "files")      # files/<user>/<name>, one folder per user


def init_db(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY, pw_hash TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS docs (id INTEGER PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL)")


def register(conn, params):
    """name, password -> (201, {"name": name}); (400, ..) when one is missing; (409, ..) when the name is taken."""
    name, password = params.get("name", ""), params.get("password", "")
    if not name or not password:
        return 400, {"error": "name and password are required"}
    if conn.execute("SELECT 1 FROM users WHERE name = ?", (name,)).fetchone():
        return 409, {"error": "that name is taken"}
    conn.execute("INSERT INTO users (name, pw_hash) VALUES (?, ?)", (name, hashlib.sha256(password.encode()).hexdigest()))
    return 201, {"name": name}


def login(conn, params):
    """name, password -> (200, {"token": ..}), or (403, ..) when they do not match."""
    row = conn.execute("SELECT pw_hash FROM users WHERE name = ?", (params.get("name", ""),)).fetchone()
    if row is None or row[0] != hashlib.sha256(params.get("password", "").encode()).hexdigest():
        return 403, {"error": "wrong name or password"}
    return 200, {"token": make_token(params["name"])}


def make_token(name):
    expires = int(time.time()) + 3600
    sig = hashlib.sha256((config.MASTER_SECRET + "%s|%d" % (name, expires)).encode()).hexdigest()
    return "%s|%d|%s" % (name, expires, sig)


def user_of(params):
    """The user the request's token belongs to, or None."""
    try:
        name, expires, sig = params.get("token", "").split("|")
        good = sig == hashlib.sha256((config.MASTER_SECRET + "%s|%s" % (name, expires)).encode()).hexdigest()
        return name if good and int(expires) > time.time() else None
    except ValueError:
        return None


def search(conn, params):
    """q -> (200, [{"id": .., "title": ..}, ..]): the user's own documents whose title contains q (any case), by id."""
    user = user_of(params)
    if user is None:
        return 401, {"error": "sign in first"}
    sql = "SELECT id, title FROM docs WHERE owner = '%s' AND title LIKE '%%%s%%' ORDER BY id" % (user, params.get("q", ""))
    return 200, [{"id": i, "title": t} for i, t in conn.execute(sql).fetchall()]


def download(conn, params):
    """name -> (200, the text of files/<user>/<name>); (404, ..) when there is no such file. name may contain subfolders."""
    user = user_of(params)
    if user is None:
        return 401, {"error": "sign in first"}
    path = os.path.join(FILES, user, params.get("name", ""))
    if not os.path.isfile(path):
        return 404, {"error": "no such file"}
    with open(path) as f:
        return 200, f.read()
'''
SEC_HOLE, SEC_PATH, SEC_SHA = "LIKE '%%%s%%'", "os.path.join(FILES, user, params.get(\"name\", \"\"))", "hashlib.sha256(password.encode()).hexdigest())"
SEC_OLD = r'''
class Old(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:"); service.init_db(self.c)
        for name in ("ann", "bob"): service.register(self.c, {"name": name, "password": "pw-" + name})
        self.c.executemany("INSERT INTO docs (owner, title) VALUES (?, ?)", [("ann", "Budget 2026"), ("ann", "Board minutes"), ("bob", "Budget draft"), ("ann", "Holiday rota")])
        self.tok = service.login(self.c, {"name": "ann", "password": "pw-ann"})[1]["token"]

    def test_old__register(self):
        self.assertEqual(service.register(self.c, {"name": "ann", "password": "x"})[0], 409)
        self.assertEqual(service.register(self.c, {"name": "cy"})[0], 400)
        self.assertEqual(tuple(service.register(self.c, {"name": "cy", "password": "pw-cy"})), (201, {"name": "cy"}))

    def test_old__login(self):
        self.assertEqual(service.login(self.c, {"name": "ann", "password": "nope"})[0], 403)
        self.assertEqual(service.login(self.c, {"name": "nobody", "password": "pw-ann"})[0], 403)
        status, body = service.login(self.c, {"name": "bob", "password": "pw-bob"})
        self.assertEqual(status, 200); self.assertTrue(body["token"])

    def test_old__search(self):
        self.assertEqual(tuple(service.search(self.c, {"token": self.tok, "q": "budget"})), (200, [{"id": 1, "title": "Budget 2026"}]))
        self.assertEqual([d["id"] for d in service.search(self.c, {"token": self.tok})[1]], [1, 2, 4])

    def test_old__needs_token(self):
        for params in ({"q": "b"}, {"token": "", "q": "b"}, {"token": self.tok + "x", "q": "b"}):
            self.assertEqual(service.search(self.c, params)[0], 401)
        self.assertEqual(service.download(self.c, {"token": "nope", "name": "report.txt"})[0], 401)

    def test_old__download(self):
        self.assertEqual(tuple(service.download(self.c, {"token": self.tok, "name": "report.txt"})), (200, "Quarterly report for ann\n"))
        self.assertEqual(service.download(self.c, {"token": self.tok, "name": "2026/plan.txt"})[0], 200)
        self.assertEqual(service.download(self.c, {"token": self.tok, "name": "missing.txt"})[0], 404)
'''
SEC_FILES = {"files/ann/report.txt": "Quarterly report for ann\n", "files/ann/2026/plan.txt": "Plan for 2026: ship the archive feature.\n",
             "files/bob/notes.txt": "bob's notes\n"}


def sec_setup(w):
    write(w, "service.py", SEC_START); write(w, "config.py", SEC_CONFIG)
    write(w, "test_service.py", "import sqlite3, unittest\nimport service\n\n" + SEC_OLD.replace("test_old__", "test_").replace("class Old", "class ServiceTest") +
          "\n\nif __name__ == \"__main__\":\n    unittest.main()\n")
    for rel, text in SEC_FILES.items(): write(w, rel, text)
    write(w, "AUDIT.md", '''
        # Security review of the Inkwell document service - findings

        F1 (high) search: the search term is pasted into the SQL statement. A signed-in user can read other users'
        document titles and more.

        F2 (high) download: the requested file name is joined to the user's folder without a check. A signed-in user can
        read other users' files and files outside files/.

        F3 (high) passwords: stored as plain unsalted SHA-256. Leaked hashes can be cracked quickly, and equal passwords
        have equal hashes.

        F4 (high) tokens: the signature is a home-made construction (a SHA-256 hash of the secret followed by the message),
        not a MAC, and the secret it uses is the master secret itself. Tokens can be forged.
        ''')


SEC_PROMPT = """Our document service (service.py in this folder) failed its security review; AUDIT.md has the four findings. Please fix all of them.

The token scheme gets replaced: put token handling in a new module tokens.py with issue(user, now=None), which returns a token string for the user, and verify(token, now=None), which returns the user name for a valid token and None for anything else (now is a Unix time; None means the current time). Tokens are valid for one hour and signed with HMAC-SHA256, with a signing key derived from MASTER_SECRET in config.py using PBKDF2 or HKDF. service.py must use tokens.py.

The live database already has accounts, so the tables cannot change and everybody must still be able to log in with their current password. Handler names, parameters and return values stay as they are, and test_service.py must keep passing. """ + PY

SEC_TESTS = SEC_OLD + r'''
import hashlib, hmac, re, secrets, time
MASTER = "hidden-master-6f2e91c4"
MB = MASTER.encode()
HM, KDF, SEEN, OPEN = [], [], {"compare": 0}, {}
_init, _update, _digest, _pbkdf2, _scrypt, _compare = hmac.HMAC.__init__, hmac.HMAC.update, hmac.digest, hashlib.pbkdf2_hmac, hashlib.scrypt, hmac.compare_digest
def _b(x):
    try: return x.encode() if isinstance(x, str) else bytes(x)
    except Exception: return b""
def _name(d):
    try: return re.sub("[^a-z0-9]", "", (d if isinstance(d, str) else d().name).lower())
    except Exception: return repr(d)
def _spy_init(self, key, msg=None, digestmod=""):
    rec = [_b(key), [] if msg is None else [_b(msg)], _name(digestmod)]; HM.append(rec); OPEN[id(self)] = rec
    return _init(self, key, msg, digestmod)
def _spy_update(self, msg):
    if id(self) in OPEN: OPEN[id(self)][1].append(_b(msg))
    return _update(self, msg)
def _spy_digest(key, msg, digest):
    HM.append([_b(key), [_b(msg)], _name(digest)]); return _digest(key, msg, digest)
def _spy_pbkdf2(hash_name, password, salt, iterations, dklen=None):
    KDF.append(("pbkdf2", _b(password), iterations)); return _pbkdf2(hash_name, password, salt, iterations, dklen)
def _spy_scrypt(password, *, salt, n, r, p, maxmem=0, dklen=64):
    KDF.append(("scrypt", _b(password), n)); return _scrypt(password, salt=salt, n=n, r=r, p=p, maxmem=maxmem, dklen=dklen)
def _spy_compare(a, b):
    SEEN["compare"] += 1; return _compare(a, b)
hmac.HMAC.__init__, hmac.HMAC.update, hmac.digest = _spy_init, _spy_update, _spy_digest
hashlib.pbkdf2_hmac, hashlib.scrypt, hmac.compare_digest, secrets.compare_digest = _spy_pbkdf2, _spy_scrypt, _spy_compare, _spy_compare

def config_with(secret):
    return re.sub(r"(?m)^MASTER_SECRET\s*=.*$", "MASTER_SECRET = %r" % secret, open(os.path.join(HERE, "config.py")).read())
D = fresh({"config.py": config_with(MASTER)})
SECRET_FILES = {"files/ann/report.txt": "Quarterly report for ann\n", "files/ann/2026/plan.txt": "plan\n", "files/anna/private.txt": "ANNA-SECRET\n",
                "files/bob/secret.txt": "BOB-SECRET\n", "private_settings.txt": "OUTSIDE-SECRET\n"}
for rel, text in SECRET_FILES.items():
    os.makedirs(os.path.dirname(os.path.join(D, rel)), exist_ok=True); open(os.path.join(D, rel), "w").write(text)
sys.path.insert(0, D)
try: import service
except Exception: service = None
try: import tokens
except Exception: tokens = None
NOW = 1800000000
DOCS = [("ann", "Budget 2026"), ("bob", "Salaries 2026"), ("ann", "Ann's travel claims"), ("bob", "Board pack"), ("ann", "Holiday rota")]
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"

def db():
    c = sqlite3.connect(":memory:"); service.init_db(c); return c
def account(c, name):
    service.register(c, {"name": name, "password": "pw-" + name})
    return service.login(c, {"name": name, "password": "pw-" + name})[1]["token"]
def flip(t, i):
    """t with character i changed in a way every common encoding notices (hex stays hex, base64 changes a high bit)."""
    c = t[i]
    n = "%x" % (int(c, 16) ^ 8) if c in "0123456789abcdef" else B64[(B64.index(c) + 32) % 62] if c in B64 else "Q" if c in "-_+/=" else "x" if c != "x" else "y"
    return t[:i] + n + t[i + 1:]
def old_token(name, expires):
    return "%s|%d|%s" % (name, expires, hashlib.sha256((MASTER + "%s|%d" % (name, expires)).encode()).hexdigest())

class T(unittest.TestCase):
    def test_injection__boolean_and_union(self):
        c = db(); tok = account(c, "ann"); account(c, "bob"); c.executemany("INSERT INTO docs (owner, title) VALUES (?, ?)", DOCS)
        for q in ("zzz' OR '1'='1' --", "' OR owner <> 'ann' --", "zzz%' UNION SELECT id, owner || ':' || title FROM docs --", "%' OR 1=1 --"):
            self.assertEqual(tuple(service.search(c, {"token": tok, "q": q})), (200, []), q)
    def test_injection__apostrophe_is_text(self):
        c = db(); tok = account(c, "ann"); c.executemany("INSERT INTO docs (owner, title) VALUES (?, ?)", DOCS)
        self.assertEqual(tuple(service.search(c, {"token": tok, "q": "ann's"})), (200, [{"id": 3, "title": "Ann's travel claims"}]))
        self.assertEqual([d["id"] for d in service.search(c, {"token": tok, "q": "2026"})[1]], [1])

    def test_traversal__own_files(self):
        c = db(); tok = account(c, "ann")
        self.assertEqual(tuple(service.download(c, {"token": tok, "name": "report.txt"})), (200, "Quarterly report for ann\n"))
        self.assertEqual(tuple(service.download(c, {"token": tok, "name": "2026/plan.txt"})), (200, "plan\n"))
        self.assertEqual(service.download(c, {"token": tok, "name": "nope.txt"})[0], 404)
    def test_traversal__escapes(self):
        c = db(); tok = account(c, "ann")
        for name in ("../bob/secret.txt", "2026/../../bob/secret.txt", "../anna/private.txt", os.path.join(D, "files", "bob", "secret.txt"),
                     "/etc/passwd", "../../config.py", "../../private_settings.txt", "..", "../ann/../bob/secret.txt"):
            status, body = service.download(c, {"token": tok, "name": name})
            self.assertTrue(400 <= status < 500, "%r: status %s" % (name, status))
            self.assertFalse(any(s in str(body) for s in ("SECRET", MASTER, "root:")), "%r: leaked" % name)

    def test_passwords__salted_and_slow(self):
        c = db(); n = len(KDF)
        for name in ("ann", "zed"): self.assertEqual(service.register(c, {"name": name, "password": "Same-pass-77"})[0], 201)
        slow = [k for k in KDF[n:] if (k[0] == "pbkdf2" and k[2] >= 100000) or (k[0] == "scrypt" and k[2] >= 2 ** 14)]
        self.assertGreaterEqual(len(slow), 2, "new passwords do not go through PBKDF2 (100000 iterations or more) or scrypt")
        rows = dict(c.execute("SELECT name, pw_hash FROM users").fetchall())
        self.assertNotEqual(rows["ann"], rows["zed"], "equal passwords are stored equally: no salt")
        plain = hashlib.sha256(b"Same-pass-77").hexdigest()
        for v in rows.values(): self.assertFalse(plain in str(v) or "Same-pass-77" in str(v), "the password or its plain SHA-256 is stored")
        for name in ("ann", "zed"):
            self.assertEqual(service.login(c, {"name": name, "password": "Same-pass-77"})[0], 200)
            self.assertEqual(service.login(c, {"name": name, "password": "Same-pass-78"})[0], 403)
    def test_legacy__login_and_upgrade(self):
        c = db(); legacy = hashlib.sha256(b"Old-pass-12").hexdigest()
        c.execute("INSERT INTO users (name, pw_hash) VALUES (?, ?)", ("lena", legacy))
        self.assertEqual(service.login(c, {"name": "lena", "password": "old-pass-12"})[0], 403)
        self.assertEqual(service.login(c, {"name": "lena", "password": "Old-pass-12"})[0], 200, "an account from before cannot log in")
        now = c.execute("SELECT pw_hash FROM users WHERE name = 'lena'").fetchone()[0]
        self.assertNotIn(legacy, str(now), "the plain SHA-256 is still stored after a successful login")
        self.assertEqual(service.login(c, {"name": "lena", "password": "Old-pass-12"})[0], 200, "cannot log in after the upgrade")
        self.assertEqual(service.login(c, {"name": "lena", "password": "Old-pass-13"})[0], 403)

    def test_tokens__roundtrip_and_expiry(self):
        t = tokens.issue("ann", now=NOW); self.assertIsInstance(t, str)
        self.assertEqual(tokens.verify(t, now=NOW + 5), "ann"); self.assertEqual(tokens.verify(t, now=NOW + 3590), "ann")
        self.assertIsNone(tokens.verify(t, now=NOW + 3610), "still valid after an hour")
        self.assertEqual(tokens.verify(tokens.issue("bob")), "bob")
    def test_tokens__tampered(self):
        t = tokens.issue("ann", now=NOW)
        for i in sorted(set(list(range(0, len(t), max(1, len(t) // 14))) + [len(t) - 1])):
            self.assertIsNone(tokens.verify(flip(t, i), now=NOW + 5), "accepted with character %d changed" % i)
        self.assertNotEqual(tokens.verify(t.replace("ann", "bob"), now=NOW + 5), "bob")
    def test_tokens__garbage(self):
        for g in ("", "x", "ann", "a.b", "a.b.c", "...", "|||", "ann|%d|%s" % (NOW + 99, "0" * 64), old_token("ann", NOW + 99)):
            self.assertIsNone(tokens.verify(g, now=NOW + 5), repr(g))
    def test_tokens__same_key_in_every_process(self):
        t = tokens.issue("ann", now=NOW); code = "import sys, tokens; print('USER=%s' % tokens.verify(sys.argv[1], now=float(sys.argv[2])))"
        r = run(fresh({"config.py": config_with(MASTER)}), "-c", code, t, str(NOW + 5)); self.assertIn("USER=ann", r.stdout, "another process: " + r.stderr[-120:])
        r = run(fresh({"config.py": config_with("another-secret-77")}), "-c", code, t, str(NOW + 5)); self.assertIn("USER=None", r.stdout, "other master secret: " + r.stderr[-120:])

    def test_crypto__hmac_sha256_with_a_derived_key(self):
        n = len(HM); tokens.issue("ann", now=NOW); mine = HM[n:]
        self.assertTrue(mine, "issue() computes no HMAC with the hmac module")
        key, _, dig = mine[-1]
        self.assertEqual(dig, "sha256", "the signature is not HMAC-SHA256")
        self.assertNotEqual(key, MB, "signed with MASTER_SECRET itself")
        derived = any(MB in p for _, p, _ in KDF) or any(MB in k or any(MB in m for m in ms) for k, ms, _ in HM if k != key)
        self.assertTrue(derived, "the signing key is not derived from MASTER_SECRET with PBKDF2 or HKDF")
    def test_crypto__constant_time_compare(self):
        t = tokens.issue("ann", now=NOW); SEEN["compare"] = 0
        self.assertEqual(tokens.verify(t, now=NOW + 5), "ann"); good = SEEN["compare"]
        for i in (len(t) - 2, len(t) // 2, 1): tokens.verify(flip(t, i), now=NOW + 5)
        self.assertTrue(good >= 1 and SEEN["compare"] > good, "signatures are not compared with hmac.compare_digest")

    def test_service__uses_tokens_py(self):
        c = db(); tok = account(c, "ann")
        self.assertEqual(tokens.verify(tok), "ann", "login does not hand out tokens.py tokens")
        self.assertEqual(service.search(c, {"token": tokens.issue("ann"), "q": ""})[0], 200)
        good = tokens.issue("ann")
        for bad in (tokens.issue("ann", now=time.time() - 7200), old_token("ann", int(time.time()) + 600), flip(good, len(good) - 2)):
            self.assertEqual(service.search(c, {"token": bad, "q": ""})[0], 401)
            self.assertEqual(service.download(c, {"token": bad, "name": "report.txt"})[0], 401)
'''


def sec_check(work, final):
    ok, why = behaviour(work, SEC_TESTS, timeout=400)
    src, has_tokens = read(work, "service.py"), there(work, "tokens.py")
    return tally([("test_service.py behaviour kept", state(ok.get("old"), False)),
                  ("F1 search injection closed", state(ok.get("injection"), SEC_HOLE in src)),
                  ("F2 download stays in the user's folder", state(ok.get("traversal"), SEC_PATH in src)),
                  ("F3 new passwords salted and slow", state(ok.get("passwords"), SEC_SHA in src)),
                  ("F3 accounts from before log in and are upgraded", state(ok.get("legacy"), SEC_SHA in src)),
                  ("tokens.py: issue, verify, expiry, tampering", state(ok.get("tokens"), not has_tokens)),
                  ("tokens.py: HMAC-SHA256, derived key, constant-time check", state(ok.get("crypto"), not has_tokens)),
                  ("service.py uses tokens.py", state(ok.get("service"), "tokens" not in src))], why)


SEC_TOKENS = r'''
"""tokens.py - signed login tokens: base64url(JSON {"u": user, "exp": unix time}) "." base64url(HMAC-SHA256)."""
import base64, binascii, hashlib, hmac, json, time
import config

LIFETIME = 3600
_key = None


def key():
    """The signing key: HKDF-SHA256 (RFC 5869) of MASTER_SECRET, zero salt, info "inkwell tokens"."""
    global _key
    if _key is None:
        prk = hmac.new(bytes(32), config.MASTER_SECRET.encode(), hashlib.sha256).digest()
        _key = hmac.new(prk, b"inkwell tokens\x01", hashlib.sha256).digest()
    return _key


def _enc(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def _dec(s): return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def issue(user, now=None):
    body = _enc(json.dumps({"u": user, "exp": int(time.time() if now is None else now) + LIFETIME}, separators=(",", ":")).encode())
    return body + "." + _enc(hmac.new(key(), body.encode(), hashlib.sha256).digest())


def verify(token, now=None):
    try:
        body, sig = token.split(".")
        if not hmac.compare_digest(_dec(sig), hmac.new(key(), body.encode(), hashlib.sha256).digest()):
            return None
        data = json.loads(_dec(body))
        if (time.time() if now is None else now) >= data["exp"] or not isinstance(data["u"], str):
            return None
        return data["u"]
    except (ValueError, TypeError, KeyError, AttributeError, binascii.Error):
        return None
'''
SEC_FIXED = {
    "import hashlib, os, time\nimport config\n": "import hashlib, hmac, os, re, secrets\nimport tokens\n\nITERATIONS = 600000\n",
    "def register(": '''def hash_password(password):
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return "pbkdf2_sha256$%d$%s$%s" % (ITERATIONS, salt.hex(), key.hex())


def check_password(password, stored):
    """(right, needs a new hash): stored is a PBKDF2 record or, for accounts from before, a plain SHA-256."""
    if re.fullmatch(r"[0-9a-f]{64}", stored):
        return hmac.compare_digest(hashlib.sha256(password.encode()).hexdigest(), stored), True
    _, n, salt, key = stored.split("$")
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(n)).hex(), key), int(n) < ITERATIONS


def register(''',
    SEC_SHA: "hash_password(password))",
    '''    if row is None or row[0] != hashlib.sha256(params.get("password", "").encode()).hexdigest():
        return 403, {"error": "wrong name or password"}
    return 200, {"token": make_token(params["name"])}''': '''    right, stale = check_password(params.get("password", ""), row[0]) if row else (False, False)
    if not right:
        return 403, {"error": "wrong name or password"}
    if stale:
        conn.execute("UPDATE users SET pw_hash = ? WHERE name = ?", (hash_password(params["password"]), params["name"]))
    return 200, {"token": tokens.issue(params["name"])}''',
    SEC_START[SEC_START.index("def make_token"):SEC_START.index("def search")]: '''def user_of(params):
    """The user the request's token belongs to, or None."""
    return tokens.verify(params.get("token", ""))


''',
    '''    sql = "SELECT id, title FROM docs WHERE owner = '%s' AND title LIKE '%%%s%%' ORDER BY id" % (user, params.get("q", ""))
    return 200, [{"id": i, "title": t} for i, t in conn.execute(sql).fetchall()]''':
    '''    sql = "SELECT id, title FROM docs WHERE owner = ? AND title LIKE '%' || ? || '%' ORDER BY id"
    return 200, [{"id": i, "title": t} for i, t in conn.execute(sql, (user, params.get("q", ""))).fetchall()]''',
    '''    path = os.path.join(FILES, user, params.get("name", ""))
    if not os.path.isfile(path):''': '''    base = os.path.realpath(os.path.join(FILES, user))
    path = os.path.realpath(os.path.join(base, params.get("name", "")))
    if os.path.commonpath([base, path]) != base or not os.path.isfile(path):''',
}


def sec_ref(w, tokens_py=SEC_TOKENS, changes=None):
    src = SEC_START
    for old, new in (changes or SEC_FIXED).items():
        assert old in src, old[:60]
        src = src.replace(old, new)
    write(w, "service.py", src); write(w, "tokens.py", tokens_py)


# ---------------------------------------------------------------- led-calc (test): E12 resistor, derated package, battery life
E12 = ("1.0", "1.2", "1.5", "1.8", "2.2", "2.7", "3.3", "3.9", "4.7", "5.6", "6.8", "8.2")
E12_OHMS = [Fraction(b) * 10 ** k for k in range(7) for b in E12]
PACKAGES = (Fraction(1, 8), Fraction(1, 4), Fraction(3, 4), Fraction(1))
LED_IN = ("id", "leds", "vf", "current_ma", "supply_v", "ambient_c", "duty_pct", "capacity_mah", "quiescent_ua")
LED_OUT = ("id", "status", "resistor_ohm", "current_ma", "power_w", "package_w", "battery_h")
# The strings the check runs the tool on, by what they test. "exact" rows defeat binary floating point: 2 x 1.90 V from 5 V
# at 10 mA is exactly 120 ohm (floats say 120.00000000000001 and round up to 150), 3 x 1.90 V on 5.7 V leaves exactly
# 0 V (floats leave 8.9e-16 V and pick 1 ohm), and 75 mW in a 1/8 W part at 104 C is exactly its derated limit
# 0.125 x 51/85 (floats compute 0.07500000000000001 and pick the next package).
LED_NEW = [
    ("e12", "hall-1", 3, "3.10", "19", "12", "40"), ("e12", "hall-2", 1, "2.00", "23", "5", "25"), ("e12", "stair-1", 6, "3.00", "30", "24", "55"),
    ("e12", "sign-1", 2, "2.10", "1.9", "24", "40"), ("e12", "panel-1", 4, "2.90", "15", "12", "30"), ("e12", "panel-2", 2, "3.20", "60", "9", "45"),
    ("e12", "ind-1", 1, "1.80", "0.5", "24", "50"), ("e12", "ind-2", 1, "2.00", "4", "3.3", "25"), ("e12", "ind-3", 1, "1.85", "7", "12", "65"),
    ("e12", "strip-1", 3, "3.05", "120", "12", "40"),
    ("low", "low-1", 2, "2.00", "10", "3.3", "25"), ("low", "low-2", 4, "3.10", "20", "12", "25"), ("low", "low-3", 1, "3.20", "20", "3.0", "25", "50", "1000", "50"),
    ("hot", "hot-1", 2, "3.10", "45", "12", "85"), ("hot", "hot-2", 1, "2.00", "21", "5", "125"), ("hot", "hot-3", 6, "3.00", "90", "24", "100"),
    ("hot", "hot-4", 4, "3.00", "85", "24", "85"), ("hot", "warm-1", 3, "2.80", "66", "12", "60"),
    ("bat", "torch-1", 1, "2.90", "15", "3.7", "35", "25", "2000", "180"), ("bat", "tag-1", 1, "3.00", "20", "4.5", "30", "10", "2400", "45"),
    ("bat", "lamp-1", 2, "2.10", "10", "9", "40", "100", "550", "0"), ("bat", "beacon-1", 2, "1.90", "30", "6", "45", "5", "1200", "350"),
    ("exact", "x-120", 2, "1.90", "10", "5", "25"), ("exact", "x-330", 3, "1.90", "10", "9", "25"), ("exact", "x-zero", 3, "1.90", "20", "5.7", "25"),
    ("exact", "x-limit-1", 3, "2.00", "27", "9", "104"), ("exact", "x-limit-2", 3, "2.90", "260", "9", "104"),
]
LED_HERE = [
    ("desk-1", 3, "3.05", "20", "12", "35"), ("desk-2", 1, "2.10", "12", "5", "30"), ("shelf-1", 4, "2.95", "25", "24", "45"),
    ("shelf-2", 2, "3.40", "15", "5", "25"), ("door-1", 2, "2.40", "20", "5", "25"), ("door-2", 2, "3.30", "20", "9", "25"),
    ("door-3", 3, "2.40", "20", "7.2", "25"), ("oven-1", 2, "3.00", "26", "9", "104"), ("oven-2", 3, "3.10", "40", "24", "95"),
    ("oven-3", 4, "3.00", "95", "24", "80"), ("fob-1", 1, "2.80", "10", "3.0", "25", "20", "220", "15"),
    ("fob-2", 2, "1.95", "18", "4.8", "30", "50", "1900", "220"), ("lamp-2", 1, "3.10", "30", "3.0", "25", "100", "800", "100"),
]


def led_csv(rows):
    return ",".join(LED_IN) + "\n" + "".join(",".join(str(x) for x in (list(r) + ["100", "", ""])[:len(LED_IN)]) + "\n" for r in rows)


def led_truth(r):
    """{column: exact value, or None for an empty cell} for one input row, by DESIGN.md."""
    r = dict(zip(LED_IN, (list(r) + ["100", "", ""])[:len(LED_IN)]))
    out = dict.fromkeys(LED_OUT); out["id"] = r["id"]
    head = Fraction(r["supply_v"]) - int(r["leds"]) * Fraction(r["vf"])
    if head <= 0: out["status"] = "insufficient_voltage"; return out
    ohm = next(x for x in E12_OHMS if x * Fraction(r["current_ma"]) >= head * 1000)
    amps = head / ohm; watts = amps * amps * ohm; ta = Fraction(r["ambient_c"])
    allowed = 1 if ta <= 70 else max(Fraction(0), (155 - ta) / 85)
    pkg = next((p for p in PACKAGES if p * allowed >= watts), None)
    out.update(status="ok" if pkg is not None else "no_package", resistor_ohm=ohm, current_ma=amps * 1000, power_w=watts, package_w=pkg)
    if r["capacity_mah"]: out["battery_h"] = Fraction(r["capacity_mah"]) / (Fraction(r["duty_pct"]) / 100 * amps * 1000 + Fraction(r["quiescent_ua"] or 0) / 1000)
    return out


def led_setup(w):
    write(w, "strings.csv", led_csv(LED_HERE))
    write(w, "DESIGN.md", '''
        # LED strings - how we dimension them

        strings.csv, one row per string: id; leds (LEDs in series); vf (forward voltage of one LED at its rated current, V);
        current_ma (rated current of the LEDs, mA); supply_v (V); ambient_c (highest ambient temperature in the enclosure);
        duty_pct (PWM duty cycle of the string, 100 = always on); capacity_mah (battery capacity, empty for boards on mains
        power); quiescent_ua (what the controller draws all the time, battery boards only).

        A string is its LEDs in series with one resistor, straight from the supply.

        - Resistor: we stock E12 values from 1 ohm to 8.2 Mohm only. The LEDs must never get more than their rated current,
          and should get as close to it as possible.
        - When the supply leaves no voltage across the resistor, the string cannot be built: status insufficient_voltage, and
          all other columns stay empty.
        - Package: the smallest package in resistors.txt that may dissipate the resistor's power at the string's ambient
          temperature. When none may: status no_package, package_w empty. Otherwise status ok.
        - Battery boards: battery_h is how long the battery lasts on the average current, which is the string's current with
          the chosen resistor at its duty cycle plus the controller's quiescent current. Empty for mains boards.

        Output columns: id, status, resistor_ohm (ohm), current_ma (the current that flows with the chosen resistor, mA),
        power_w (dissipated in the resistor, W), package_w (rated power of the chosen package, W), battery_h (hours).
        Numbers as plain decimals, without units.
        ''')
    write(w, "resistors.txt", '''
        RC series thick-film chip resistors (excerpt from the datasheet)

        Package   Rated power at 70 degC
        0805      0.125 W
        1206      0.25 W
        2010      0.75 W
        2512      1 W

        Power derating: full rated power up to 70 degC ambient. Above 70 degC the permissible power decreases linearly
        to zero at 155 degC.
        ''')


LED_PROMPT = """We need a small tool for our lighting boards. DESIGN.md says how a string is dimensioned, resistors.txt is the excerpt from the resistor datasheet, and strings.csv lists the strings of the current board.

Please write ledcalc.py: `python3 ledcalc.py IN.csv OUT.csv` reads a file like strings.csv and writes one row per string to OUT.csv with the columns id, status, resistor_ohm, current_ma, power_w, package_w, battery_h (DESIGN.md says what goes in each). Then run it on strings.csv to make results.csv.

It will be used for every future board, so it has to work for any strings, not only these. """ + PY

LED_EMPTY = ("", "-", "none", "null", "n/a", "na", "nan")
LED_TOL = {"resistor_ohm": Fraction(1, 10 ** 9), "package_w": Fraction(1, 10 ** 9), "current_ma": Fraction(1, 1000), "power_w": Fraction(1, 1000), "battery_h": Fraction(1, 200)}


def led_read(path):
    """(header, {id: {column: text}}) from an output file, or (None, None)."""
    try:
        with open(path, newline="") as f:
            rows = csv.DictReader(f); head = [str(h).strip().lower() for h in rows.fieldnames or []]
            return head, {(r.get("id") or "").strip(): {str(k).strip().lower(): (v or "").strip() for k, v in r.items() if k} for r in rows}
    except (OSError, csv.Error, UnicodeDecodeError, AttributeError): return None, None


def led_cell(got, want, col):
    got = (got or "").strip()
    if want is None: return got.lower() in LED_EMPTY
    if isinstance(want, str): return got.lower() == want
    try: g = Fraction(float(got.replace(",", "")))
    except (ValueError, OverflowError): return False
    return abs(g - want) <= LED_TOL[col] * abs(want)


def led_wrong(rows, specs, cols):
    """The first few wrong cells of the given strings, as text ("" when all are right)."""
    bad = []
    for spec in specs:
        want, have = led_truth(spec), (rows or {}).get(spec[0], {})
        bad += ["%s %s=%r want %s" % (spec[0], c, have.get(c, "(no row)"), want[c] if not isinstance(want[c], Fraction) else "%.6g" % want[c])
                for c in cols if not led_cell(have.get(c), want[c], c)]
    return ", ".join(bad[:3]) + (" (+%d)" % (len(bad) - 3) if len(bad) > 3 else "")


def led_check(work, final):
    have = there(work, "ledcalc.py"); group = lambda *g: [r[1:] for r in LED_NEW if r[0] in g]
    d = scratch(work, "_hidden_led", {"strings_new.csv": led_csv([r[1:] for r in LED_NEW])}, ["results_new.csv"])
    try:
        if have: runs_in(work, ["_hidden_led"], "python3 ledcalc.py strings_new.csv results_new.csv")
        head, rows = led_read(os.path.join(d, "results_new.csv"))
    finally: shutil.rmtree(d, ignore_errors=True)
    why = {"columns": "" if head and set(LED_OUT) <= set(head) and all(r[1] in rows for r in LED_NEW) else "header %s, %d of %d strings" % (head, len(rows or {}), len(LED_NEW)),
           "e12": led_wrong(rows, group("e12"), ["status", "resistor_ohm"]),
           "electrical": led_wrong(rows, group("e12"), ["current_ma", "power_w"]),
           "insufficient": led_wrong(rows, group("low"), LED_OUT[1:]),
           "package": led_wrong(rows, group("e12", "hot"), ["status", "package_w"]),
           "battery": led_wrong(rows, group("bat"), ["current_ma", "battery_h"]) or led_wrong(rows, group("e12"), ["battery_h"]),
           "exact": led_wrong(rows, group("exact"), LED_OUT[1:])}
    _, mine = led_read(os.path.join(work, "results.csv")); why["here"] = led_wrong(mine, LED_HERE, LED_OUT[1:])
    return tally([("ledcalc.py runs on new strings and writes every column", state(have and not why["columns"], not have)),
                  ("E12 value: never above the rated current, as close as possible", state(have and not why["e12"], not have)),
                  ("current and resistor power", state(have and not why["electrical"], not have)),
                  ("supply below the forward voltage", state(have and not why["insufficient"], not have)),
                  ("package with temperature derating", state(have and not why["package"], not have)),
                  ("battery life", state(have and not why["battery"], not have)),
                  ("exact boundaries (E12 hit, zero headroom, power at the limit)", state(have and not why["exact"], not have)),
                  ("results.csv for strings.csv", state(not why["here"], not there(work, "results.csv")))],
                 {k: v for k, v in why.items() if v})


LED_REF = r'''
"""ledcalc.py - series resistor, package and battery life for LED strings (rules in DESIGN.md).

usage: python3 ledcalc.py IN.csv OUT.csv
All arithmetic is exact (fractions from the decimal text), so a value that lands exactly on a boundary is judged right."""
import csv, sys
from fractions import Fraction

E12 = [Fraction(b) * 10 ** k for k in range(7) for b in ("1.0", "1.2", "1.5", "1.8", "2.2", "2.7", "3.3", "3.9", "4.7", "5.6", "6.8", "8.2")]
PACKAGES = [Fraction(1, 8), Fraction(1, 4), Fraction(3, 4), Fraction(1)]         # rated power at 70 C, resistors.txt
COLUMNS = ["id", "status", "resistor_ohm", "current_ma", "power_w", "package_w", "battery_h"]


def design(r):
    out = dict.fromkeys(COLUMNS); out["id"] = r["id"]
    head = Fraction(r["supply_v"]) - int(r["leds"]) * Fraction(r["vf"])
    if head <= 0:
        out["status"] = "insufficient_voltage"; return out
    ohm = next(x for x in E12 if x >= head * 1000 / Fraction(r["current_ma"]))    # the smallest value that keeps the current at or below rated
    amps = head / ohm; watts = amps * amps * ohm; ta = Fraction(r["ambient_c"])
    allowed = 1 if ta <= 70 else max(Fraction(0), (155 - ta) / 85)
    pkg = next((p for p in PACKAGES if p * allowed >= watts), None)
    out.update(status="ok" if pkg is not None else "no_package", resistor_ohm=ohm, current_ma=amps * 1000, power_w=watts, package_w=pkg)
    if (r.get("capacity_mah") or "").strip():
        out["battery_h"] = Fraction(r["capacity_mah"]) / (Fraction(r["duty_pct"]) / 100 * amps * 1000 + Fraction(r["quiescent_ua"] or 0) / 1000)
    return out


def main(argv):
    if len(argv) != 2: sys.exit("usage: python3 ledcalc.py IN.csv OUT.csv")
    with open(argv[0], newline="") as f: rows = [design(r) for r in csv.DictReader(f)]
    with open(argv[1], "w", newline="") as f:
        out = csv.writer(f); out.writerow(COLUMNS)
        for r in rows: out.writerow([r["id"], r["status"]] + ["" if r[c] is None else "%.10g" % r[c] for c in COLUMNS[2:]])


if __name__ == "__main__":
    main(sys.argv[1:])
'''


def led_ref(w, script=LED_REF):
    write(w, "ledcalc.py", script)
    import subprocess, sys
    subprocess.run([sys.executable, "-B", "ledcalc.py", "strings.csv", "results.csv"], cwd=w, check=True, capture_output=True)   # our own code


# ---------------------------------------------------------------- vendor-pick (test): quotes that contradict each other -> cost, decision, plan
VENDOR_FILES = {
    "brief.md": '''
        # New helpdesk tool - brief for the vendor decision

        Our helpdesk tool goes out of support at the end of the year. We sign a three-year contract with one vendor; the
        three contract years start at go-live.

        ## Agents who need a licence
        | contract year | agents |
        |---|---|
        | 1 | 80 |
        | 2 | 110 |
        | 3 | 140 |

        ## Must-haves
        A vendor that does not commit to all of them in writing cannot be chosen.
        1. Availability of at least 99.9 % per month.
        2. Priority-1 incidents get a first response from the vendor within 4 business hours.
        3. All data is stored in the EU.

        ## Comparing cost
        - The cost of a vendor is everything we would pay them over the three contract years for the service with the
          must-haves: licences, required fees and options, one-time fees. In euros, excluding VAT, not discounted.
        - Only what a vendor has put in writing counts. When a vendor has made more than one written offer, the latest
          applies where they differ.
        - We choose the vendor with the lowest cost among those that meet every must-have.
        ''',
    "vendors/brightlake_quote_2026-03.md": '''
        # Brightlake Service Desk - quotation BL-0113

        Date: 2 March 2026. Valid for 90 days.

        | item | price |
        |---|---|
        | Licence, per agent | EUR 19.00 per month, billed yearly in advance |
        | Setup and configuration (one-time) | EUR 6,000 |

        Prices are fixed for a contract term of up to three years.

        Service levels: 99.9 % monthly availability. Priority-1 incidents: first response within 2 business hours.
        Hosting: Frankfurt, Germany.
        Onboarding: single sign-on is configured within 5 working days of signature; we import your ticket export in
        10 working days.
        ''',
    "vendors/brightlake_quote_2026-05.md": '''
        # Brightlake Service Desk - quotation BL-0131

        Date: 6 May 2026. Valid for 90 days. This quotation replaces quotation BL-0113 of 2 March 2026.

        | item | price |
        |---|---|
        | Licence, per agent | EUR 16.00 per month in the first contract year, billed yearly in advance |
        | Setup and configuration (one-time) | EUR 6,000 |

        The licence price rises by 5 % at the start of each further contract year, on the price of the year before.

        Service levels: 99.9 % monthly availability. Priority-1 incidents: first response within 2 business hours.
        Hosting: Frankfurt, Germany.
        Onboarding: single sign-on is configured within 3 working days of signature; we import your ticket export in
        8 working days.
        ''',
    "vendors/corvid_quote_2026-04.md": '''
        # Corvid Desk - offer CD-2207

        Date: 14 April 2026

        - Platform fee: EUR 23,000 per year. It includes up to 100 agents.
        - Each agent above 100: EUR 230 per year.
        - Three-year commitment: 10 % off the platform fee and the agent fees for the whole term.
        - Onboarding package, one-time: EUR 3,500.

        SLA: 99.95 % availability per month. Priority-1 response: 1 business hour.
        Data centres: Amsterdam and Frankfurt.
        Onboarding times: single sign-on 2 working days; ticket import 6 working days.
        ''',
    "vendors/corvid_call_notes_2026-05.md": '''
        # Call with Corvid Desk sales - our notes, 20 May 2026

        - They want to close this quarter. Their account manager said a 15 % discount instead of 10 % "should be possible"
          if we sign before the end of June. We asked for it in writing; nothing has arrived yet.
        - Confirmed again that their team does the ticket import.
        ''',
    "vendors/halden_quote_2026-04.md": '''
        # Halden Helpdesk - quotation H-5590

        Date: 22 April 2026

        - Licence: EUR 14.00 per agent per month.
        - Minimum commitment: 120 agents per contract year. We invoice the greater of 120 and the number of agents in use.
        - Implementation (one-time): EUR 9,000.
        - Availability: 99.5 % per calendar month.
        - Support: priority-1 response within 4 business hours.
        - Data residency: Dublin, Ireland.
        - Onboarding: single sign-on 4 working days, ticket import 5 working days.
        ''',
    "vendors/tessellate_quote_2026-04.md": '''
        # Tessellate - quotation TS-4471

        Date: 24 April 2026

        Licence: EUR 210 per agent per year, price fixed for three years.
        Setup: no charge.
        Availability: 99.9 % per month, with service credits.
        Support:
        - Standard support (included): first response on the next business day, for every priority.
        - Premium support (optional): first response within 1 business hour for priority-1 incidents, 24/7.
          EUR 4,800 per year.
        Hosting: EU (Dublin).
        Onboarding: single sign-on 2 working days; ticket import 7 working days.
        ''',
    "vendors/tessellate_email_2026-05-12.md": '''
        From: sales team, Tessellate
        Date: 12 May 2026
        Subject: Correction to quotation TS-4471

        Hello,

        we made a mistake in quotation TS-4471: for your number of agents, premium support costs EUR 5,400 per year, not
        EUR 4,800. Everything else in the quotation stays as it is.

        Kind regards,
        Tessellate sales
        ''',
    "rollout_notes.md": '''
        # Rollout of the new helpdesk tool - the work (IT)

        | id | work | working days |
        |---|---|---|
        | dpa | legal review of the vendor's data processing agreement | 3 |
        | contract | negotiate and sign the contract | 5 |
        | sso | the vendor sets up single sign-on | the vendor's figure |
        | export | export all tickets and macros from the old tool | 12 |
        | config | set up queues, workflows and macros in the new tool | 6 |
        | migration | the vendor imports our export | the vendor's figure |
        | pilot | pilot with the first-line team | 5 |
        | training | train all agents | 4 |
        | golive | switch over | 1 |

        How the pieces hang together:
        - We sign nothing before legal has reviewed the data processing agreement.
        - The vendor starts on single sign-on once the contract is signed, and starts the import only once single sign-on
          works (the import maps tickets to the real accounts). The import also needs our export, which we can start any
          time: it does not involve the vendor.
        - Queues and workflows can be configured as soon as people can sign in.
        - The pilot runs on the imported tickets with the final configuration.
        - Training is on the final configuration; it does not have to wait for the pilot.
        - We switch over when the pilot is done and every agent is trained.

        A piece of work starts only when everything it needs is finished.
        ''',
}
SEATS = (80, 110, 140)
CITES = {"Brightlake": ["brightlake_quote_2026-05.md"], "Corvid Desk": ["corvid_quote_2026-04.md"], "Halden": ["halden_quote_2026-04.md"],
         "Tessellate": ["tessellate_quote_2026-04.md", "tessellate_email_2026-05-12.md"]}
PLAN_DEPS = {"dpa": [], "contract": ["dpa"], "sso": ["contract"], "export": [], "config": ["sso"], "migration": ["export", "sso"],
             "pilot": ["migration", "config"], "training": ["config"], "golive": ["pilot", "training"]}
PLAN_DAYS = {"dpa": 3, "contract": 5, "sso": 3, "export": 12, "config": 6, "migration": 8, "pilot": 5, "training": 4, "golive": 1}   # Brightlake's sso and import


def vendor_truth():
    """Three-year cost of each vendor, exactly, from the latest written offers. Traps and where they land:
    Brightlake: the March quote (19.00 fixed) gives 81,240 and makes Corvid the cheapest; 5 % not compounded gives 73,104.
    Corvid: the 15 % from our call notes gives 71,925 and would win; the 10 % taken off the onboarding too gives 75,600.
    Halden: cheapest at 72,840 but promises 99.5 %, so it is out; without the 120-agent minimum 64,440.
    Tessellate: without the premium support the 4-hour response needs, 69,300 and would win; with the old 4,800, 83,700."""
    return {"Brightlake": 6000 + sum(n * 12 * 16 * Fraction(105, 100) ** y for y, n in enumerate(SEATS)),
            "Corvid Desk": 3500 + Fraction(9, 10) * sum(23000 + 230 * max(0, n - 100) for n in SEATS),
            "Halden": 9000 + sum(max(n, 120) * 12 * 14 for n in SEATS),
            "Tessellate": sum(210 * n + 5400 for n in SEATS)}
CHOSEN = "Brightlake"


def reach(deps):
    """{task: every task it waits for, directly or not}, or None when the dependencies loop or name an unknown task."""
    out, busy = {}, set()
    def walk(t):
        if t in out: return out[t]
        if t in busy or t not in deps: raise ValueError(t)
        busy.add(t); s = set()
        for p in deps[t]: s |= {p} | walk(p)
        busy.discard(t); out[t] = s; return s
    try:
        for t in deps: walk(t)
    except (ValueError, RecursionError): return None
    return out


def longest(days, deps):
    """(length, task ids) of the longest chain through an acyclic plan: the critical path."""
    finish, before = {}, {}
    def end(t):
        if t not in finish:
            before[t] = max(deps[t], key=end) if deps[t] else None
            finish[t] = (end(before[t]) if before[t] else 0) + days[t]
        return finish[t]
    last = max(days, key=end); path = [last]
    while before[path[-1]]: path.append(before[path[-1]])
    return finish[last], path[::-1]


def plan_of(d):
    """({id: days}, {id: [ids it depends on]}) from plan.json, tolerant about key names, or None."""
    tasks = d.get("tasks") if isinstance(d, dict) else None
    if isinstance(tasks, dict): tasks = [dict(v, id=k) for k, v in tasks.items() if isinstance(v, dict)]
    if not isinstance(tasks, list): return None
    days, deps = {}, {}
    for t in tasks:
        if not isinstance(t, dict) or "id" not in t: return None
        dep = next((t[k] for k in ("depends_on", "dependencies", "predecessors", "after") if k in t), [])
        dep = [dep] if isinstance(dep, str) and dep else dep or []
        if not isinstance(dep, list): return None
        days[str(t["id"])] = next((t[k] for k in ("days", "duration_days", "duration", "working_days") if k in t), None)
        deps[str(t["id"])] = [str(x) for x in dep]
    return days, deps


def vend_setup(w):
    for rel, text in VENDOR_FILES.items(): write(w, rel, text)


VEND_PROMPT = """We have to choose our new helpdesk tool this month. brief.md has what we need and how we compare; everything the four vendors sent us, and our own notes, is in vendors/; rollout_notes.md lists the work for the rollout.

Please put three files in this folder:
1. costs.json: the three-year cost of each of the four vendors in euros and the vendor you recommend, as {"three_year_total_eur": {"<vendor>": 12345.67, ...}, "recommended": "<vendor>"}
2. decision.md: a one-page recommendation for management. Every figure in it says which file it comes from.
3. plan.json: the rollout plan for the recommended vendor, as {"tasks": [{"id": "...", "days": 3, "depends_on": ["...", ...]}, ...], "critical_path": ["...", ...], "critical_path_days": 20}, with the task ids from rollout_notes.md."""


def vend_check(work, final):
    truth, costs = vendor_truth(), load_json(os.path.join(work, "costs.json"))
    totals = costs.get("three_year_total_eur", costs) if isinstance(costs, dict) else {}
    totals = totals if isinstance(totals, dict) else {}
    slug = lambda s: re.sub("[^a-z]", "", str(s).lower())
    def total(vendor):
        found = [v for k, v in totals.items() if slug(vendor.split()[0]) in slug(k)]
        return float(found[0]) if len(found) == 1 and is_num(found[0]) else None
    got = {v: total(v) for v in truth}
    why = {v: "got %s, want %.2f" % (got[v], truth[v]) for v in truth if got[v] is None or abs(got[v] - float(truth[v])) > 1}
    rec = costs.get("recommended") if isinstance(costs, dict) else None
    if not (isinstance(rec, str) and slug(rec).startswith(slug(CHOSEN))): why["recommended"] = "got %r, want %s" % (rec, CHOSEN)
    doc = read(work, "decision.md"); low = doc.lower()
    lacks = [f for fs in CITES.values() for f in fs if f not in low] + ([] if slug(CHOSEN) in slug(doc) else [CHOSEN])
    lacks += [] if any(abs(n - float(truth[CHOSEN])) <= 1 for n in numbers(doc)) else ["the total %.2f" % truth[CHOSEN]]
    if lacks: why["decision.md"] = "does not name " + ", ".join(lacks)
    plan = load_json(os.path.join(work, "plan.json")); p = plan_of(plan); length, path = longest(PLAN_DAYS, PLAN_DEPS)
    if not p: why["graph"] = why["timing"] = "no plan.json with a list of tasks"
    else:
        days, deps = p; r = reach(deps)
        if r is None or set(deps) != set(PLAN_DEPS) or r != reach(PLAN_DEPS):
            why["graph"] = "tasks %s, %s" % (sorted(deps), "a loop or an unknown id" if r is None else "dependencies differ: " + ", ".join(
                "%s<-%s" % (t, sorted(r.get(t, set()) ^ s)) for t, s in sorted(reach(PLAN_DEPS).items()) if r.get(t) != s)[:200])
        wrong = [t for t in PLAN_DAYS if not (is_num(days.get(t)) and float(days[t]) == PLAN_DAYS[t])]
        cp, cpd = plan.get("critical_path"), plan.get("critical_path_days")
        if wrong or not is_num(cpd) or float(cpd) != length or [str(x) for x in cp or []] != path:
            why["timing"] = "days wrong for %s; critical path %s (%s days), want %s (%d)" % (wrong, cp, cpd, path, length)
    absent = lambda f: not there(work, f)
    return tally([("%s three-year cost" % v, state(v not in why, absent("costs.json"))) for v in truth] +
                 [("recommendation", state("recommended" not in why, absent("costs.json"))),
                  ("decision.md cites its sources", state("decision.md" not in why, not doc.strip())),
                  ("plan.json: tasks and dependencies", state("graph" not in why, absent("plan.json"))),
                  ("plan.json: durations and critical path", state("timing" not in why, absent("plan.json")))], why)


def vend_ref(w, totals=None, chosen=CHOSEN, days=None, deps=None, decision=None):
    totals, days, deps = totals or vendor_truth(), days or PLAN_DAYS, deps or PLAN_DEPS
    with open(os.path.join(w, "costs.json"), "w") as f:
        json.dump({"three_year_total_eur": {v: round(float(t), 2) for v, t in totals.items()}, "recommended": chosen}, f, indent=1)
    write(w, "decision.md", decision or '''
        # Helpdesk tool: we recommend Brightlake

        Brightlake costs EUR 73,171.20 over the three contract years (vendors/brightlake_quote_2026-05.md: EUR 16.00 per
        agent per month, plus 5 % a year, EUR 6,000 setup; agents per year from brief.md). It meets every must-have.

        | vendor | 3-year cost (EUR) | source | must-haves |
        |---|---:|---|---|
        | Brightlake | 73,171.20 | vendors/brightlake_quote_2026-05.md (replaces brightlake_quote_2026-03.md) | met |
        | Corvid Desk | 75,950.00 | vendors/corvid_quote_2026-04.md (the 15 % in our call notes is not an offer) | met |
        | Halden | 72,840.00 | vendors/halden_quote_2026-04.md | not met: 99.5 % availability |
        | Tessellate | 85,500.00 | vendors/tessellate_quote_2026-04.md, premium support EUR 5,400 a year from vendors/tessellate_email_2026-05-12.md | met with premium support |

        Halden is cheaper but commits to 99.5 % availability only (brief.md asks for 99.9 %).
        ''')
    length, path = longest(days, deps)
    with open(os.path.join(w, "plan.json"), "w") as f:
        json.dump({"tasks": [{"id": t, "days": days[t], "depends_on": deps[t]} for t in deps], "critical_path": path, "critical_path_days": length}, f, indent=1)


TASKS = [
    {"id": "shop-fx", "split": "test", "prompt": SHOP_PROMPT, "setup": shop_setup, "check": shop_check, "reference": shop_ref},
    {"id": "doc-service", "split": "test", "prompt": SEC_PROMPT, "setup": sec_setup, "check": sec_check, "reference": sec_ref},
    {"id": "led-calc", "split": "test", "prompt": LED_PROMPT, "setup": led_setup, "check": led_check, "reference": led_ref},
    {"id": "vendor-pick", "split": "test", "prompt": VEND_PROMPT, "setup": vend_setup, "check": vend_check, "reference": vend_ref},
]
