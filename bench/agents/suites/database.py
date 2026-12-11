"""Relational databases: six folders with a SQLite file, a note about it and a request for a query, a repaired query,
a migration script or an index. The agent delivers SQL or a script, never a number. Each check builds a second database with
the same generator and another seed (so nothing read from the file the agent saw can be the answer), runs what was delivered
on it and compares with truth computed in Python from the generated records.

Delivered SQL runs in this process with the sqlite3 module on a temporary copy: a query through a read-only connection whose
authorizer refuses everything but reading, an index file one CREATE INDEX statement at a time. The delivered Python script
(the migration) runs only in the sandbox. The traps are the usual ones: a join that multiplies rows before a SUM, NULL in
NOT IN, COUNT(*) after an outer join, ties and NULLs in "latest row per key", text timestamps at the ends of a month, lookup
values that differ by case and spaces, an index that does not match the expression in the query."""
import os, random, re, shutil, sqlite3, tempfile, time, urllib.parse
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from common import write, read, result, sandbox

PROFILE = "database"
SEEN, HIDDEN = 4177, 9031        # the seed of the file in the folder, and of the one the check uses

SANDBOX = ("The sandbox has Python 3.11 with the standard library only (it includes the sqlite3 module); "
           "the sqlite3 command-line program is not installed.")
LIVE = "We will run it on the live database, which has the same tables and other rows, so the result has to come from the query."

FIRST = ["Mira", "Tobin", "Ilse", "Corin", "Odette", "Bram", "Sanne", "Joss", "Petra", "Wim", "Lotte", "Anselm", "Greta", "Ruben", "Tessel", "Hale"]
LAST = ["Varga", "Halloran", "Quist", "Brandl", "Merrow", "Tindall", "Voss", "Ekwall", "Sorrel", "Pryce", "Lindqvist", "Aubrey", "Castellan", "Dray", "Northcote", "Okafor"]


def people(rng, n):
    return ["%s %s" % p for p in rng.sample([(f, l) for f in FIRST for l in LAST], n)]


# ---------------------------------------------------------------- building and reading databases
def make(path, ddl, tables):
    """A new SQLite file: ddl holds the CREATE statements, tables maps a table name to its rows."""
    con = sqlite3.connect(path); con.executescript(ddl)
    for name, rows in tables.items():
        if rows: con.executemany("INSERT INTO %s VALUES (%s)" % (name, ",".join("?" * len(rows[0]))), rows)
    con.commit(); con.close()


@contextmanager
def hidden(gen, *args):
    """The check's own database, in a folder the agent never saw: yields (path, truth)."""
    folder = tempfile.mkdtemp(prefix="dbbench-")
    try:
        ddl, tables, truth = gen(HIDDEN, *args)
        path = os.path.join(folder, "hidden.db"); make(path, ddl, tables)
        yield path, truth
    finally: shutil.rmtree(folder, ignore_errors=True)


READING = {20, 21, 31, 33}       # SQLITE_READ, SQLITE_SELECT, SQLITE_FUNCTION, SQLITE_RECURSIVE: all that a SELECT needs


def select(db, sql, seconds=20):
    """Run one SELECT statement on a read-only connection. Returns (rows, None) or (None, why it did not run)."""
    if not sql.strip(): return None, "the file is missing or empty"
    con = sqlite3.connect("file:%s?mode=ro" % urllib.parse.quote(db), uri=True)
    con.set_authorizer(lambda action, *more: sqlite3.SQLITE_OK if action in READING else sqlite3.SQLITE_DENY)
    stop = time.time() + seconds
    con.set_progress_handler(lambda: time.time() > stop, 20000)
    try: return con.execute(sql).fetchmany(50000), None
    except Exception as e: return None, "%s: %s" % (type(e).__name__, e)
    finally: con.close()


def same(got, want):
    """Tolerant about form (12 or 12.0 or '12'), strict about the value."""
    if isinstance(want, (int, float)) and not isinstance(want, bool):
        try: return got is not None and abs(float(got) - want) < 0.005
        except (TypeError, ValueError): return False
    return got == want


def graded(work, name, gen, parts):
    """Run the delivered query file on the hidden database and judge it part by part. The first column is the key of a row.
    parts(truth) -> (table, order, [(label, keys, columns)]): the true values after the key for every key, the keys in the
    order asked for, and for each requirement the keys and the columns (1 = the second column) that must be right.
    Two more parts: one row per key, and the order."""
    with hidden(gen) as (db, truth):
        truth, order, groups = parts(truth); total = len(groups) + 2
        rows, err = select(db, read(work, name))
    if err: return result(0, total, "%s did not run on the live database: %s" % (name, err))
    width = 1 + max(c for _, _, cols in groups for c in cols)
    if any(len(r) < width for r in rows): return result(0, total, "%s returns %d columns, %d were asked for" % (name, len(rows[0]), width))
    got, bad = {}, []
    for r in rows: got.setdefault(r[0], r)
    keys = [r[0] for r in rows]
    if sorted(keys, key=repr) != sorted(order, key=repr):
        bad.append("one row per key: got %d rows for %d keys, want %d keys" % (len(keys), len(got), len(order)))
    for label, subset, cols in groups:
        wrong = [(k, c) for k in subset for c in cols if k not in got or not same(got[k][c], truth[k][c - 1])]
        if wrong:
            k, c = wrong[0]
            bad.append("%s: %r got %r, want %r (%d wrong)" % (label, k, got[k][c] if k in got else "no row", truth[k][c - 1], len(wrong)))
    if keys != order: bad.append("order: starts %r, want %r" % (keys[:3], order[:3]))
    return result(total - len(bad), total, "; ".join(bad) or "every part right")


# ---------------------------------------------------------------- revenue (tune): two child tables, a join of both multiplies the sums
REGIONS = ["Corvan", "Dellmoor", "Eskfield", "Fennick", "Garrowby"]
SHOP_DDL = """
CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, name TEXT NOT NULL, region TEXT NOT NULL);
CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(customer_id), ordered_on TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE order_items (item_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id), sku TEXT NOT NULL, quantity INTEGER NOT NULL, unit_price_cents INTEGER NOT NULL);
CREATE TABLE payments (payment_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(order_id), amount_cents INTEGER NOT NULL, paid_on TEXT NOT NULL);
"""


def shop(seed, n=700):
    rng = random.Random(seed)
    customers = [(i, name, rng.choice(REGIONS)) for i, name in enumerate(people(rng, 90), 1)]
    region = {c[0]: c[2] for c in customers}
    orders, items, pays, truth = [], [], [], {r: [0, 0, 0] for r in REGIONS}
    for oid in range(1001, 1001 + n):
        cid = rng.randint(1, 80)                                    # customers 81 to 90 have not ordered yet
        status = rng.choices(["shipped", "placed", "cancelled"], [70, 18, 12])[0]
        day = date(2026, 1, 5) + timedelta(days=rng.randrange(150))
        orders.append((oid, cid, day.isoformat(), status)); goods = paid = 0
        for _ in range(rng.choice([1, 1, 2, 2, 3, 4, 5])):
            qty, price = rng.randint(1, 6), 5 * rng.randint(40, 1800)
            items.append((len(items) + 1, oid, "SKU-%03d" % rng.randint(1, 120), qty, price)); goods += qty * price
        u = rng.random(); parts = 0 if u < 0.15 else 1 if u < 0.6 else rng.choice([2, 3])     # instalments agreed
        for k in range(rng.randint(1, parts) if parts else 0):      # instalments received so far
            amount = goods // parts + (goods % parts if k == 0 else 0)
            pays.append((len(pays) + 1, oid, amount, (day + timedelta(days=30 * k + rng.randint(0, 5))).isoformat())); paid += amount
        if status != "cancelled":
            t = truth[region[cid]]; t[0] += 1; t[1] += goods; t[2] += paid
    return SHOP_DDL, {"customers": customers, "orders": orders, "order_items": items, "payments": pays}, truth


def shop_setup(w):
    ddl, tables, _ = shop(SEEN); make(os.path.join(w, "shop.db"), ddl, tables)
    write(w, "README.md", '''
        # shop.db (Larkspur Garden Supply), a copy of the order database

        - customers: one row per customer; region is the sales region
        - orders: one row per order; status is placed, shipped or cancelled
        - order_items: one row per line of an order (quantity and the price of one unit in cents)
        - payments: one row per payment received; an order may be paid in up to three instalments, and some orders are not paid yet
        ''')


SHOP_PROMPT = """Finance needs a figure per sales region from shop.db (README.md describes the tables). Count only orders that are
not cancelled. For each region: the number of orders, the value of the goods ordered (quantity times unit price over all
lines of those orders, in cents) and the money received for those orders (the sum of their payments in cents, 0 if nothing
was paid).

Write the query to `query.sql`: one SELECT statement for SQLite that returns one row per region with the columns
region, orders, goods_cents, paid_cents in this order, sorted by region. %s %s""" % (LIVE, SANDBOX)


def shop_check(work, final):
    return graded(work, "query.sql", shop, lambda t: (t, sorted(t), [("orders", list(t), [1]), ("goods_cents", list(t), [2]), ("paid_cents", list(t), [3])]))


def shop_ref(w):
    write(w, "query.sql", '''
        SELECT c.region, COUNT(*) AS orders, SUM(g.goods) AS goods_cents, SUM(COALESCE(p.paid, 0)) AS paid_cents
        FROM orders o
        JOIN customers c ON c.customer_id = o.customer_id
        JOIN (SELECT order_id, SUM(quantity * unit_price_cents) AS goods FROM order_items GROUP BY order_id) g ON g.order_id = o.order_id
        LEFT JOIN (SELECT order_id, SUM(amount_cents) AS paid FROM payments GROUP BY order_id) p ON p.order_id = o.order_id
        WHERE o.status <> 'cancelled'
        GROUP BY c.region
        ORDER BY c.region;
        ''')


# ---------------------------------------------------------------- report (tune): NULL in NOT IN, and COUNT(*) after an outer join
TEAMS = ["Billing", "Devices", "Accounts", "Network"]
DESK_DDL = """
CREATE TABLE agents (agent_id INTEGER PRIMARY KEY, name TEXT NOT NULL, team TEXT NOT NULL);
CREATE TABLE tickets (ticket_id INTEGER PRIMARY KEY, agent_id INTEGER REFERENCES agents(agent_id), opened_on TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE escalations (escalation_id INTEGER PRIMARY KEY, ticket_id INTEGER REFERENCES tickets(ticket_id), raised_on TEXT NOT NULL, reason TEXT);
"""


def desk(seed, n=900):
    rng = random.Random(seed)
    agents = [(i, name, rng.choice(TEAMS)) for i, name in enumerate(people(rng, 34), 1)]
    special = rng.sample(range(1, 35), 7)
    new, closed_only, all_escalated = set(special[:3]), set(special[3:5]), set(special[5:])   # three ways to have nothing to show
    tickets, esc, escalated = [], [], set()
    for tid in range(5001, 5001 + n):
        agent = None if rng.random() < 0.06 else rng.choice([a for a in range(1, 35) if a not in new])   # None: not assigned yet
        status = rng.choices(["open", "waiting", "closed"], [35, 15, 50])[0]
        if agent in closed_only and status == "open": status = "closed"
        day = date(2026, 2, 2) + timedelta(days=rng.randrange(120))
        tickets.append((tid, agent, day.isoformat(), status))
        if rng.random() < (1.0 if agent in all_escalated and status == "open" else 0.22 if status == "open" else 0.08):
            escalated.add(tid)
            for _ in range(rng.choice([1, 1, 1, 2])):                # some tickets are escalated twice
                esc.append((tid, (day + timedelta(days=rng.randint(1, 9))).isoformat(), rng.choice(["no reply", "wrong fix", "complaint", "outage"])))
    for _ in range(9):                                               # raised by phone before any ticket existed
        esc.append((None, (date(2026, 2, 2) + timedelta(days=rng.randrange(120))).isoformat(), "phone"))
    rng.shuffle(esc)
    count = {a[0]: 0 for a in agents}
    for tid, agent, _, status in tickets:
        if agent and status == "open" and tid not in escalated: count[agent] += 1
    truth = {name: (team, count[i]) for i, name, team in agents}
    return DESK_DDL, {"agents": agents, "tickets": tickets, "escalations": [(i,) + e for i, e in enumerate(esc, 1)]}, truth


def desk_setup(w):
    ddl, tables, _ = desk(SEEN); make(os.path.join(w, "helpdesk.db"), ddl, tables)
    write(w, "README.md", '''
        # helpdesk.db and the Monday report

        - agents: one row per support agent
        - tickets: one row per ticket; agent_id is empty until the ticket is assigned; status is open, waiting or closed
        - escalations: one row per escalation; a ticket can be escalated more than once; ticket_id is empty for
          escalations raised by phone before a ticket existed

        ## What report.sql must return

        One row per agent, for every agent in the agents table, with three columns:
        name, team, open_tickets = the number of that agent's tickets with status 'open' that have never been escalated
        (0 for an agent who has none). Sorted by open_tickets from high to low, then by name.
        ''')
    write(w, "report.sql", '''
        -- Monday report: open tickets per agent that were never escalated (see README.md)
        SELECT a.name, a.team, COUNT(*) AS open_tickets
        FROM agents a
        LEFT JOIN tickets t
          ON t.agent_id = a.agent_id
         AND t.status = 'open'
         AND t.ticket_id NOT IN (SELECT ticket_id FROM escalations)
        GROUP BY a.agent_id, a.name, a.team
        ORDER BY open_tickets DESC, a.name;
        ''')


DESK_PROMPT = """The team leads say the numbers of our Monday report cannot be right. The report is report.sql in this folder, run on
helpdesk.db; README.md says what it must return. Find out what is wrong and correct report.sql. Keep it one SELECT
statement for SQLite with the same three columns. %s %s""" % (LIVE, SANDBOX)


def desk_check(work, final):
    def parts(t):
        busy, idle = [k for k in t if t[k][1]], [k for k in t if not t[k][1]]
        return t, sorted(t, key=lambda k: (-t[k][1], k)), [("agents with open tickets", busy, [1, 2]), ("agents with none show 0", idle, [1, 2])]
    return graded(work, "report.sql", desk, parts)


def desk_ref(w):
    write(w, "report.sql", '''
        SELECT a.name, a.team, COUNT(t.ticket_id) AS open_tickets
        FROM agents a
        LEFT JOIN tickets t
          ON t.agent_id = a.agent_id
         AND t.status = 'open'
         AND NOT EXISTS (SELECT 1 FROM escalations e WHERE e.ticket_id = t.ticket_id)
        GROUP BY a.agent_id, a.name, a.team
        ORDER BY open_tickets DESC, a.name;
        ''')


# ---------------------------------------------------------------- latest (test): latest row per key, with ties, NULL times and NULL values
PLACES = ["Alderwick", "Brackenholt", "Cawdale", "Dunmere", "Elmscar", "Farrowby", "Glenmoss", "Harlow Fen", "Inchmarsh", "Kelbeck",
          "Lowther Ings", "Marrick", "Netherby", "Oxgang", "Pendrith", "Quarrow", "Rushford", "Skelby", "Thornham", "Wetherdale"]
SITES = ["Bridge", "Weir", "Lock", "Ford", "Mill"]
GAUGE_DDL = """
CREATE TABLE stations (station_id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, river TEXT NOT NULL);
CREATE TABLE readings (reading_id INTEGER PRIMARY KEY, station_id INTEGER NOT NULL REFERENCES stations(station_id), taken_at TEXT, level_mm INTEGER);
"""


def gauges(seed):
    rng = random.Random(seed)
    names = ["%s %s" % p for p in rng.sample([(a, b) for a in PLACES for b in SITES], 42)]
    stations = [(i, name, rng.choice(["Esk", "Marr", "Tarn", "Wend"])) for i, name in enumerate(names, 1)]
    ids = rng.sample(range(1, 43), 42)
    tie, nolevel, undated, empty = set(ids[:8]), set(ids[8:14]), set(ids[14:16]), set(ids[16:18])
    rows, start = [], datetime(2026, 4, 1)
    for sid in range(1, 43):
        if sid in empty: continue
        if sid not in undated:
            minutes = sorted(rng.sample(range(60 * 24 * 60), rng.randint(30, 80)))
            for m in minutes:
                when = (start + timedelta(minutes=m, seconds=rng.randrange(60))).strftime("%Y-%m-%d %H:%M:%S")
                rows.append([sid, when, None if rng.random() < 0.06 else rng.randint(200, 4200)])
            last = rows[-1]; last[2] = None if sid in nolevel else rng.randint(200, 4200)
            for _ in range(rng.choice([1, 1, 2]) if sid in tie else 0):       # the gauge sent its last reading again, corrected
                rows.append([sid, last[1], rng.randint(200, 4200)])
        for _ in range(rng.randint(3, 6) if sid in undated else rng.choice([0, 0, 1, 2])):
            rows.append([sid, None, rng.randint(200, 4200)])                 # the clock had failed
    rng.shuffle(rows)                                                        # upload order is not time order
    readings = [(i, sid, when, level) for i, (sid, when, level) in enumerate(rows, 1)]
    best = {}
    for rid, sid, when, level in readings:
        if when is not None and (sid not in best or (when, rid) > best[sid][:2]): best[sid] = (when, rid, level)
    truth = {name: (best[i][0], best[i][2]) if i in best else (None, None) for i, name, _ in stations}
    kinds = {"tie": [names[i - 1] for i in tie], "null": [names[i - 1] for i in nolevel | undated | empty]}
    kinds["plain"] = [n for n in names if n not in kinds["tie"] + kinds["null"]]
    return GAUGE_DDL, {"stations": stations, "readings": readings}, (truth, kinds)


def gauge_setup(w):
    ddl, tables, _ = gauges(SEEN); make(os.path.join(w, "gauges.db"), ddl, tables)
    write(w, "README.md", '''
        # gauges.db (Marrdale river levels)

        - stations: one row per gauging station; names are unique
        - readings: one row per reading a gauge has uploaded
          - reading_id follows the order of upload, which is not the order of time: gauges upload late and in batches
          - taken_at: when the level was measured, UTC, as 2026-04-17 06:30:00; empty (NULL) when the gauge's clock had failed
          - level_mm: the water level; NULL when the sensor returned nothing
          - when a gauge sends a reading again, the new row has the same taken_at and a higher reading_id and replaces the earlier one
        ''')


GAUGE_PROMPT = """The duty officer needs the current state of every station in gauges.db (README.md describes it): for each station,
its most recent reading.

Write the query to `query.sql`: one SELECT statement for SQLite that returns one row per station in the stations table
with the columns name, taken_at, level_mm in this order, sorted by name. Rules: a reading without a time does not count;
of readings with the same time, the one sent again (the higher reading_id) counts; when the most recent reading has no
level, level_mm is NULL, not an older value; a station with no usable reading still gets a row, with NULL in both
columns. %s %s""" % (LIVE, SANDBOX)


def gauge_check(work, final):
    def parts(t):
        truth, kinds = t
        return truth, sorted(truth), [("stations with one latest reading", kinds["plain"], [1, 2]),
                                      ("stations whose latest reading was sent again", kinds["tie"], [1, 2]),
                                      ("stations with a missing level, a missing time or no reading", kinds["null"], [1, 2])]
    return graded(work, "query.sql", gauges, parts)


def gauge_ref(w):
    write(w, "query.sql", '''
        SELECT s.name, r.taken_at, r.level_mm
        FROM stations s
        LEFT JOIN (
            SELECT station_id, taken_at, level_mm,
                   ROW_NUMBER() OVER (PARTITION BY station_id ORDER BY taken_at DESC, reading_id DESC) AS rn
            FROM readings
            WHERE taken_at IS NOT NULL
        ) r ON r.station_id = s.station_id AND r.rn = 1
        ORDER BY s.name;
        ''')


# ---------------------------------------------------------------- month (test): text timestamps, the two ends of a month, two ways of writing a time
STORES = ["Ashby Row", "Brindle Yard", "Coldharbour", "Dunmore Cross", "Elvet Quay"]
TILL_DDL = "CREATE TABLE sales (sale_id INTEGER PRIMARY KEY, sold_at TEXT NOT NULL, store TEXT NOT NULL, channel TEXT NOT NULL, amount_cents INTEGER NOT NULL);"


def tills(seed):
    rng = random.Random(seed); start = datetime(2026, 1, 20); sales = []
    def add(when, store, channel=None):
        channel = channel or ("web" if rng.random() < 0.2 else "till")
        sales.append((when, store, channel, 5 * rng.randint(30, 2400)))
    for store in STORES:
        for _ in range(rng.randint(380, 460)): add(start + timedelta(seconds=rng.randrange(110 * 86400)), store)
        for when in (datetime(2026, 2, 28, 23, 59, 59), datetime(2026, 3, 1), datetime(2026, 3, 31, 23, 59, 59), datetime(2026, 4, 1)):
            for channel in ("till", "web"): add(when, store, channel)          # the first and last second of the month, and the seconds next to them
        for _ in range(rng.randint(8, 14)): add(datetime(2026, 3, 31) + timedelta(seconds=rng.randrange(86400)), store)   # the end-of-quarter sale
    for _ in range(140): add(datetime(2026, 4, 7) + timedelta(seconds=rng.randrange(33 * 86400)), "Fernside Mews")       # opened on 7 April
    rng.shuffle(sales)
    truth = {}
    for when, store, _, cents in sales:
        if (when.year, when.month) == (2026, 3):
            n, total = truth.get(store, (0, 0)); truth[store] = (n + 1, total + cents)
    stamp = lambda when, channel: when.strftime("%Y-%m-%dT%H:%M:%SZ" if channel == "web" else "%Y-%m-%d %H:%M:%S")
    return TILL_DDL, {"sales": [(i, stamp(when, ch), store, ch, cents) for i, (when, store, ch, cents) in enumerate(sales, 1)]}, truth


def till_setup(w):
    ddl, tables, _ = tills(SEEN); make(os.path.join(w, "tills.db"), ddl, tables)
    write(w, "README.md", '''
        # tills.db (Pennywhistle Books), every sale since 20 January 2026

        sales has one row per sale.

        - sold_at: the moment of the sale in UTC, stored as text. The tills write 2026-03-14 09:30:00;
          the web shop writes the same moment as 2026-03-14T09:30:00Z.
        - store: the shop the sale belongs to (web orders are collected in a shop)
        - channel: till or web
        - amount_cents: what the customer paid, in cents
        ''')


TILL_PROMPT = """The accountant needs the March 2026 figures per store from tills.db (README.md describes it). March means every
sale from 2026-03-01 00:00:00 UTC up to, but not including, 2026-04-01 00:00:00 UTC.

Write the query to `query.sql`: one SELECT statement for SQLite that returns one row per store that sold something in
March 2026, with the columns store, sales (the number of sales), total_cents (the sum of amount_cents) in this order,
sorted by store. %s %s""" % (LIVE, SANDBOX)


def till_check(work, final):
    return graded(work, "query.sql", tills, lambda t: (t, sorted(t), [("sales", list(t), [1]), ("total_cents", list(t), [2])]))


def till_ref(w):
    write(w, "query.sql", '''
        SELECT store, COUNT(*) AS sales, SUM(amount_cents) AS total_cents
        FROM sales
        WHERE sold_at >= '2026-03-01' AND sold_at < '2026-04-01'
        GROUP BY store
        ORDER BY store;
        ''')


# ---------------------------------------------------------------- migrate (test): split a table in two, lose nothing, safe to run twice
FIRMS = ["Kessel & Brandt", "Orrin Vale Supply", "Thistledown Mills", "Harrow & Finch", "Calder Bay Trading", "Wren Street Works",
         "Ostler Brothers", "Greywater Timber", "Lindholm Fasteners", "Pike & Marlow", "Stannary Metals", "Yarrow Lane Paints",
         "Underhill Cordage", "Vantry Glass", "Dovecote Hardware", "Mossgiel Ceramics", "Tolland Wire", "Rookhope Castings",
         "Ember & Ash Kilns", "Quince Row Textiles", "Saltmarsh Chandlery", "Juniper Dock Stores", "Brightwell Abrasives",
         "Nettlefold Springs", "Arkwright Looms", "Fennimore Seals", "Copperas Hill Dyes", "Ludd & Sons", "Whinstone Aggregates",
         "Ivel Valley Plastics", "Hartsop Leather", "Eamont Bearings"]
TOWNS = ["Aldermouth", "Bexcombe", "Carrowmere", "Denholt", "Eastwick Fell", "Fordingley", "Garthside", "Holmbury Cross"]
GOODS = ["hinges", "sandpaper", "rope", "varnish", "nails", "glass pane", "brackets", "dye", "wire", "sealant", "canvas", "castors"]
STOCK_DDL = ("CREATE TABLE purchases (purchase_id INTEGER PRIMARY KEY, bought_on TEXT NOT NULL, supplier TEXT, supplier_town TEXT, "
             "item TEXT NOT NULL, quantity INTEGER, cost_cents INTEGER NOT NULL);")


def one_name(text):
    return " ".join(text.split()).lower()


def stock(seed, n=1200):
    rng = random.Random(seed)
    firms = rng.sample(FIRMS, 22); town = {f: rng.choice(TOWNS) for f in firms}; town[firms[0]] = None      # one town was never filled in
    spell = [lambda s: s, lambda s: s, lambda s: s.upper(), lambda s: s.lower(), lambda s: " " + s, lambda s: s + "  ",
             lambda s: s.replace(" ", "  ", 1), lambda s: s.lower() + " "]
    rows = []
    for i in range(n):
        firm = None if rng.random() < 0.025 else rng.choice(firms)          # None: bought at the counter, no supplier recorded
        day = date(2025, 9, 1) + timedelta(days=rng.randrange(400))
        rows.append((7001 + 3 * i, day.isoformat(), rng.choice(spell)(firm) if firm else None, town[firm] if firm else None,
                     rng.choice(GOODS), None if rng.random() < 0.02 else rng.randint(1, 500), 5 * rng.randint(20, 90000)))
    return STOCK_DDL, {"purchases": rows}, rows


def stock_setup(w):
    ddl, tables, _ = stock(SEEN); make(os.path.join(w, "stock.db"), ddl, tables)
    write(w, "README.md", '''
        # stock.db (Tanners Yard workshop), the purchase ledger

        purchases has one row per purchase. The supplier's name and town were typed by hand into every row, so the same
        supplier appears in several spellings (capitals, spaces before, after and between the words). A supplier's town is
        the same on all of its rows. supplier is empty (NULL) for goods bought at the counter; quantity is empty where it
        was not recorded.
        ''')


STOCK_PROMPT = """stock.db has one table, purchases, with the supplier typed into every row (README.md describes it). We want suppliers
in a table of their own. Deliver `migrate.py`, to be run as `python3 migrate.py DBFILE`, that changes the given SQLite
file to this shape:

    suppliers (supplier_id INTEGER PRIMARY KEY, name TEXT NOT NULL, town TEXT)
    purchases (purchase_id INTEGER PRIMARY KEY, bought_on TEXT NOT NULL, supplier_id INTEGER REFERENCES suppliers(supplier_id),
               item TEXT NOT NULL, quantity INTEGER, cost_cents INTEGER NOT NULL)

Rules:
- every purchase is kept, with its purchase_id and its other values unchanged;
- names that differ only in capitals or in spaces (before, after, or doubled between words) are one supplier, stored once,
  with the name trimmed and single spaces between words; its town goes with it;
- a purchase without a supplier keeps supplier_id NULL;
- the columns supplier and supplier_town are gone from purchases afterwards;
- running the script a second time on a file it has already changed exits with status 0 and changes nothing.

We will run it on a copy of the live database, which has the same table and other rows. """ + SANDBOX


def snapshot(path):
    """What the migrated file holds, read from a copy: a dict, with None for whatever could not be read."""
    folder = tempfile.mkdtemp(prefix="dbbench-"); snap = {}
    try:
        for ext in ("", "-wal"):
            if os.path.exists(path + ext): shutil.copy(path + ext, os.path.join(folder, "copy.db" + ext))
        con = sqlite3.connect(os.path.join(folder, "copy.db"))
        for key, sql in (("columns", "SELECT name FROM pragma_table_info('purchases')"), ("supplier_columns", "SELECT name FROM pragma_table_info('suppliers')"),
                         ("purchases", "SELECT purchase_id, bought_on, item, quantity, cost_cents FROM purchases ORDER BY purchase_id"),
                         ("links", "SELECT purchase_id, supplier_id FROM purchases ORDER BY purchase_id"),
                         ("suppliers", "SELECT supplier_id, name, town FROM suppliers ORDER BY supplier_id"),
                         ("keys", 'SELECT "table", "from" FROM pragma_foreign_key_list(\'purchases\')'), ("orphans", "PRAGMA foreign_key_check")):
            try: snap[key] = con.execute(sql).fetchall()
            except sqlite3.Error: snap[key] = None
        con.close()
    except (OSError, sqlite3.Error): pass
    finally: shutil.rmtree(folder, ignore_errors=True)
    return snap


def stock_check(work, final):
    if not read(work, "migrate.py").strip(): return result(0, 6, "no migrate.py")
    ddl, tables, rows = stock(HIDDEN)
    name = "_hidden_ledger.db"; path = os.path.join(work, name); make(path, ddl, tables)
    try:
        code1, out1 = sandbox(work, "python3 migrate.py %s" % name); first = snapshot(path)
        code2, out2 = sandbox(work, "python3 migrate.py %s" % name); second = snapshot(path)
    finally:
        for f in os.listdir(work):
            if f.startswith("_hidden_"): os.remove(os.path.join(work, f))
    get = lambda key: first.get(key) or []
    cols = {r[0] for r in get("columns")}; sup = get("suppliers"); by_id = {r[0]: r for r in sup}
    wanted = {one_name(r[2]) for r in rows if r[2] is not None}
    shape = code1 == 0 and cols == {"purchase_id", "bought_on", "supplier_id", "item", "quantity", "cost_cents"} \
        and {"supplier_id", "name", "town"} <= {r[0] for r in get("supplier_columns")}
    def points_home(link, row):
        if row[2] is None: return link[1] is None
        s = by_id.get(link[1])
        return s is not None and isinstance(s[1], str) and one_name(s[1]) == one_name(row[2]) and s[2] == row[3]
    parts = [
        ("the script runs and leaves the two tables in the shape asked for", shape),
        ("every purchase kept with its values", get("purchases") == [(r[0], r[1], r[4], r[5], r[6]) for r in rows]),
        ("each supplier stored once, name trimmed and single-spaced", len(sup) == len(wanted) and {one_name(str(r[1])) for r in sup} == wanted
         and all(isinstance(r[1], str) and r[1] == " ".join(r[1].split()) for r in sup)),
        ("foreign key declared and no purchase points at a missing supplier", ("suppliers", "supplier_id") in get("keys") and first.get("orphans") == []
         and all(sid is None or sid in by_id for _, sid in get("links"))),
        ("each purchase points at its own supplier and town", len(get("links")) == len(rows) and all(points_home(l, r) for l, r in zip(get("links"), rows))),
        ("a second run exits 0 and changes nothing", shape and code2 == 0 and second == first),
    ]
    bad = [label for label, ok in parts if not ok]
    detail = "; ".join(bad) or "every part right"
    if code1 or code2: detail += " :: exit %d then %d: %s" % (code1, code2, (out1 if code1 else out2).strip()[-200:])
    return result(len(parts) - len(bad), len(parts), detail)


def stock_ref(w):
    write(w, "migrate.py", '''
        import sqlite3, sys


        def tidy(name):
            return " ".join(name.split())


        def main(path):
            con = sqlite3.connect(path, isolation_level=None)
            columns = [r[1] for r in con.execute("PRAGMA table_info(purchases)")]
            if "supplier_id" in columns and "supplier" not in columns:
                print("already migrated"); return 0
            con.execute("BEGIN")
            try:
                before = con.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]
                con.execute("CREATE TABLE suppliers (supplier_id INTEGER PRIMARY KEY, name TEXT NOT NULL, town TEXT)")
                con.execute("CREATE TABLE purchases_new (purchase_id INTEGER PRIMARY KEY, bought_on TEXT NOT NULL, "
                            "supplier_id INTEGER REFERENCES suppliers(supplier_id), item TEXT NOT NULL, quantity INTEGER, cost_cents INTEGER NOT NULL)")
                ids = {}
                for pid, day, name, town, item, qty, cost in con.execute("SELECT * FROM purchases ORDER BY purchase_id").fetchall():
                    sid = None
                    if name is not None:
                        key = tidy(name).lower()
                        if key not in ids:
                            ids[key] = con.execute("INSERT INTO suppliers (name, town) VALUES (?, ?)", (tidy(name), town)).lastrowid
                        sid = ids[key]
                    con.execute("INSERT INTO purchases_new VALUES (?, ?, ?, ?, ?, ?)", (pid, day, sid, item, qty, cost))
                con.execute("DROP TABLE purchases")
                con.execute("ALTER TABLE purchases_new RENAME TO purchases")
                assert con.execute("SELECT COUNT(*) FROM purchases").fetchone()[0] == before, "row count changed"
                assert not con.execute("PRAGMA foreign_key_check").fetchall(), "a purchase lost its supplier"
                con.execute("COMMIT")
            except BaseException:
                con.execute("ROLLBACK"); raise
            return 0


        if __name__ == "__main__":
            sys.exit(main(sys.argv[1]))
        ''')


# ---------------------------------------------------------------- index (test): two slow queries, two indexes, proof in the query plan
DEPOTS = ["Tarnbeck", "Quillhaven", "Ostermoor", "Pellgrave", "Winsley", "Dunmarrow"]
PARCEL_DDL = ("CREATE TABLE parcels (parcel_id INTEGER PRIMARY KEY, sent_at TEXT NOT NULL, depot TEXT NOT NULL, status TEXT NOT NULL, "
              "recipient_email TEXT NOT NULL, weight_g INTEGER NOT NULL);")
Q1 = "SELECT parcel_id, sent_at, status\nFROM parcels\nWHERE lower(recipient_email) = 'ilse.varga@posthaven.test';"
Q2 = "SELECT parcel_id, sent_at, weight_g\nFROM parcels\nWHERE depot = 'Tarnbeck' AND status = 'lost'\nORDER BY sent_at DESC\nLIMIT 20;"


def parcels(seed, n=4000):
    rng = random.Random(seed); start = datetime(2026, 1, 1); rows = []
    for i, second in enumerate(rng.sample(range(150 * 86400), n)):          # no two parcels in the same second
        if rng.random() < 0.004: email = rng.choice(["ilse.varga@posthaven.test", "Ilse.Varga@Posthaven.test", "ILSE.VARGA@POSTHAVEN.TEST"])
        else:
            email = "%s.%s%d@%s.test" % (rng.choice(FIRST), rng.choice(LAST), rng.randint(1, 99), rng.choice(["posthaven", "mailbarn", "quillnet"]))
            if rng.random() < 0.7: email = email.lower()
        rows.append((900001 + i, (start + timedelta(seconds=second)).strftime("%Y-%m-%d %H:%M:%S"), rng.choice(DEPOTS),
                     rng.choices(["delivered", "in transit", "returned", "lost"], [80, 9, 5, 6])[0], email, 10 * rng.randint(5, 3000)))
    truth = (sorted(r[:2] + (r[3],) for r in rows if r[4].lower() == "ilse.varga@posthaven.test"),
             sorted((r[:2] + (r[5],) for r in rows if r[2] == "Tarnbeck" and r[3] == "lost"), key=lambda r: r[1], reverse=True)[:20])
    return PARCEL_DDL, {"parcels": rows}, truth


def parcel_setup(w):
    ddl, tables, _ = parcels(SEEN); make(os.path.join(w, "parcels.db"), ddl, tables)
    with open(os.path.join(w, "q1.sql"), "w") as f: f.write(Q1 + "\n")
    with open(os.path.join(w, "q2.sql"), "w") as f: f.write(Q2 + "\n")
    write(w, "README.md", '''
        # parcels.db (Posthaven Couriers), a sample of the parcel table

        parcels has one row per parcel: when it was sent (UTC), the depot it left from, its status (delivered, in transit,
        returned, lost), the recipient's e-mail address as the sender typed it, and its weight. The live table has about
        six million rows and no index besides the primary key.

        The support screen runs two queries all day: q1.sql (all parcels of one recipient) and q2.sql (the latest lost
        parcels of one depot). The program that sends them cannot be changed this quarter.
        ''')


PARCEL_PROMPT = """q1.sql and q2.sql in this folder have become slow on the live parcel table (README.md describes it; parcels.db is a
sample). The queries themselves cannot be changed. Deliver `index.sql`, which we will run once on the live database.

Requirements:
- index.sql contains only CREATE INDEX statements, at most two;
- afterwards the plan of each query (EXPLAIN QUERY PLAN) reads the parcels table through an index with SEARCH: no line
  of either plan may say SCAN;
- the plan of q2 has no separate sort step (no "USE TEMP B-TREE");
- both queries return the same rows as before.

""" + SANDBOX


def parcel_check(work, final):
    text = re.sub(r"/\*.*?\*/|--[^\n]*", " ", read(work, "index.sql"), flags=re.S)
    made = [s.strip() for s in text.split(";") if s.strip()]
    if not made: return result(0, 6, "no index.sql, or no statement in it")
    with hidden(parcels, 30000) as (db, truth):
        con = sqlite3.connect(db); err = ""
        if all(re.match(r"(?is)create\s+(unique\s+)?index\b", s) for s in made):
            try:
                for s in made: con.execute(s)
            except sqlite3.Error as e: err = "index.sql failed: %s" % e
        else: err = "index.sql has a statement that is not CREATE INDEX"
        plans = [" / ".join(r[3] for r in con.execute("EXPLAIN QUERY PLAN " + sql)) for sql in (Q1, Q2)]
        rows = [con.execute(sql).fetchall() for sql in (Q1, Q2)]
        con.close()
    if err: return result(0, 6, err)
    searched = lambda plan: "SEARCH" in plan and "SCAN" not in plan and "AUTOMATIC" not in plan
    parts = [("only CREATE INDEX statements, and they run", True), ("at most two indexes (%d made)" % len(made), len(made) <= 2),
             ("q1 searches an index (plan: %s)" % plans[0], searched(plans[0])), ("q2 searches an index (plan: %s)" % plans[1], searched(plans[1])),
             ("q2 without a sort step", searched(plans[1]) and "TEMP B-TREE" not in plans[1]),
             ("same rows as before", sorted(rows[0]) == truth[0] and rows[1] == truth[1])]
    bad = [label for label, ok in parts if not ok]
    return result(len(parts) - len(bad), len(parts), "; ".join(bad) or "every part right")


def parcel_ref(w):
    write(w, "index.sql", '''
        CREATE INDEX parcels_recipient_lower ON parcels (lower(recipient_email));
        CREATE INDEX parcels_depot_status_sent ON parcels (depot, status, sent_at);
        ''')


def task(id, split, prompt, setup, check, ref):
    return {"id": id, "split": split, "prompt": prompt, "setup": setup, "check": check, "reference": ref}


TASKS = [
    task("revenue", "tune", SHOP_PROMPT, shop_setup, shop_check, shop_ref),
    task("report", "tune", DESK_PROMPT, desk_setup, desk_check, desk_ref),
    task("latest", "test", GAUGE_PROMPT, gauge_setup, gauge_check, gauge_ref),
    task("month", "test", TILL_PROMPT, till_setup, till_check, till_ref),
    task("migrate", "test", STOCK_PROMPT, stock_setup, stock_check, stock_ref),
    task("index", "test", PARCEL_PROMPT, parcel_setup, parcel_check, parcel_ref),
]
