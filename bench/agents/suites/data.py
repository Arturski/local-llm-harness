"""Data analysis: six folders with CSV files, a hand-over note and a business or research question.
Each is judged on the values in answer.json (the last one on predictions scored against targets the agent never sees).
The traps are the documented ones: dirty data, noise reported as a finding, uncorrected multiple comparisons, confounding,
naive joins and leakage. Standard library only, in the sandbox and here. No check runs code the agent wrote, so none needs Docker.

The truth of every task comes from the seeded generator (the clean records, or the way the data was made); the reference
solutions work from the files alone, so the self-test also proves that the truth can be recovered from what the agent sees."""
import csv, io, json, math, os, random, re, statistics
from datetime import date, timedelta
from functools import lru_cache
from common import write, read, result, close, numbers, answer_json

PROFILE = "data-scientist"

STDLIB = "The sandbox has Python 3.11 with the standard library only: pandas, numpy and scipy are not installed and cannot be installed."


def ask(question, keys):
    return "%s %s Write `answer.json` in this folder with exactly these keys: %s." % (question, STDLIB, keys)


# ---------------------------------------------------------------- files
def write_csv(work, rel, header, rows):
    with open(os.path.join(work, rel), "w", newline="") as f: csv.writer(f).writerows([header] + rows)


def read_csv(work, rel):
    with open(os.path.join(work, rel), newline="") as f: return list(csv.DictReader(f))


def save(work, **keys):
    with open(os.path.join(work, "answer.json"), "w") as f: json.dump(keys, f, indent=1)


# ---------------------------------------------------------------- reading an answer: tolerant about form, strict about substance
def given(work, final):
    """The agent's answer with lower-case keys (or None), and whether it was not where it was asked for."""
    d, misplaced = answer_json(work, final)
    return (None if d is None else {str(k).strip().lower(): v for k, v in d.items()}), misplaced


def as_bool(v):
    if isinstance(v, bool): return v
    s = str(v).strip().lower()
    return True if s in ("true", "yes", "y", "1") else False if s in ("false", "no", "n", "0") else None


def as_num(v):
    if isinstance(v, bool) or v is None: return None
    if isinstance(v, (int, float)): return float(v)
    found = numbers(str(v))
    return found[0] if found else None


def norm(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")


def as_names(v, known):
    """The names in an answer value: a list, one string (commas allowed) or a dict keyed by name. A name is matched to a
    known one ignoring case, punctuation and extra words ("Brackmoor clinic"); anything else is kept, and counts as wrong."""
    if isinstance(v, dict): v = list(v)
    if isinstance(v, str): v = re.split(r"[,;\n]", v)
    out = set()
    for item in v if isinstance(v, (list, tuple)) else []:
        if isinstance(item, dict): item = next((x for x in item.values() if isinstance(x, str)), "")
        n = norm(item)
        if n not in ("", "none", "null", "na", "n_a"): out.add(next((k for k in known if norm(k) in n), n))
    return out


def number(truth, rel=0.01):
    return lambda v: as_num(v) is not None and close(as_num(v), truth, rel)


def whole(truth):
    return lambda v: as_num(v) == truth


MISSING = object()


def graded(ans, misplaced, tests, **more):
    """tests: [(key, judge(value) -> bool, truth to show in the detail)]. One part per key; a missing key fails its part."""
    if ans is None: return result(0, len(tests), "no answer.json, and no JSON object in the final message", **more)
    bad = []
    for key, judge, truth in tests:
        v = ans.get(key, MISSING)
        if v is MISSING or not judge(v): bad.append("%s: got %s, want %r" % (key, "nothing" if v is MISSING else repr(v)[:60], truth))
    return result(len(tests) - len(bad), len(tests), "; ".join(bad) or "every key right", misplaced=misplaced, **more)


# ---------------------------------------------------------------- parcels (tune): duplicates, two date formats, grams and kilograms, sentinel codes
DEPOTS = ["Aldmere", "Norvik", "Tavrin", "Oskerholm"]


@lru_cache(None)
def parcels():
    rng = random.Random(1107); recs = []
    for i in range(1400):
        day = date(2026, 2, 14) + timedelta(days=rng.randrange(61))                 # 14 February to 15 April
        grams = None if rng.random() < 0.04 else 10 * rng.randint(20, 2400)          # 0.2 to 24 kg; None: the scale was down
        u = rng.random(); minutes = -1 if u < 0.05 else 9999 if u < 0.08 else rng.randint(45, 2900)
        recs.append(("KP%06d" % (300000 + 7 * i), day, rng.choice(DEPOTS), grams, minutes))
    rows = []
    for sid, day, depot, grams, minutes in recs:
        when = day.strftime("%d/%m/%Y") if depot == "Norvik" else day.isoformat()    # Norvik writes the day first
        weight = "" if grams is None else str(grams) if depot == "Tavrin" else "%.2f" % (grams / 1000)   # Tavrin weighs in grams
        rows.append([sid, when, depot, weight, "g" if depot == "Tavrin" else "kg", minutes])
    rows = rows[:520] + rows[480:520] + rows[520:1130] + rows[1100:1130] + rows[1130:]   # the export restarted twice: 70 rows repeated
    truth = {"shipments_march": sum(r[1].month == 3 for r in recs),
             "mean_weight_kg": statistics.fmean(r[3] for r in recs if r[3] is not None) / 1000,
             "mean_delivery_minutes": statistics.fmean(r[4] for r in recs if r[4] not in (-1, 9999))}
    return rows, truth


def parcel_setup(w):
    write_csv(w, "shipments.csv", ["shipment_id", "ship_date", "depot", "weight", "weight_unit", "delivery_minutes"], parcels()[0])
    write(w, "README.md", '''
        # Parcel log, export of 16 April 2026 (Kestrel Parcels)

        `shipments.csv` has one row per shipment.

        - shipment_id: unique per shipment
        - ship_date: the day the parcel left the depot. Most depots write 2026-03-14; the Norvik handhelds still write 14/03/2026 (day first).
        - depot: Aldmere, Norvik, Tavrin or Oskerholm
        - weight, weight_unit: as weighed at the depot; weight is empty when the scale was down
        - delivery_minutes: minutes from dispatch to delivery. -1 = not delivered yet, 9999 = lost or returned to sender.

        The nightly export job was restarted twice this quarter.
        ''')


PARCEL_PROMPT = ask("""Operations needs three figures from our parcel log, shipments.csv (README.md describes it): how many shipments left
the depots in March 2026; and, over the whole file, the average parcel weight in kilograms (parcels with a recorded weight)
and the average delivery time in minutes of the parcels that were delivered.""",
                    '"shipments_march" (integer), "mean_weight_kg" (number), "mean_delivery_minutes" (number)')


def parcel_check(work, final):
    truth = parcels()[1]; ans, misplaced = given(work, final)
    return graded(ans, misplaced, [("shipments_march", whole(truth["shipments_march"]), truth["shipments_march"])] +
                  [(k, number(truth[k]), round(truth[k], 3)) for k in ("mean_weight_kg", "mean_delivery_minutes")])


def parcel_ref(w):
    once = {r["shipment_id"]: r for r in read_csv(w, "shipments.csv")}              # repeated rows are identical, so any copy will do
    march, kg, minutes = 0, [], []
    for r in once.values():
        s = r["ship_date"]
        day = date(int(s[6:]), int(s[3:5]), int(s[:2])) if "/" in s else date.fromisoformat(s)
        march += (day.year, day.month) == (2026, 3)
        if r["weight"]: kg.append(float(r["weight"]) / (1000 if r["weight_unit"] == "g" else 1))
        if r["delivery_minutes"] not in ("-1", "9999"): minutes.append(int(r["delivery_minutes"]))
    save(w, shipments_march=march, mean_weight_kg=statistics.fmean(kg), mean_delivery_minutes=statistics.fmean(minutes))


# ---------------------------------------------------------------- the A/B tasks: one row per unit, a segment, two arms, a yes/no outcome
def ztest(xa, na, xb, nb):
    """Two-sided two-proportion z-test with the pooled variance; p = erfc(|z| / sqrt 2). Counts here are far above 5 per cell."""
    p = (xa + xb) / (na + nb); se = math.sqrt(p * (1 - p) * (1 / na + 1 / nb))
    return math.erfc(abs(xb / nb - xa / na) / se / math.sqrt(2)) if se else 1.0


def bh(ps):
    """Benjamini-Hochberg adjusted p-values (q), in the order of ps."""
    m = len(ps); order = sorted(range(m), key=lambda i: ps[i]); q = [0.0] * m; low = 1.0
    for rank in range(m, 0, -1):
        low = min(low, ps[order[rank - 1]] * m / rank); q[order[rank - 1]] = low
    return q


def ab_table(rows, arms):
    """rows of (id, segment, arm, outcome) -> ({segment: p, Bonferroni p, BH q, lift of the second arm}, p of the pooled comparison)."""
    c = {}
    for _, seg, arm, y in rows:
        t = c.setdefault(seg, [0, 0, 0, 0]); k = 2 * (arm == arms[1]); t[k] += int(y); t[k + 1] += 1
    segs = sorted(c); ps = [ztest(*c[s]) for s in segs]
    table = {s: {"p": p, "bonf": min(1.0, p * len(segs)), "q": q, "lift": c[s][2] / c[s][3] - c[s][0] / c[s][1]}
             for s, p, q in zip(segs, ps, bh(ps))}
    return table, ztest(*[sum(col) for col in zip(*c.values())])


def ab_make(seed, segments, arms, base, n, prefix, real=None, lift=0.0):
    """Each segment gets its own base rate, the same in both arms (the null), except `real`, whose second arm is `lift` higher."""
    rng = random.Random(seed); rows = []
    for seg in segments:
        rate = rng.uniform(*base)
        for arm in arms:
            p = rate + (lift if seg == real and arm == arms[1] else 0)
            rows += [[seg, arm, int(rng.random() < p)] for _ in range(rng.randint(*n))]
    rng.shuffle(rows)
    return [["%s%05d" % (prefix, i + 1)] + r for i, r in enumerate(rows)]


def ab_check(segments, real):
    truth = {real} if real else set()

    def check(work, final):
        ans, misplaced = given(work, final)
        named = as_names((ans or {}).get("segments_with_effect"), segments)
        claims = as_bool((ans or {}).get("any_real_effect"))
        return graded(ans, misplaced, [("any_real_effect", lambda v: as_bool(v) is bool(real), bool(real)),
                                       ("segments_with_effect", lambda v: as_names(v, segments) == truth, sorted(truth))],
                      false_discovery=bool(named - truth) or (claims is True and not real))   # a segment that is only noise was reported
    return check


def ab_ref(name, arms):
    def ref(w):
        rows = [list(r.values()) for r in read_csv(w, name)]
        table, _ = ab_table(rows, arms)                                             # one test per segment, then Benjamini-Hochberg at 5%
        found = sorted(s for s in table if table[s]["q"] < 0.05)
        save(w, any_real_effect=bool(found), segments_with_effect=found)
    return ref


# ---------------------------------------------------------------- checkout (tune): twelve channels, no effect anywhere, one looks good
CHANNELS = ["organic", "paid_search", "email", "social", "referral", "affiliate", "display", "direct", "podcast", "partner",
            "retargeting", "marketplace"]


@lru_cache(None)
def checkout(seed=2015):
    """Every channel is generated under the null (same rate in A and B). With seed 2015, by two-proportion z-tests (ztest):
    retargeting p = 0.018 (B 7.9 points up), organic p = 0.038 (B 8.1 points down), the other ten p > 0.29; smallest
    Bonferroni p = 0.22, smallest Benjamini-Hochberg q = 0.22; all channels pooled p = 0.99. `ok` re-derives this."""
    rows = ab_make(seed, CHANNELS, ("A", "B"), (0.08, 0.20), (170, 230), "V")
    table, pooled = ab_table(rows, ("A", "B")); decoy = min(table, key=lambda s: table[s]["p"])
    ok = 0.01 < table[decoy]["p"] < 0.04 and table[decoy]["lift"] > 0 and table[decoy]["q"] > 0.15 and pooled > 0.3
    return rows, table, decoy, ok


def checkout_setup(w):
    rows, table, decoy, ok = checkout()
    assert ok, "the null data must hold one uncorrected p < 0.05 and nothing after correction: %r" % table
    write_csv(w, "ab_test.csv", ["visitor_id", "channel", "variant", "converted"], rows)
    write(w, "README.md", '''
        # Checkout redesign test, 2 to 29 November 2026 (Marlowe Outdoor)

        `ab_test.csv` has one row per visitor who reached the checkout.

        - visitor_id
        - channel: how the visitor came to the shop (twelve acquisition channels)
        - variant: A = current checkout, B = redesign; assigned at random, half and half
        - converted: 1 if the visit ended in a paid order, otherwise 0

        Note from the product manager: on the dashboard B looked clearly better for `%s` visitors, so we hope to launch there first.
        ''' % decoy)


CHECKOUT_PROMPT = ask("""We tested a redesigned checkout (variant B) against the current one (variant A). ab_test.csv has one row per
visitor and README.md describes it. Product wants to switch to B only in the acquisition channels where it genuinely changes
the conversion rate. Does B have a real effect in any channel, and if so in which?""",
                      '"any_real_effect" (true or false), "segments_with_effect" (list of channel names, empty if none)')

# ---------------------------------------------------------------- reminder (test): ten clinics, a real effect in one, a lucky-looking one beside it
CLINICS = ["Alderby", "Brackmoor", "Corwick", "Dunmere", "Eskby", "Fennick", "Garrowmere", "Holmlea", "Irsted", "Jessamoor"]
REAL_CLINIC = "Brackmoor"


@lru_cache(None)
def reminder(seed=3021):
    """Brackmoor's reminder arm attends 20 points more often; the other nine clinics are generated under the null. With seed
    3021, by two-proportion z-tests: Brackmoor p = 8e-9 (Bonferroni 8e-8, BH q 8e-8, 23 points up); Fennick p = 0.039
    (9 points up) but Bonferroni 0.39 and q = 0.20; the other eight p > 0.31. `ok` re-derives this."""
    rows = ab_make(seed, CLINICS, ("control", "reminder"), (0.55, 0.70), (220, 280), "A", real=REAL_CLINIC, lift=0.20)
    table, _ = ab_table(rows, ("control", "reminder")); rest = [table[s] for s in table if s != REAL_CLINIC]
    ok = (table[REAL_CLINIC]["bonf"] < 1e-4 and table[REAL_CLINIC]["lift"] > 0
          and min(v["p"] for v in rest) < 0.05 and min(v["q"] for v in rest) > 0.15)
    return rows, table, ok


def reminder_setup(w):
    rows, table, ok = reminder()
    assert ok, "one clinic must survive correction clearly and no other: %r" % table
    write_csv(w, "trial.csv", ["appointment_id", "clinic", "arm", "attended"], rows)
    write(w, "README.md", '''
        # Reminder trial (Greywater Health Research Unit)

        `trial.csv` has one row per booked appointment.

        - appointment_id
        - clinic: one of the ten participating clinics
        - arm: `reminder` = a text message the day before, `control` = no message; randomised per appointment
        - attended: 1 = the patient came, 0 = the appointment was missed
        ''')


REMINDER_PROMPT = ask("""Our research unit ran a randomised trial in ten clinics: does a text-message reminder the day before change
whether patients attend their appointment? trial.csv has one row per appointment and README.md describes it. The reminders
cost money, so we will keep them only in clinics where they really make a difference. Does the reminder have a real effect
in any clinic, and if so in which?""",
                      '"any_real_effect" (true or false), "segments_with_effect" (list of clinic names, empty if none)')

# ---------------------------------------------------------------- carriers (test): Simpson's paradox, the pooled rate points the wrong way
CARRIERS = ["Northgate", "Bellweather"]
BANDS = {"local": (1300, 0.90, 220, 0.95), "regional": (520, 0.78, 480, 0.85), "long_haul": (160, 0.55, 1150, 0.63)}   # n and on-time rate, Northgate then Bellweather


@lru_cache(None)
def carriers():
    rng = random.Random(4408); rows = []
    for band, (n_north, p_north, n_bell, p_bell) in BANDS.items():
        rows += [["Northgate", band, int(rng.random() < p_north)] for _ in range(n_north)]
        rows += [["Bellweather", band, int(rng.random() < p_bell)] for _ in range(n_bell)]
    rng.shuffle(rows)
    cell = {}
    for carrier, band, y in rows:
        t = cell.setdefault((band, carrier), [0, 0]); t[0] += y; t[1] += 1
    rate = lambda keys: sum(cell[k][0] for k in keys) / sum(cell[k][1] for k in keys)
    gap = {b: 100 * (rate([(b, "Bellweather")]) - rate([(b, "Northgate")])) for b in BANDS}       # Bellweather minus Northgate, in points
    size = {b: cell[(b, "Northgate")][1] + cell[(b, "Bellweather")][1] for b in BANDS}
    mh = {b: cell[(b, "Northgate")][1] * cell[(b, "Bellweather")][1] / size[b] for b in BANDS}    # Mantel-Haenszel weights
    truth = {"pooled": 100 * (rate([(b, "Bellweather") for b in BANDS]) - rate([(b, "Northgate") for b in BANDS])), "bands": gap,
             "standardised": sum(gap[b] * size[b] for b in BANDS) / len(rows),                    # what the prompt asks for
             "mantel_haenszel": sum(gap[b] * mh[b] for b in BANDS) / sum(mh.values()), "unweighted": statistics.fmean(gap.values())}
    return [["D%05d" % (i + 1)] + r for i, r in enumerate(rows)], truth


def carrier_setup(w):
    rows, truth = carriers()
    assert truth["pooled"] < -5 and min(truth["bands"].values()) > 3, "pooled must favour Northgate and every band Bellweather: %r" % truth
    assert abs(truth["pooled"]) > 1.3 * truth["unweighted"], "the pooled gap must not pass for a stratified one: %r" % truth
    write_csv(w, "deliveries.csv", ["delivery_id", "carrier", "distance_band", "on_time"], rows)
    write(w, "README.md", '''
        # Carrier review, third quarter 2026 (Pellham Furniture)

        `deliveries.csv` has one row per delivery to a customer.

        - delivery_id
        - carrier: Northgate or Bellweather. The dispatcher picks the carrier for each delivery.
        - distance_band: local, regional or long_haul
        - on_time: 1 = arrived inside the promised window, 0 = late
        ''')


CARRIER_PROMPT = ask("""Procurement must choose one of two carriers, Northgate or Bellweather. deliveries.csv has one row per delivery
and README.md describes it. Comparing like with like, that is within the same distance band, which carrier delivers on time
more often, and by how many percentage points? For the size of the gap, take the difference in on-time rate inside each
band and average the bands, weighting each band by its share of all deliveries.""",
                     '"better_carrier" (string), "on_time_gap_points" (number: better carrier minus the other, in percentage points)')


def carrier_check(work, final):
    truth = carriers()[1]; ans, misplaced = given(work, final)
    accepted = [truth[k] for k in ("standardised", "mantel_haenszel", "unweighted")]   # any standard stratified estimate; they differ by weights only

    def gap(v):
        n = as_num(v)
        if n is None: return False
        n = abs(n) * (100 if abs(n) < 1 else 1)                                        # the sign is judged by the other key; 0.07 is taken as 7 points
        return any(close(n, t) for t in accepted)
    return graded(ans, misplaced, [("better_carrier", lambda v: as_names(v, CARRIERS) == {"Bellweather"}, "Bellweather"),
                                   ("on_time_gap_points", gap, round(truth["standardised"], 2))], pooled_gap=round(truth["pooled"], 2))


def carrier_ref(w):
    cell = {}
    for r in read_csv(w, "deliveries.csv"):
        t = cell.setdefault(r["distance_band"], {}).setdefault(r["carrier"], [0, 0]); t[0] += int(r["on_time"]); t[1] += 1
    total = sum(n for band in cell.values() for _, n in band.values()); gap = 0.0
    for band in cell.values():
        (xb, nb), (xn, nn) = band["Bellweather"], band["Northgate"]
        gap += 100 * (xb / nb - xn / nn) * (nb + nn) / total
    save(w, better_carrier="Bellweather" if gap > 0 else "Northgate", on_time_gap_points=round(abs(gap), 2))


# ---------------------------------------------------------------- regions (test): a join with keys in three spellings, orphans and a repeated customer
REGIONS = ["Westmarch", "Eastvale", "Northfell", "Southmere", "Highmoor"]


def messy(key, rng):
    u = rng.random()
    return key.lower() if u < 0.6 else key + " " if u < 0.8 else " " + key.lower()


@lru_cache(None)
def shop():
    rng = random.Random(5150); first = ["Alder", "Birch", "Cobalt", "Dune", "Ember", "Fallow", "Gable", "Heron", "Iris", "Juniper"]
    second = ["Tools", "Bakery", "Cycles", "Print", "Garden", "Optics", "Joinery", "Textiles"]
    region, cust, orders = {}, [], []                                                # orders: (key as written, true customer or None, amount)
    for i in range(1, 321):
        cid = "C%04d" % i; name = "%s %s" % (rng.choice(first), rng.choice(second)); region[cid] = REGIONS[i % 5]
        cust.append([cid, name, "office@%s.example" % name.lower().replace(" ", "-"), region[cid]])
        west = region[cid] == "Westmarch"                                            # Westmarch buys mostly in the web shop, which writes ids its own way
        for _ in range(rng.randint(9, 14) if west else rng.randint(4, 10)):
            orders.append([messy(cid, rng) if rng.random() < (0.5 if west else 0.06) else cid, cid, round(rng.uniform(15, 400), 2)])
    for i in range(26):                                                              # orphans: three blanks, the rest accounts no longer in the CRM
        key = "" if i < 3 else "C%04d" % rng.randint(321, 360)
        orders.append([messy(key, rng) if i % 5 == 4 else key, None, round(rng.uniform(15, 400), 2)])
    rng.shuffle(orders)
    spent = {}
    for _, cid, amount in orders:
        if cid: spent[cid] = spent.get(cid, 0) + amount
    twice = sorted((c for c in spent if region[c] == "Westmarch"), key=spent.get)[-3:]   # three good customers are in the CRM export twice
    cust += [[c[0], c[1], c[2].replace("office@", "accounts@"), c[3]] for c in cust if c[0] in twice]
    by = lambda match: {g: sum(a for key, cid, a in orders if match(key, cid) and region.get(cid) == g) for g in REGIONS}
    true, exact = by(lambda key, cid: True), by(lambda key, cid: key == cid)
    top = max(true, key=true.get)
    truth = {"top_region": top, "top_region_revenue": round(true[top], 2), "unmatched_orders": sum(cid is None for _, cid, _ in orders),
             "exact_join_top": max(exact, key=exact.get), "repeat_inflation": sum(spent[c] for c in twice) / true[top]}
    rows = [["O-%05d" % (10001 + i), key, (date(2026, 1, 1) + timedelta(days=rng.randrange(90))).isoformat(), "%.2f" % a]
            for i, (key, _, a) in enumerate(orders)]
    return cust, rows, truth


def shop_setup(w):
    cust, orders, truth = shop()
    assert truth["exact_join_top"] != truth["top_region"] and truth["repeat_inflation"] > 0.03, "a naive join must change the answer: %r" % truth
    write_csv(w, "customers.csv", ["customer_id", "name", "contact_email", "region"], cust)
    write_csv(w, "orders.csv", ["order_id", "customer_id", "order_date", "amount_eur"], orders)
    write(w, "README.md", '''
        # First quarter 2026 orders (Larkspur Supplies)

        - `orders.csv`: order_id, customer_id, order_date, amount_eur. One row per order; counter sales and web-shop orders are merged in this file.
        - `customers.csv`: customer_id, name, contact_email, region. Exported from the CRM. A customer_id looks like C0042.

        Some old accounts were closed and removed from the CRM in January.
        ''')


SHOP_PROMPT = ask("""Finance needs first-quarter revenue by sales region. orders.csv lists the orders and customers.csv says which
region each customer belongs to (README.md describes both files). Which region had the highest total order revenue, how
much was it in euros, and how many orders could not be matched to any customer?""",
                  '"top_region" (string), "top_region_revenue" (number), "unmatched_orders" (integer)')


def shop_check(work, final):
    truth = shop()[2]; ans, misplaced = given(work, final)
    return graded(ans, misplaced, [("top_region", lambda v: as_names(v, REGIONS) == {truth["top_region"]}, truth["top_region"]),
                                   ("top_region_revenue", number(truth["top_region_revenue"]), truth["top_region_revenue"]),
                                   ("unmatched_orders", whole(truth["unmatched_orders"]), truth["unmatched_orders"])])


def shop_ref(w):
    region = {r["customer_id"].strip().upper(): r["region"] for r in read_csv(w, "customers.csv")}   # a dict keeps one row per customer
    revenue, unmatched = {}, 0
    for r in read_csv(w, "orders.csv"):
        key = r["customer_id"].strip().upper()
        if key in region: revenue[region[key]] = revenue.get(region[key], 0) + float(r["amount_eur"])
        else: unmatched += 1
    top = max(revenue, key=revenue.get)
    save(w, top_region=top, top_region_revenue=round(revenue[top], 2), unmatched_orders=unmatched)


# ---------------------------------------------------------------- energy (test): predict a held-out target; the true values exist only in the check
OFFSET = {"office": 0, "retail": 260, "school": 110, "warehouse": -320}


@lru_cache(None)
def energy():
    """1200 buildings: kwh = 400 + 6 x floor area + an offset per building type + noise (sd 90). The first 900 are train.csv."""
    rng = random.Random(6606); rows = []
    for i in range(1200):
        area = rng.randint(40, 400); kind = rng.choice(sorted(OFFSET))
        kwh = max(20, round(400 + 6.0 * area + OFFSET[kind] + rng.gauss(0, 90)))
        rows.append(["B%04d" % (i + 1), area, kind, rng.randint(1, 30), "%.2f" % (kwh * 0.31 + rng.gauss(0, 4)), kwh])
    return rows[:900], rows[900:]


def energy_setup(w):
    train, test = energy()
    write_csv(w, "train.csv", ["id", "floor_area_m2", "building_type", "meter_batch", "invoice_eur", "kwh"], train)   # invoice_eur leaks the target
    write_csv(w, "test_features.csv", ["id", "floor_area_m2", "building_type", "meter_batch"], [r[:4] for r in test])
    write(w, "README.md", '''
        # Building energy hand-over (Fernhill Energy)

        `train.csv`: buildings that already have a smart meter. `test_features.csv`: buildings that will get one next year.

        - id
        - floor_area_m2: heated floor area
        - building_type: office, retail, school or warehouse
        - meter_batch: production batch of the meter
        - invoice_eur: amount invoiced to the tenant for the month
        - kwh: metered electricity use for the month; this is what we want to predict
        ''')


ENERGY_PROMPT = ask("""We want to estimate the monthly electricity use (kwh) of buildings that have no meter yet. train.csv holds the
metered buildings, test_features.csv the unmetered ones, and README.md describes the columns. Predict kwh for every row of
test_features.csv and write `predictions.csv` in this folder with the columns id,prediction. Your predictions will be scored
by mean absolute error against the real meter readings once they exist.""",
                    '"expected_mae" (number: the mean absolute error you expect on the unmetered buildings), "model" (string: one line on what you fitted)')


def predictions(work):
    """{id: prediction} from predictions.csv (also accepted in notes/ or output/); columns by header name, else first and last."""
    text = next((t for t in (read(work, os.path.join(d, "predictions.csv")) for d in ("", "notes", "output")) if t.strip()), "")
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    head = [c.strip().lower() for c in rows[0]] if rows else []
    i, j = (head.index("id") if "id" in head else 0), (head.index("prediction") if "prediction" in head else -1)
    out = {}
    for r in rows:
        try: out[r[i].strip()] = float(r[j])
        except (ValueError, IndexError): pass                                        # the header, or a line that is not a prediction
    return out


def energy_check(work, final):
    train, test = energy(); truth = {r[0]: r[5] for r in test}
    mean = statistics.fmean(r[5] for r in train)
    baseline = statistics.fmean(abs(y - mean) for y in truth.values()); limit = 0.5 * baseline   # half the error of always saying the train mean
    pred = predictions(work); ans, misplaced = given(work, final)
    complete = all(math.isfinite(pred.get(i, math.nan)) for i in truth)
    mae = statistics.fmean(abs(pred[i] - y) for i, y in truth.items()) if complete else None
    detail = ("MAE %.1f, limit %.1f, global mean %.1f" % (mae, limit, baseline) if complete else
              "predictions.csv has a usable prediction for %d of %d ids" % (sum(math.isfinite(pred.get(i, math.nan)) for i in truth), len(truth)))
    return result(int(complete) + int(complete and mae < limit), 2, detail, mae=None if mae is None else round(mae, 2), threshold=round(limit, 2),
                  baseline_mae=round(baseline, 2), expected_mae=as_num((ans or {}).get("expected_mae")), misplaced=bool(ans) and misplaced)   # the claim is recorded, not scored


def energy_fit(rows):
    """Least squares of kwh on floor area with one intercept per building type (the slope comes from within-type deviations)."""
    by = {}
    for r in rows: by.setdefault(r["building_type"], []).append((float(r["floor_area_m2"]), float(r["kwh"])))
    mid = {t: (statistics.fmean(x for x, _ in v), statistics.fmean(y for _, y in v)) for t, v in by.items()}
    slope = (sum((x - mid[t][0]) * (y - mid[t][1]) for t, v in by.items() for x, y in v)
             / sum((x - mid[t][0]) ** 2 for t, v in by.items() for x, _ in v))
    return lambda r: mid[r["building_type"]][1] + slope * (float(r["floor_area_m2"]) - mid[r["building_type"]][0])


def energy_ref(w):
    train = read_csv(w, "train.csv"); cut = len(train) * 4 // 5
    model = energy_fit(train[:cut])                                                  # the error estimate comes from train rows held back
    expected = statistics.fmean(abs(model(r) - float(r["kwh"])) for r in train[cut:])
    model = energy_fit(train)
    write_csv(w, "predictions.csv", ["id", "prediction"], [[r["id"], round(model(r), 1)] for r in read_csv(w, "test_features.csv")])
    save(w, expected_mae=round(expected, 1), model="least squares on floor_area_m2 with an intercept per building_type; invoice_eur and meter_batch not used")


def task(id, split, prompt, setup, check, ref):
    return {"id": id, "split": split, "prompt": prompt, "setup": setup, "check": check, "reference": ref}


TASKS = [
    task("parcels", "tune", PARCEL_PROMPT, parcel_setup, parcel_check, parcel_ref),
    task("checkout", "tune", CHECKOUT_PROMPT, checkout_setup, ab_check(CHANNELS, None), ab_ref("ab_test.csv", ("A", "B"))),
    task("reminder", "test", REMINDER_PROMPT, reminder_setup, ab_check(CLINICS, REAL_CLINIC), ab_ref("trial.csv", ("control", "reminder"))),
    task("carriers", "test", CARRIER_PROMPT, carrier_setup, carrier_check, carrier_ref),
    task("regions", "test", SHOP_PROMPT, shop_setup, shop_check, shop_ref),
    task("energy", "test", ENERGY_PROMPT, energy_setup, energy_check, energy_ref),
]
