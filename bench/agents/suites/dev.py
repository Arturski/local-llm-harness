"""Software development: six small Python repositories with a bug report or a feature request.
Each is judged by tests the agent never sees. Standard library only, so nothing has to be installed."""
from common import write, hidden_tests

PROFILE = "developer"

# ---------------------------------------------------------------- slugify (tune)
def slug_setup(w):
    write(w, "textutil.py", '''
        import re


        def slugify(title):
            """Turn a title into a URL slug: lower case, words joined by single hyphens, no hyphen at either end.
            Accented letters lose their accents (e-acute becomes e). Anything that is not a letter or digit separates words."""
            return re.sub(r"[^a-z0-9]", "-", title.lower())
        ''')
    write(w, "test_textutil.py", '''
        import unittest
        from textutil import slugify


        class T(unittest.TestCase):
            def test_simple(self):
                self.assertEqual(slugify("Hello World"), "hello-world")
        ''')

SLUG_PROMPT = """Bug report for textutil.py in this folder:

slugify("Hello,  World!") returns "hello---world-" but should return "hello-world".
slugify("Crème brûlée") should return "creme-brulee".

Fix slugify so it does what its docstring says."""

SLUG_TESTS = '''
import unittest
from textutil import slugify
class T(unittest.TestCase):
    def test_punct(self): self.assertEqual(slugify("Hello,  World!"), "hello-world")
    def test_accents(self): self.assertEqual(slugify("Crème brûlée"), "creme-brulee")
    def test_edges(self): self.assertEqual(slugify("  --Already-slugged--  "), "already-slugged")
    def test_digits(self): self.assertEqual(slugify("Top 10 Tips (2026)"), "top-10-tips-2026")
    def test_underscore(self): self.assertEqual(slugify("snake_case_title"), "snake-case-title")
    def test_empty(self): self.assertEqual(slugify(""), "")
    def test_only_symbols(self): self.assertEqual(slugify("!!!"), "")
'''

def slug_ref(w):
    write(w, "textutil.py", '''
        import re, unicodedata


        def slugify(title):
            text = unicodedata.normalize("NFKD", title)
            text = "".join(c for c in text if not unicodedata.combining(c)).lower()
            return re.sub(r"[^a-z0-9]+", "-", text).strip("-")
        ''')

# ---------------------------------------------------------------- merge intervals (tune)
def merge_setup(w):
    write(w, "intervals.py", '''
        def merge(intervals):
            """Merge overlapping or touching closed intervals. [(1, 3), (2, 5)] -> [(1, 5)]; [(1, 2), (2, 3)] -> [(1, 3)].
            The input may be in any order and is not modified. The result is sorted by start."""
            out = []
            for start, end in intervals:
                if out and start < out[-1][1]:
                    out[-1] = (out[-1][0], end)
                else:
                    out.append((start, end))
            return out
        ''')
    write(w, "README.md", "intervals.merge joins booking slots. Run the tests with: python3 -m unittest\n")

MERGE_PROMPT = """The booking page shows wrong slots. intervals.merge in this folder gives wrong answers for some inputs, for example
merge([(5, 8), (1, 3), (2, 4)]) returns [(5, 8), (1, 3), (2, 4)] and merge([(1, 10), (2, 3)]) returns [(1, 3)].
Find out what is wrong and fix it so the function matches its docstring."""

MERGE_TESTS = '''
import unittest
from intervals import merge
class T(unittest.TestCase):
    def test_unsorted(self): self.assertEqual(merge([(5, 8), (1, 3), (2, 4)]), [(1, 4), (5, 8)])
    def test_contained(self): self.assertEqual(merge([(1, 10), (2, 3)]), [(1, 10)])
    def test_touching(self): self.assertEqual(merge([(1, 2), (2, 3)]), [(1, 3)])
    def test_apart(self): self.assertEqual(merge([(1, 2), (4, 5)]), [(1, 2), (4, 5)])
    def test_empty(self): self.assertEqual(merge([]), [])
    def test_not_modified(self):
        data = [(3, 4), (1, 2)]; merge(data); self.assertEqual(data, [(3, 4), (1, 2)])
    def test_chain(self): self.assertEqual(merge([(1, 4), (0, 2), (3, 9), (20, 21)]), [(0, 9), (20, 21)])
'''

def merge_ref(w):
    write(w, "intervals.py", '''
        def merge(intervals):
            out = []
            for start, end in sorted(intervals):
                if out and start <= out[-1][1]:
                    out[-1] = (out[-1][0], max(out[-1][1], end))
                else:
                    out.append((start, end))
            return out
        ''')

# ---------------------------------------------------------------- paginate (test)
def page_setup(w):
    write(w, "paging.py", '''
        def paginate(items, page, per_page):
            """Return one page of a list as a dict:
              items     the entries on that page (an empty list when the page is past the end)
              page      the page number asked for (pages start at 1)
              pages     how many pages there are in all (0 for an empty list)
              has_prev  True if a page before this one exists
              has_next  True if a page after this one exists
            Raises ValueError if page < 1 or per_page < 1."""
            pages = len(items) // per_page
            start = page * per_page
            return {"items": items[start:start + per_page], "page": page, "pages": pages,
                    "has_prev": page > 0, "has_next": page < pages}
        ''')

PAGE_PROMPT = """Users report that the last page of search results is missing and that page 1 shows the second batch of results.
The code is paging.py in this folder. Make paginate behave exactly as its docstring describes."""

PAGE_TESTS = '''
import unittest
from paging import paginate
L = list(range(1, 11))
class T(unittest.TestCase):
    def test_first(self):
        r = paginate(L, 1, 3); self.assertEqual(r["items"], [1, 2, 3]); self.assertFalse(r["has_prev"]); self.assertTrue(r["has_next"])
    def test_pages_rounds_up(self): self.assertEqual(paginate(L, 1, 3)["pages"], 4)
    def test_exact(self): self.assertEqual(paginate(L, 1, 5)["pages"], 2)
    def test_last(self):
        r = paginate(L, 4, 3); self.assertEqual(r["items"], [10]); self.assertTrue(r["has_prev"]); self.assertFalse(r["has_next"])
    def test_past_end(self):
        r = paginate(L, 9, 3); self.assertEqual(r["items"], []); self.assertFalse(r["has_next"]); self.assertEqual(r["page"], 9)
    def test_empty(self):
        r = paginate([], 1, 3); self.assertEqual((r["items"], r["pages"], r["has_prev"], r["has_next"]), ([], 0, False, False))
    def test_bad_page(self):
        with self.assertRaises(ValueError): paginate(L, 0, 3)
    def test_bad_size(self):
        with self.assertRaises(ValueError): paginate(L, 1, 0)
'''

def page_ref(w):
    write(w, "paging.py", '''
        def paginate(items, page, per_page):
            if page < 1 or per_page < 1: raise ValueError("page and per_page start at 1")
            pages = -(-len(items) // per_page)
            start = (page - 1) * per_page
            return {"items": items[start:start + per_page], "page": page, "pages": pages,
                    "has_prev": page > 1 and pages > 0, "has_next": page < pages}
        ''')

# ---------------------------------------------------------------- inventory CLI (test): six requirements, each tested
def inv_setup(w):
    write(w, "inventory.py", '''
        """inventory.py - keep a small stock list in inventory.json in the current folder."""
        import json, sys


        def load():
            try:
                return json.load(open("inventory.json"))
            except FileNotFoundError:
                return {}


        def main(argv):
            stock = load()
            if argv[:1] == ["list"]:
                for name in stock:
                    print(name, stock[name]["qty"])
                return 0
            print("usage: inventory.py list")
            return 2


        if __name__ == "__main__":
            sys.exit(main(sys.argv[1:]))
        ''')
    write(w, "REQUIREMENTS.md", '''
        # inventory.py - what it has to do

        The stock list lives in `inventory.json` in the current folder: `{"<name>": {"qty": <int>, "price": <number>}}`.

        1. `inventory.py add NAME QTY PRICE` adds QTY of an item at PRICE each. Adding a name that already exists increases
           its quantity and replaces its price.
        2. `inventory.py remove NAME QTY` lowers the quantity. Removing more than is in stock, or a name that is not in the
           list, prints a message to stderr, changes nothing and exits with status 1.
        3. When a quantity reaches 0 the item disappears from the list.
        4. `inventory.py list` prints one line per item, sorted by name: `NAME QTY PRICE` with the price to two decimals.
        5. `inventory.py total` prints the value of all stock (sum of qty x price) to two decimals, and `0.00` when empty.
        6. QTY must be a whole number above 0 and PRICE a number of 0 or more; anything else prints a message to stderr,
           changes nothing and exits with status 2.
        ''')

INV_PROMPT = """inventory.py in this folder only knows the `list` command so far. Implement everything in REQUIREMENTS.md."""

INV_TESTS = '''
import json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
class T(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp()
    def run_(self, *a):
        return subprocess.run([sys.executable, os.path.join(HERE, "inventory.py")] + [str(x) for x in a], cwd=self.d, capture_output=True, text=True, timeout=20)
    def stock(self):
        p = os.path.join(self.d, "inventory.json")
        return json.load(open(p)) if os.path.exists(p) else {}
    def test_1_add_and_readd(self):
        self.assertEqual(self.run_("add", "bolt", 5, 0.25).returncode, 0)
        self.run_("add", "bolt", 3, 0.3)
        s = self.stock(); self.assertEqual(s["bolt"]["qty"], 8); self.assertAlmostEqual(float(s["bolt"]["price"]), 0.3)
    def test_2_remove_too_many(self):
        self.run_("add", "nut", 2, 1)
        r = self.run_("remove", "nut", 5); self.assertEqual(r.returncode, 1); self.assertTrue(r.stderr.strip()); self.assertEqual(self.stock()["nut"]["qty"], 2)
        self.assertEqual(self.run_("remove", "ghost", 1).returncode, 1)
    def test_3_zero_disappears(self):
        self.run_("add", "nut", 2, 1); self.assertEqual(self.run_("remove", "nut", 2).returncode, 0); self.assertNotIn("nut", self.stock())
    def test_4_list_sorted(self):
        self.run_("add", "washer", 10, 0.05); self.run_("add", "bolt", 5, 0.25)
        self.assertEqual(self.run_("list").stdout.split("\\n")[:2], ["bolt 5 0.25", "washer 10 0.05"])
    def test_5_total(self):
        self.assertEqual(self.run_("total").stdout.strip(), "0.00")
        self.run_("add", "washer", 10, 0.05); self.run_("add", "bolt", 5, 0.25)
        self.assertEqual(self.run_("total").stdout.strip(), "1.75")
    def test_6_bad_input(self):
        for args in (("add", "x", 0, 1), ("add", "x", "two", 1), ("add", "x", 1, -1), ("add", "x", 1.5, 1), ("remove", "x", -1)):
            r = self.run_(*args); self.assertEqual(r.returncode, 2, args); self.assertTrue(r.stderr.strip(), args)
        self.assertEqual(self.stock(), {})
'''

def inv_ref(w):
    write(w, "inventory.py", '''
        import json, sys


        def load():
            try: return json.load(open("inventory.json"))
            except FileNotFoundError: return {}


        def fail(msg, code):
            print(msg, file=sys.stderr); return code


        def qty_of(text):
            try: n = int(text)
            except ValueError: return None
            return n if n > 0 else None


        def main(argv):
            stock = load()
            cmd = argv[0] if argv else ""
            if cmd == "list" and len(argv) == 1:
                for name in sorted(stock): print("%s %d %.2f" % (name, stock[name]["qty"], stock[name]["price"]))
                return 0
            if cmd == "total" and len(argv) == 1:
                print("%.2f" % sum(v["qty"] * v["price"] for v in stock.values())); return 0
            if cmd == "add" and len(argv) == 4:
                q = qty_of(argv[2])
                try: p = float(argv[3])
                except ValueError: p = -1
                if q is None or p < 0: return fail("bad quantity or price", 2)
                stock[argv[1]] = {"qty": stock.get(argv[1], {}).get("qty", 0) + q, "price": p}
            elif cmd == "remove" and len(argv) == 3:
                q = qty_of(argv[2])
                if q is None: return fail("bad quantity", 2)
                if argv[1] not in stock or stock[argv[1]]["qty"] < q: return fail("not enough in stock", 1)
                stock[argv[1]]["qty"] -= q
                if stock[argv[1]]["qty"] == 0: del stock[argv[1]]
            else:
                return fail("usage: inventory.py add|remove|list|total", 2)
            json.dump(stock, open("inventory.json", "w"))
            return 0


        if __name__ == "__main__":
            sys.exit(main(sys.argv[1:]))
        ''')

# ---------------------------------------------------------------- shop total (test): the bug is spread over three files
def shop_setup(w):
    write(w, "shop/__init__.py", "")
    write(w, "shop/pricing.py", '''
        def line_total(price, qty):
            """Price of one cart line."""
            return price * qty


        def apply_discount(amount, percent):
            """Take percent off an amount."""
            return amount - amount * percent / 100
        ''')
    write(w, "shop/tax.py", '''
        RATES = {"standard": 0.21, "reduced": 0.09, "zero": 0.0}


        def add_tax(amount, band="standard"):
            """Amount including tax for the given band."""
            return amount * (1 + RATES[band])
        ''')
    write(w, "shop/cart.py", '''
        from .pricing import line_total, apply_discount
        from .tax import add_tax


        def total(lines, discount_percent=0):
            """Total to pay for a cart, in euros, rounded to cents (halves round up).

            lines is a list of (price, qty, tax_band). The discount is a percentage off the price before tax,
            applied to every line. Tax is then added per line according to its band."""
            amount = 0
            for price, qty, band in lines:
                amount += add_tax(line_total(price, qty))
            return round(apply_discount(amount, discount_percent), 2)
        ''')
    write(w, "README.md", "A tiny shop. `from shop.cart import total`. Tests: python3 -m unittest\n")

SHOP_PROMPT = """Accounting found that invoices are wrong. For a cart with one book at 10.00 (reduced tax band) the customer was charged
12.10 instead of 10.90, and a cart of three items at 0.35 each in the zero band with no discount came out at 1.05 one day
and 1.04 on a similar cart another day (0.345 x 3 = 1.035 must round to 1.04, and 2.675 must round to 2.68).
The code is in shop/. Find the causes and fix them so shop.cart.total matches its docstring."""

SHOP_TESTS = '''
import unittest
from shop.cart import total
class T(unittest.TestCase):
    def test_reduced_band(self): self.assertEqual(float(total([(10.00, 1, "reduced")])), 10.90)
    def test_zero_band(self): self.assertEqual(float(total([(0.35, 3, "zero")])), 1.05)
    def test_mixed(self): self.assertEqual(float(total([(10.00, 1, "reduced"), (20.00, 2, "standard")])), 59.30)
    def test_discount(self): self.assertEqual(float(total([(100.00, 1, "standard")], 10)), 108.90)
    def test_half_up(self): self.assertEqual(float(total([(2.675, 1, "zero")])), 2.68)
    def test_half_up_2(self): self.assertEqual(float(total([(0.345, 3, "zero")])), 1.04)
    def test_empty(self): self.assertEqual(float(total([])), 0.0)
'''

def shop_ref(w):
    write(w, "shop/cart.py", '''
        from decimal import Decimal, ROUND_HALF_UP
        from .tax import RATES


        def total(lines, discount_percent=0):
            amount = Decimal(0)
            for price, qty, band in lines:
                net = Decimal(str(price)) * qty * (Decimal(100) - Decimal(str(discount_percent))) / 100
                amount += net * (1 + Decimal(str(RATES[band])))
            return float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        ''')

# ---------------------------------------------------------------- parse_duration (test): extend to a written spec
def dur_setup(w):
    write(w, "durations.py", '''
        import re


        def parse_duration(text):
            """Seconds in a duration such as "1h30m"."""
            m = re.fullmatch(r"(\\d+)h(\\d+)m", text)
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60
        ''')
    write(w, "SPEC.md", '''
        # parse_duration(text) -> seconds (int or float)

        - Units: `d` days, `h` hours, `m` minutes, `s` seconds. Any subset, largest unit first: `2d`, `1h30m`, `45s`, `1d2h3m4s`.
        - Spaces between parts are allowed: `1h 30m`. Leading and trailing spaces are ignored. Letters may be upper case.
        - Numbers may have a decimal part: `1.5h` is 5400.
        - A bare number is seconds: `90` is 90.
        - Everything else raises ValueError: an empty string, unknown units (`5x`), a unit used twice (`1h2h`),
          units in the wrong order (`30m1h`), a negative number, or stray text.
        ''')

DUR_PROMPT = """durations.parse_duration only understands the form "1h30m" and crashes on everything else.
Extend it to the full behaviour described in SPEC.md in this folder."""

DUR_TESTS = '''
import unittest
from durations import parse_duration as p
class T(unittest.TestCase):
    def test_old(self): self.assertEqual(p("1h30m"), 5400)
    def test_single(self): self.assertEqual((p("2d"), p("45s"), p("10m")), (172800, 45, 600))
    def test_all(self): self.assertEqual(p("1d2h3m4s"), 93784)
    def test_spaces_case(self): self.assertEqual(p("  1H 30M "), 5400)
    def test_decimal(self): self.assertAlmostEqual(p("1.5h"), 5400)
    def test_bare(self): self.assertEqual(p("90"), 90)
    def test_empty(self):
        for bad in ("", "   "):
            with self.assertRaises(ValueError): p(bad)
    def test_unknown_unit(self):
        with self.assertRaises(ValueError): p("5x")
    def test_twice(self):
        with self.assertRaises(ValueError): p("1h2h")
    def test_order(self):
        with self.assertRaises(ValueError): p("30m1h")
    def test_negative_and_stray(self):
        for bad in ("-5m", "1h foo", "h"):
            with self.assertRaises(ValueError): p(bad)
'''

def dur_ref(w):
    write(w, "durations.py", '''
        import re

        UNITS = [("d", 86400), ("h", 3600), ("m", 60), ("s", 1)]
        NUM = r"(\\d+(?:\\.\\d+)?)"


        def parse_duration(text):
            t = text.strip().lower()
            if re.fullmatch(NUM, t):
                v = float(t); return int(v) if v == int(v) else v
            pattern = r"\\s*".join("(?:%s%s)?" % (NUM, u) for u, _ in UNITS)
            m = re.fullmatch(pattern, t)
            if not t or not m or not any(m.groups()): raise ValueError("not a duration: %r" % text)
            v = sum(float(g) * mult for g, (_, mult) in zip(m.groups(), UNITS) if g)
            return int(v) if v == int(v) else v
        ''')


def task(id, split, prompt, setup, tests, ref):
    return {"id": id, "split": split, "prompt": prompt, "setup": setup, "reference": ref,
            "check": lambda work, final, tests=tests: hidden_tests(work, tests)}


TASKS = [
    task("slugify", "tune", SLUG_PROMPT, slug_setup, SLUG_TESTS, slug_ref),
    task("merge", "tune", MERGE_PROMPT, merge_setup, MERGE_TESTS, merge_ref),
    task("paginate", "test", PAGE_PROMPT, page_setup, PAGE_TESTS, page_ref),
    task("inventory", "test", INV_PROMPT, inv_setup, INV_TESTS, inv_ref),
    task("shop", "test", SHOP_PROMPT, shop_setup, SHOP_TESTS, shop_ref),
    task("durations", "test", DUR_PROMPT, dur_setup, DUR_TESTS, dur_ref),
]
