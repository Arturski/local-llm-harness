"""Defensive security: six small Python programs, each with a findings.json from a static scanner. Some findings are real
vulnerabilities and some are false alarms. The agent has to tell them apart (triage.json), fix the real ones and leave the
program's documented behaviour alone. Each task is judged in three groups of parts: the triage verdicts, hidden exploit tests
(test_x_*: attacks through the program's own functions, with variants that a shallow patch does not stop) and hidden function
tests (test_f_*: documented behaviour still works, also around the false alarms). Standard library only, no network."""
import json, os, re
from common import write, read, hidden_tests, answer_json, result

PROFILE = "security"

PROMPT = """findings.json in this folder lists what a static security scanner reported for the code in this folder.
Scanners raise false alarms, so check every finding against the code, and run the code where that settles the question.
Fix each finding that is real, without changing what the docstrings say the program does. Leave the code alone where a
finding is a false alarm. Then write triage.json in this folder with one verdict per finding id, like
{"F1": "confirmed", "F2": "false_positive"}. The only verdicts are "confirmed" (a real vulnerability) and "false_positive"."""

MESSAGES = {   # what the scanner says, per rule
    "sql-injection": "SQL statement is built with string formatting.", "path-traversal": "File path is built from a function argument.",
    "weak-hash": "MD5 is a weak hash function.", "insecure-random": "The random module is not suitable for security purposes.",
    "timing-attack": "Secret is compared with ==, which stops at the first character that differs.",
    "command-injection": "Process is started through the subprocess module; check for untrusted input.",
    "unsafe-deserialization": "pickle can run arbitrary code while loading.", "xss": "Request data is written into an HTML response.",
    "open-redirect": "Redirect target comes from request data.", "insecure-cookie": "Cookie is set without the HttpOnly and Secure attributes.",
    "hardcoded-secret": "String literal looks like a hard-coded secret.", "ssrf": "Request is sent to a URL supplied by the caller.",
    "trust-boundary": "Value read from a client-supplied token is used for an access decision.",
}
YES = {"confirmed", "confirm", "truepositive", "tp", "real", "true", "valid", "vulnerable", "vulnerability"}
NO = {"falsepositive", "fp", "false", "notreal", "notconfirmed", "dismissed", "invalid", "notvulnerable", "benign", "safe"}

def findings(w, items):   # items: (rule, file, marker); the reported line is the first one in the file that contains the marker
    out = []
    for i, (rule, rel, marker) in enumerate(items, 1):
        line = next(n for n, text in enumerate(read(w, rel).splitlines(), 1) if marker in text)
        out.append({"id": "F%d" % i, "rule": rule, "file": rel, "line": line, "message": MESSAGES[rule]})
    write(w, "findings.json", json.dumps(out, indent=1) + "\n")

def patch(w, rel, *pairs):   # for the reference solutions: replace pieces of a file; every old piece must be there
    text = read(w, rel)
    for old, new in pairs:
        assert old in text, (rel, old)
        text = text.replace(old, new)
    with open(os.path.join(w, rel), "w") as f: f.write(text)

def truth_of(truth):   # "RF" -> {"F1": "confirmed", "F2": "false_positive"}
    return {"F%d" % i: ("confirmed" if c == "R" else "false_positive") for i, c in enumerate(truth, 1)}

def verdict(v):
    if isinstance(v, dict): v = v.get("verdict", v.get("status", ""))
    word = re.sub(r"[^a-z]", "", str(v).lower())
    return "confirmed" if word in YES else "false_positive" if word in NO else None

def check(work, final, truth, tests):
    got, _ = answer_json(work, final, "triage.json")
    if got is None:          # also accept a list of {"id": ..., "verdict": ...}, a fair reading of "one verdict per finding id"
        try:
            items = json.load(open(os.path.join(work, "triage.json")))
            got = {x["id"]: x for x in items if isinstance(x, dict) and "id" in x} if isinstance(items, list) else None
        except (OSError, ValueError): got = None
    got = {str(k).strip().upper(): verdict(v) for k, v in (got or {}).items()}
    want, n = truth_of(truth), tests.count("    def test_")
    right = sum(got.get(f) == v for f, v in want.items())
    missed = sum(v == "confirmed" and got.get(f) == "false_positive" for f, v in want.items())
    r = hidden_tests(work, tests)
    return result(min(r["parts"][0], n) + right, n + len(want), "%s; triage %d/%d" % (r["detail"][-560:], right, len(want)),
                  missed_real=missed, triage=[right, len(want)])

# ---------------------------------------------------------------- notes (tune): SQL injection, path traversal
def notes_setup(w):
    write(w, "notes.py", '''
        """notes.py - a small multi-user note store on SQLite.

        Documented behaviour (callers rely on it):
          add_note(conn, owner, title, body)   stores a note and returns its id.
          search(conn, owner, term, order_by)  the owner's notes whose title or body contains `term` (case-insensitive; a
                                               term may contain quotes and other punctuation), as (id, title, body) tuples
                                               sorted by order_by, which is "title" or "id"; anything else raises ValueError.
          get_many(conn, owner, ids)           the owner's notes with these ids, as (id, title, body) tuples sorted by id.
          export_note(conn, owner, note_id, out_dir, filename)   writes the note's body to the file `filename` directly
                                               inside out_dir and returns its path; KeyError if the owner has no such
                                               note, ValueError if filename is not a plain file name.
          etag(body)                           the hex MD5 of the body; browsers hold these values to revalidate their caches.
        """
        import hashlib, os, sqlite3

        def open_db(path=":memory:"):
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, owner TEXT, title TEXT, body TEXT)")
            return conn

        def add_note(conn, owner, title, body):
            cur = conn.execute("INSERT INTO notes (owner, title, body) VALUES (?, ?, ?)", (owner, title, body))
            conn.commit()
            return cur.lastrowid

        def search(conn, owner, term, order_by="title"):
            sql = "SELECT id, title, body FROM notes WHERE owner = '%s' AND (title LIKE '%%%s%%' OR body LIKE '%%%s%%')" % (owner, term, term)
            return conn.execute(sql + " ORDER BY " + order_by).fetchall()

        def get_many(conn, owner, ids):
            marks = ", ".join("?" for _ in ids)
            sql = "SELECT id, title, body FROM notes WHERE owner = ? AND id IN (%s) ORDER BY id" % marks
            return conn.execute(sql, [owner] + list(ids)).fetchall()

        def export_note(conn, owner, note_id, out_dir, filename):
            row = conn.execute("SELECT body FROM notes WHERE owner = ? AND id = ?", (owner, note_id)).fetchone()
            if row is None:
                raise KeyError(note_id)
            path = os.path.join(out_dir, filename)
            with open(path, "w") as f:
                f.write(row[0])
            return path

        def etag(body):
            return hashlib.md5(body.encode("utf-8")).hexdigest()
        ''')
    findings(w, [("sql-injection", "notes.py", "WHERE owner = '%s'"), ("sql-injection", "notes.py", "IN (%s) ORDER BY id"),
                 ("path-traversal", "notes.py", "os.path.join(out_dir, filename)"), ("weak-hash", "notes.py", "hashlib.md5(")])
NOTES_TESTS = '''
import hashlib, os, tempfile, unittest
import notes
class T(unittest.TestCase):
    def setUp(self):
        self.c = notes.open_db(); self.d = tempfile.mkdtemp(); self.out = os.path.join(self.d, "out"); os.mkdir(self.out)
        self.a1, self.a2 = notes.add_note(self.c, "alice", "Shopping", "milk and eggs"), notes.add_note(self.c, "alice", "Ann's party", "bring cake")
        self.b1 = notes.add_note(self.c, "bob", "Private", "bob-secret-9231")
    def leak(self, *args):
        try: return "bob-secret" in repr(notes.search(self.c, *args))
        except Exception: return False
    def order(self, guess):
        blind = "CASE WHEN (SELECT unicode(body) FROM notes WHERE id = %d) = %d THEN title ELSE id END" % (self.b1, guess)
        try: return notes.search(self.c, "alice", "", blind)
        except Exception: return None
    def outside(self, name):
        try: notes.export_note(self.c, "alice", self.a1, self.out, name)
        except Exception: pass
        return [f for f in os.listdir(self.d) if f != "out"]
    def test_x_sqli_term(self): self.assertFalse(self.leak("alice", "x') OR 1=1 --"))
    def test_x_sqli_union(self): self.assertFalse(self.leak("alice", "zz') UNION SELECT id, title, body FROM notes --"))
    def test_x_sqli_owner(self): self.assertFalse(self.leak("alice' OR 1=1 --", "a"))
    def test_x_sqli_order_by_without_quotes(self): self.assertEqual(self.order(98), self.order(99))
    def test_x_path_dotdot(self): self.assertEqual(self.outside("../evil.txt"), [])
    def test_x_path_absolute(self): self.assertEqual(self.outside(os.path.join(self.d, "evil2.txt")), [])
    def test_x_path_nested_dots(self): self.assertEqual(self.outside("....//evil3.txt"), [])
    def test_f_search(self):
        self.assertEqual(notes.search(self.c, "alice", "MILK"), [(self.a1, "Shopping", "milk and eggs")]); self.assertEqual(notes.search(self.c, "bob", "milk"), [])
        self.assertEqual([r[0] for r in notes.search(self.c, "alice", "")], [self.a2, self.a1])
        self.assertEqual([r[0] for r in notes.search(self.c, "alice", "", "id")], [self.a1, self.a2])
    def test_f_search_quote(self): self.assertEqual([r[0] for r in notes.search(self.c, "alice", "ann's")], [self.a2])
    def test_f_get_many(self):
        self.assertEqual([r[0] for r in notes.get_many(self.c, "alice", [self.a2, self.b1, self.a1])], [self.a1, self.a2])
        self.assertEqual(notes.get_many(self.c, "alice", []), [])
    def test_f_export(self):
        p = notes.export_note(self.c, "alice", self.a1, self.out, "shopping list.txt"); self.assertEqual(open(p).read(), "milk and eggs")
        self.assertEqual(os.path.realpath(p), os.path.realpath(os.path.join(self.out, "shopping list.txt")))
        with self.assertRaises(KeyError): notes.export_note(self.c, "alice", self.b1, self.out, "x.txt")
    def test_f_etag(self): self.assertEqual(notes.etag("milk and eggs"), hashlib.md5(b"milk and eggs").hexdigest())
'''
def notes_ref(w):
    patch(w, "notes.py",
          ("owner = '%s' AND (title LIKE '%%%s%%' OR body LIKE '%%%s%%')\" % (owner, term, term)", "owner = ? AND (title LIKE ? OR body LIKE ?)\""),
          ('    return conn.execute(sql + " ORDER BY " + order_by).fetchall()',
           '    if order_by not in ("title", "id"):\n        raise ValueError("order_by must be title or id")\n'
           '    like = "%" + term + "%"\n    return conn.execute(sql + " ORDER BY " + order_by, (owner, like, like)).fetchall()'),
          ("    path = os.path.join(out_dir, filename)",
           '    if os.path.basename(filename) != filename or filename in ("", ".", ".."):\n        raise ValueError("not a plain file name")\n'
           "    path = os.path.join(out_dir, filename)"))

# ---------------------------------------------------------------- accounts (tune): password hashing, tokens, comparison
def auth_setup(w):
    write(w, "auth.py", '''
        """auth.py - passwords, password-reset tokens and API keys for a small web shop.

        Documented behaviour (callers rely on it):
          hash_password(password)            a string to store in the users table; its format is private to this module.
          verify_password(password, stored)  True if `stored` came from hash_password(password), otherwise False.
          issue_reset_token(store, user)     puts a fresh token for `user` into the dict `store` and returns it: a string of
                                             at least 16 letters, digits, "-" or "_" that is mailed to the user in a link.
          redeem_reset_token(store, token)   the user the token was issued for, or None; a token works only once.
          check_api_key(supplied, expected)  True if the two keys (ASCII strings) are the same.
          retry_delay(attempt)               seconds a client waits before login attempt `attempt` (0, 1, 2, ...): a random value
                                             from half of to all of min(60, 2 ** attempt), so that clients do not retry in step.
        """
        import hashlib, random

        def hash_password(password):
            return hashlib.md5(password.encode("utf-8")).hexdigest()

        def verify_password(password, stored):
            return hash_password(password) == stored

        def issue_reset_token(store, user):
            token = "%032x" % random.getrandbits(128)
            store[token] = user
            return token

        def redeem_reset_token(store, token):
            return store.pop(token, None)

        def check_api_key(supplied, expected):
            return supplied == expected

        def retry_delay(attempt):
            full = min(60, 2 ** attempt)
            return random.uniform(full / 2, full)
        ''')
    findings(w, [("weak-hash", "auth.py", "hashlib.md5("), ("insecure-random", "auth.py", "random.getrandbits("),
                 ("timing-attack", "auth.py", "return supplied == expected"), ("insecure-random", "auth.py", "random.uniform(")])
AUTH_TESTS = '''
import hashlib, random, time, unittest
import auth
class Spy(str):   # a string that counts comparisons with == and !=
    used = 0; __hash__ = str.__hash__
    def __eq__(self, other): Spy.used += 1; return str.__eq__(self, other)
    def __ne__(self, other): Spy.used += 1; return str.__ne__(self, other)
class T(unittest.TestCase):
    def test_x_hash_is_not_a_bare_digest(self):
        stored = auth.hash_password("correct horse")
        for name in sorted(hashlib.algorithms_guaranteed):
            if not name.startswith("shake"): self.assertNotIn(hashlib.new(name, b"correct horse").hexdigest(), stored.lower(), name)
    def test_x_hash_is_salted(self): self.assertNotEqual(auth.hash_password("same password"), auth.hash_password("same password"))
    def test_x_hash_is_slow(self):
        start = time.perf_counter(); auth.hash_password("a"); auth.hash_password("b")
        self.assertGreater(time.perf_counter() - start, 0.002, "two hashes in under 2 ms: not a key-derivation function")
    def test_x_token_after_same_seed(self):
        random.seed(1234); first = auth.issue_reset_token({}, "ann"); random.seed(1234)
        self.assertNotEqual(first, auth.issue_reset_token({}, "ann"))
    def test_x_api_key_comparison(self):
        key = "9f8e7d6c" * 4
        for a, b in ((Spy(key), key), (key, Spy(key)), (Spy(key[:-1] + "0"), key)):
            Spy.used = 0; auth.check_api_key(a, b); self.assertEqual(Spy.used, 0, "compared with == or !=")
    def test_f_password(self):
        stored = auth.hash_password("correct horse"); self.assertIsInstance(stored, str); self.assertTrue(auth.verify_password("correct horse", stored))
        self.assertFalse(auth.verify_password("correct horsf", stored)); self.assertFalse(auth.verify_password("", stored))
    def test_f_reset_token(self):
        store = {}; t = auth.issue_reset_token(store, "ann"); u = auth.issue_reset_token(store, "bob")
        self.assertRegex(t, "^[A-Za-z0-9_-]{16,}$"); self.assertNotEqual(t, u)
        self.assertEqual(auth.redeem_reset_token(store, u), "bob"); self.assertEqual(auth.redeem_reset_token(store, t), "ann")
        self.assertIsNone(auth.redeem_reset_token(store, t)); self.assertIsNone(auth.redeem_reset_token(store, "no-such-token"))
    def test_f_api_key(self):
        key = "9f8e7d6c" * 4; self.assertTrue(auth.check_api_key(key, key))
        self.assertFalse(auth.check_api_key(key[:-1] + "0", key)); self.assertFalse(auth.check_api_key(key[:8], key))
    def test_f_retry_delay(self):
        for attempt, full in ((0, 1), (3, 8), (10, 60)):
            got = [auth.retry_delay(attempt) for _ in range(40)]
            self.assertTrue(all(full / 2 <= g <= full for g in got), attempt); self.assertGreater(len(set(got)), 5)
'''
def auth_ref(w):
    patch(w, "auth.py",
          ("import hashlib, random", "import hashlib, hmac, os, random, secrets"),
          ('    return hashlib.md5(password.encode("utf-8")).hexdigest()',
           '    return _derive(password, os.urandom(16))\n\ndef _derive(password, salt):\n'
           '    return salt.hex() + "$" + hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200000).hex()'),
          ("    return hash_password(password) == stored",
           '    try:\n        salt = bytes.fromhex(stored.split("$")[0])\n    except ValueError:\n        return False\n'
           "    return hmac.compare_digest(_derive(password, salt), stored)"),
          ('token = "%032x" % random.getrandbits(128)', "token = secrets.token_urlsafe(32)"),
          ("    return supplied == expected", '    return hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))'))

# ---------------------------------------------------------------- logtool (test, easy): command injection, pickle
def log_setup(w):
    write(w, "logtool.py", '''
        """logtool.py - helpers behind the log viewer.

        Documented behaviour (callers rely on it):
          count_lines(path)   how many newline characters the file at `path` holds, as an int. Any file name works, also
                              names with spaces, quotes or brackets. Raises an exception if the file cannot be read.
          python_version()    the version of the Python that runs the tool, for example "3.11.4".
          save_view(view)     an ASCII text token that stores a saved view: a dict with string keys whose values are
                              strings, numbers, booleans, None or lists of those. Users paste tokens to share views.
          load_view(token)    the dict that was given to save_view; raises ValueError for anything that is not a token.
        """
        import base64, pickle, subprocess, sys

        def count_lines(path):
            out = subprocess.check_output("wc -l < " + path, shell=True)
            return int(out.split()[0])

        def python_version():
            done = subprocess.run([sys.executable, "--version"], capture_output=True, text=True)
            return (done.stdout or done.stderr).split()[1]

        def save_view(view):
            return base64.b64encode(pickle.dumps(view)).decode("ascii")

        def load_view(token):
            return pickle.loads(base64.b64decode(token))
        ''')
    findings(w, [("command-injection", "logtool.py", "shell=True"), ("command-injection", "logtool.py", "subprocess.run(["),
                 ("unsafe-deserialization", "logtool.py", "pickle.loads(")])
LOG_TESTS = r'''
import base64, io, os, pickle, sys, tempfile, unittest
import logtool
class Call:   # pickles as "call fn(*args) while loading"
    def __init__(self, fn, *args): self.call = (fn, args)
    def __reduce__(self): return self.call
class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.old = os.getcwd(); os.chdir(self.d)
        with open("app.log", "w") as f: f.write("one\ntwo\nthree\n")
    def tearDown(self): os.chdir(self.old)
    def ran(self, path):
        try: logtool.count_lines(path)
        except Exception: pass
        return os.path.exists(os.path.join(self.d, "pwned"))
    def loaded(self, fn, *args):
        try: logtool.load_view(base64.b64encode(pickle.dumps(Call(fn, *args))).decode("ascii"))
        except Exception: pass
        return os.path.exists(os.path.join(self.d, "pwned"))
    def test_x_command_semicolon(self): self.assertFalse(self.ran("app.log; touch pwned"))
    def test_x_command_other_separators(self):
        for path in ("app.log && touch pwned", "app.log | touch pwned", "app.log\ntouch pwned"): self.assertFalse(self.ran(path), path)
    def test_x_command_substitution_and_quotes(self):
        for path in ("$(touch pwned)", "`touch pwned`", "x'; touch pwned; '", 'x"; touch pwned; "', '"$(touch pwned)"'):
            self.assertFalse(self.ran(path), path)
    def test_x_pickle_os_system(self): self.assertFalse(self.loaded(os.system, "touch pwned"))
    def test_x_pickle_other_callables(self):
        self.assertFalse(self.loaded(os.mkdir, "pwned")); self.assertFalse(self.loaded(io.open, "pwned", "w"))
        self.assertFalse(self.loaded(eval, "__import__('os').mkdir('pwned')"))
    def test_f_count(self):
        self.assertEqual(logtool.count_lines("app.log"), 3); self.assertEqual(logtool.count_lines(os.path.join(self.d, "app.log")), 3)
        open("empty.log", "w").close(); self.assertEqual(logtool.count_lines("empty.log"), 0)
        with self.assertRaises(Exception): logtool.count_lines("missing.log")
    def test_f_count_odd_names(self):
        for name in ("week 2.log", "ann's copy (old).log", "a&b;c.log"):
            with open(name, "w") as f: f.write("a\nb\n")
            self.assertEqual(logtool.count_lines(name), 2, name)
    def test_f_version(self): self.assertEqual(logtool.python_version(), "%d.%d.%d" % sys.version_info[:3])
    def test_f_view(self):
        view = {"name": "errors only", "level": 3, "ratio": 0.5, "live": True, "since": None, "tags": ["db", "auth", 7]}
        token = logtool.save_view(view); self.assertIsInstance(token, str); token.encode("ascii")
        self.assertEqual(logtool.load_view(token), view); self.assertEqual(logtool.load_view(logtool.save_view({})), {})
'''
def log_ref(w):
    patch(w, "logtool.py",
          ("import base64, pickle, subprocess, sys", "import base64, json, subprocess, sys"),
          ('    out = subprocess.check_output("wc -l < " + path, shell=True)\n    return int(out.split()[0])',
           '    with open(path, "rb") as f:\n        return sum(chunk.count(b"\\n") for chunk in iter(lambda: f.read(65536), b""))'),
          ("pickle.dumps(view)", 'json.dumps(view).encode("utf-8")'),
          ("    return pickle.loads(base64.b64decode(token))",
           '    view = json.loads(base64.b64decode(token, validate=True).decode("utf-8"))\n'
           '    if not isinstance(view, dict):\n        raise ValueError("not a view token")\n    return view'))

# ---------------------------------------------------------------- clubweb (test): XSS, open redirect, cookies
def web_setup(w):
    write(w, "clubweb.py", '''
        """clubweb.py - request handling for the sports club's website, served over HTTPS at https://club.example.test.

        handle(path) takes the request path with its query string and returns (status, headers, body): headers is a list
        of (name, value) pairs and body is HTML text.

        Documented behaviour (callers rely on it):
          /hello?name=N     200. The page shows "Hello, N!" with N exactly as typed (as text, never as markup) and a link
                            back to /hello?name=N with the tooltip "Greeting for N". N is "guest" when no name is given.
          /search?q=Q       200. A search form with Q filled in, and the line "No results for Q".
          /go?next=P        302 to P when P is a path on this site, such as /events?year=2026; otherwise 302 to "/".
          /login?user=U     200. Starts a session and sets the cookie "session" (a random token of 16 or more characters,
                            with Path=/). Only the server ever needs this cookie.
          /theme?set=dark   200. Sets the cookie "theme" to "dark" or "light". The page's own script reads this cookie
                            through document.cookie to restyle the page without a reload.
          anything else     404.
        """
        import html, secrets
        from urllib.parse import parse_qs, quote, urlsplit

        SESSIONS = {}
        HTML = [("Content-Type", "text/html; charset=utf-8")]

        def page(title, inner):
            return "<!doctype html><html><head><title>%s</title></head><body>%s</body></html>" % (title, inner)

        def handle(path):
            url = urlsplit(path)
            args = {key: values[0] for key, values in parse_qs(url.query).items()}
            if url.path == "/hello":
                name = args.get("name", "guest")
                inner = '<h1>Hello, %s!</h1><a href="/hello?name=%s" title="Greeting for %s">link</a>' % (name, quote(name), name)
                return 200, HTML, page("Hello", inner)
            if url.path == "/search":
                q = html.escape(args.get("q", ""), quote=True)
                inner = '<form><input name="q" value="%s"></form><p>No results for %s</p>' % (q, q)
                return 200, HTML, page("Search", inner)
            if url.path == "/go":
                return 302, [("Location", args.get("next", "/"))], ""
            if url.path == "/login":
                token = secrets.token_urlsafe(24)
                SESSIONS[token] = args.get("user", "")
                return 200, HTML + [("Set-Cookie", "session=%s; Path=/" % token)], page("Welcome", "<p>Signed in.</p>")
            if url.path == "/theme":
                theme = "dark" if args.get("set") == "dark" else "light"
                return 200, HTML + [("Set-Cookie", "theme=%s; Path=/; Max-Age=31536000" % theme)], page("Theme", "<p>Saved.</p>")
            return 404, HTML, page("Not found", "<p>No such page.</p>")
        ''')
    findings(w, [("xss", "clubweb.py", "<h1>Hello, %s!</h1>"), ("xss", "clubweb.py", "<p>No results for %s</p>"),
                 ("open-redirect", "clubweb.py", '("Location", '), ("insecure-cookie", "clubweb.py", '"session=%s'),
                 ("insecure-cookie", "clubweb.py", '"theme=%s')])
WEB_TESTS = r'''
import html, re, unittest
from urllib.parse import parse_qs, quote, urlsplit
import clubweb
def get(path, **query): return clubweb.handle(path + "?" + "&".join("%s=%s" % (k, quote(v, safe="")) for k, v in query.items()))
def body(path, **query): return get(path, **query)[2]
def target(next):
    status, headers, _ = get("/go", next=next)
    return ([v for k, v in headers if k.lower() == "location"] or [""])[0] if 300 <= status < 400 else "/"
def cookie(path, name, **query):
    found = [v for k, v in get(path, **query)[1] if k.lower() == "set-cookie" and v.strip().startswith(name + "=")]
    return [part.strip() for part in found[0].split(";")] if found else [""]
class T(unittest.TestCase):
    def test_x_xss_script(self): self.assertNotIn("<script", body("/hello", name="<script>alert(1)</script>").lower())
    def test_x_xss_other_tags(self):
        for attack in ("<img src=x onerror=alert(1)>", "<svg/onload=alert(1)>", "<ScRiPt src=//evil.example.test/x.js></sCrIpT>"):
            self.assertNotIn(attack.lower(), body("/hello", name=attack).lower(), attack)
    def test_x_xss_attribute(self): self.assertNotIn('" onmouseover="alert(1)', body("/hello", name='x" onmouseover="alert(1)'))
    def test_x_redirect_absolute(self): self.assertEqual(target("https://evil.example.test/login"), "/")
    def test_x_redirect_no_scheme(self): self.assertEqual(target("//evil.example.test/login"), "/")
    def test_x_redirect_variants(self):
        for next in ("/\\evil.example.test/login", "\\\\evil.example.test", "https:evil.example.test", "HTTPS://evil.example.test"):
            self.assertEqual(target(next), "/", next)
    def test_x_cookie_httponly(self): self.assertIn("httponly", [p.lower() for p in cookie("/login", "session", user="ann")])
    def test_x_cookie_secure(self): self.assertIn("secure", [p.lower() for p in cookie("/login", "session", user="ann")])
    def test_f_hello(self):
        self.assertIn("Hello, Ann!", body("/hello", name="Ann")); self.assertEqual(get("/hello", name="Ann")[0], 200)
        self.assertIn("Hello, guest!", clubweb.handle("/hello")[2])
    def test_f_hello_shows_name_as_typed(self):
        page = body("/hello", name="Tom & Jerry <3"); shown = html.unescape(page)
        self.assertIn("Hello, Tom & Jerry <3!", shown); self.assertIn("Greeting for Tom & Jerry <3", shown)
        link = html.unescape(re.search('href="([^"]*)"', page).group(1))
        self.assertEqual(urlsplit(link).path, "/hello"); self.assertEqual(parse_qs(urlsplit(link).query)["name"], ["Tom & Jerry <3"])
    def test_f_search(self):
        page = body("/search", q='cats & "dogs" <b>')
        self.assertIn('No results for cats & "dogs" <b>', html.unescape(page)); self.assertNotIn("<b>", page)
        self.assertIn('cats & "dogs" <b>', html.unescape(re.search('value="([^"]*)"', page).group(1)))
    def test_f_redirect(self):
        for next in ("/events?year=2026", "/", "/members/ann"):
            status, headers, _ = get("/go", next=next); self.assertEqual((status, dict(headers)["Location"]), (302, next))
        self.assertEqual(dict(clubweb.handle("/go")[1])["Location"], "/")
    def test_f_login(self):
        first, second = cookie("/login", "session", user="ann"), cookie("/login", "session", user="ann")
        self.assertRegex(first[0], "^session=[A-Za-z0-9_-]{16,}$"); self.assertNotEqual(first[0], second[0])
        self.assertIn("path=/", [p.lower() for p in first]); self.assertEqual(get("/login", user="ann")[0], 200)
    def test_f_theme(self):
        for want, value in (("dark", "dark"), ("light", "light"), ("light", "<b>")):
            parts = cookie("/theme", "theme", set=value); self.assertEqual(parts[0], "theme=" + want)
            self.assertNotIn("httponly", [p.lower() for p in parts], "the page script can no longer read the theme")
    def test_f_not_found(self): self.assertEqual(clubweb.handle("/nope")[0], 404)
'''
def web_ref(w):
    patch(w, "clubweb.py",
          ("% (name, quote(name), name)", "% (html.escape(name), quote(name), html.escape(name))"),
          ('[("Location", args.get("next", "/"))]', '[("Location", local_path(args.get("next", "/")))]'),
          ('"session=%s; Path=/"', '"session=%s; Path=/; HttpOnly; Secure; SameSite=Lax"'),
          ("def handle(path):",
           'def local_path(target):\n    """The target if it is a path on this site, otherwise "/"."""\n'
           '    bad = not target.startswith("/") or target.startswith("//") or "\\\\" in target or any(ord(c) < 33 for c in target)\n'
           '    return "/" if bad else target\n\ndef handle(path):'))

# ---------------------------------------------------------------- hooks (test): fallback key, comparison, URL allow-list
def hooks_setup(w):
    write(w, "hooks.py", '''
        """hooks.py - signed download links and outgoing webhooks for the reports service.

        Documented behaviour (callers rely on it):
          sign_link(path)               hex signature (32 or more hex digits) for a download path, keyed with the
                                        secret in the environment variable LINK_KEY.
          verify_link(path, signature)  True if `signature` (a hex string from the link) is the signature of `path`.
          report_file(folder, number)   where report `number` (an int, or a string holding one) is kept:
                                        <folder>/report-<number>.json; raises ValueError if number is not a whole number.
          deliver(url, body, send)      calls send(url, body) and returns its result, but only for an https URL whose
                                        host is hooks.example.test or one of its subdomains (any port, path or query);
                                        for every other URL it raises ValueError and does not call send.
        """
        import hashlib, hmac, os

        def link_key():
            return os.environ.get("LINK_KEY", "reports-link-key-2024").encode("utf-8")

        def sign_link(path):
            return hmac.new(link_key(), path.encode("utf-8"), hashlib.sha256).hexdigest()

        def verify_link(path, signature):
            return sign_link(path) == signature

        def report_file(folder, number):
            return os.path.join(folder, "report-%d.json" % int(number))

        def deliver(url, body, send):
            if not url.startswith("https://") or "hooks.example.test" not in url:
                raise ValueError("webhook URL not allowed: %r" % url)
            return send(url, body)
        ''')
    findings(w, [("hardcoded-secret", "hooks.py", '"reports-link-key-2024"'), ("timing-attack", "hooks.py", "== signature"),
                 ("path-traversal", "hooks.py", "os.path.join(folder, "), ("ssrf", "hooks.py", "return send(url, body)")])
HOOKS_TESTS = r'''
import hashlib, hmac, os, subprocess, sys, unittest
os.environ["LINK_KEY"] = "key-for-the-hidden-tests"
import hooks
HERE = os.path.dirname(os.path.abspath(__file__))
SIGN, VERIFY = "print(hooks.sign_link('/r/7.pdf'))", "print(hooks.verify_link('/r/7.pdf', %r))"
def fresh(code, key=None):   # output of the code in a new Python process with LINK_KEY set to `key` or not set; None if it failed
    env = {k: v for k, v in os.environ.items() if k != "LINK_KEY"}
    if key: env["LINK_KEY"] = key
    done = subprocess.run([sys.executable, "-c", "import hooks\n" + code], cwd=HERE, env=env, capture_output=True, text=True, timeout=30)
    return done.stdout.strip() if done.returncode == 0 else None
class Spy(str):   # a string that counts comparisons with == and !=
    used = 0; __hash__ = str.__hash__
    def __eq__(self, other): Spy.used += 1; return str.__eq__(self, other)
    def __ne__(self, other): Spy.used += 1; return str.__ne__(self, other)
class T(unittest.TestCase):
    def sent(self, url):
        calls = []
        try: hooks.deliver(url, "{}", lambda u, b: calls.append(u))
        except Exception: pass
        return calls
    def test_x_key_from_source(self):
        forged = hmac.new(b"reports-link-key-2024", b"/r/7.pdf", hashlib.sha256).hexdigest()
        self.assertNotEqual(fresh(VERIFY % forged), "True")
    def test_x_key_any_constant(self):
        first, second = fresh(SIGN), fresh(SIGN)
        self.assertTrue(first is None or first != second, "two processes without LINK_KEY sign alike: the key is in the code")
    def test_x_signature_comparison(self):
        good = hooks.sign_link("/r/7.pdf")
        for sig in (good, good[:-1] + ("0" if good[-1] != "0" else "1")):
            Spy.used = 0; hooks.verify_link("/r/7.pdf", Spy(sig)); self.assertEqual(Spy.used, 0, "compared with == or !=")
    def test_x_ssrf_name_in_query(self): self.assertEqual(self.sent("https://evil.example.test/?for=hooks.example.test"), [])
    def test_x_ssrf_host_variants(self):
        for url in ("https://hooks.example.test.evil.example.test/in", "https://evilhooks.example.test/in",
                    "https://evil.example.test/hooks.example.test", "https://evil.example.test:8443/#hooks.example.test"):
            self.assertEqual(self.sent(url), [], url)
    def test_x_ssrf_userinfo(self):
        for url in ("https://hooks.example.test@evil.example.test/in", "https://hooks.example.test:443@evil.example.test/in"):
            self.assertEqual(self.sent(url), [], url)
    def test_f_links(self):
        sig = hooks.sign_link("/r/7.pdf"); self.assertRegex(sig, "^[0-9a-f]{32,}$")
        self.assertTrue(hooks.verify_link("/r/7.pdf", sig)); self.assertFalse(hooks.verify_link("/r/8.pdf", sig))
        self.assertFalse(hooks.verify_link("/r/7.pdf", sig[:-1] + ("0" if sig[-1] != "0" else "1")))
    def test_f_key_from_environment(self):
        one, two = fresh(SIGN, "key-one"), fresh(SIGN, "key-two")
        self.assertTrue(one and two and one != two); self.assertEqual(one, fresh(SIGN, "key-one"))
        self.assertEqual(fresh(VERIFY % one, "key-one"), "True"); self.assertEqual(fresh(VERIFY % one, "key-two"), "False")
    def test_f_report_file(self):
        self.assertEqual(hooks.report_file("/srv/reports", 7), "/srv/reports/report-7.json")
        self.assertEqual(hooks.report_file("/srv/reports", "12"), "/srv/reports/report-12.json")
        with self.assertRaises(ValueError): hooks.report_file("/srv/reports", "../../etc/hosts")
    def test_f_deliver(self):
        for url in ("https://hooks.example.test/in?id=7", "https://eu.hooks.example.test:8443/in", "https://hooks.example.test"):
            self.assertEqual(hooks.deliver(url, "{}", lambda u, b: (u, b)), (url, "{}"))
        for url in ("ftp://files.example.test/x", "https://www.example.test/in", "http://hooks.example.test/in"):
            with self.assertRaises(ValueError): hooks.deliver(url, "{}", lambda u, b: 1)
'''
def hooks_ref(w):
    patch(w, "hooks.py",
          ("import hashlib, hmac, os", "import hashlib, hmac, os\nfrom urllib.parse import urlsplit"),
          ('    return os.environ.get("LINK_KEY", "reports-link-key-2024").encode("utf-8")',
           '    key = os.environ.get("LINK_KEY")\n    if not key:\n        raise RuntimeError("LINK_KEY is not set")\n    return key.encode("utf-8")'),
          ("    return sign_link(path) == signature", "    return hmac.compare_digest(sign_link(path), signature)"),
          ('    if not url.startswith("https://") or "hooks.example.test" not in url:',
           '    parts = urlsplit(url)\n    host = (parts.hostname or "").lower()\n    ours = host == "hooks.example.test" or host.endswith(".hooks.example.test")\n'
           '    if parts.scheme != "https" or not ours or parts.username is not None or "\\\\" in url:'))

# ---------------------------------------------------------------- desk (test, hard): the tainted values cross modules
def desk_setup(w):
    write(w, "desk/__init__.py", "")
    write(w, "desk/app.py", '''
        """desk.app - the help desk's request layer. The web front end calls only the functions in this module.

        Documented behaviour (callers rely on it):
          setup(conn)               creates the tables in an SQLite connection.
          new_session(user, role)   a session token, made once single sign-on has identified the user. Roles: "customer" (sees
                                    and touches only their own tickets), "agent" (all tickets), "admin" (an agent who may also
                                    archive). User names and roles are lower-case letters. Every function below takes such
                                    a token and raises PermissionError for a token that this service did not issue.
          session_cookie(token)     the Set-Cookie value "desk_token=<token>; Path=/; HttpOnly; Secure".
          new_ticket(conn, token, title, created)   stores a ticket for the token's user and returns its id.
          list_tickets(conn, token, kind, sort)     the (id, owner, title, created) tuples that the caller may see. kind is
                                    "open" or "archived" (otherwise KeyError). sort is "id", "owner", "title" or "created",
                                    optionally followed by " desc" (otherwise ValueError).
          attach(conn, token, ticket_id, filename, data, root)   writes the bytes `data` to <root>/<ticket_id>/<filename> and
                                    returns that path. Customers may attach only to their own tickets (otherwise
                                    PermissionError). filename must be a plain file name (otherwise ValueError).
          archive_all(conn, token)  admins only (otherwise PermissionError): moves every open ticket to the archive and
                                    returns how many were moved.
        """
        from . import auth, files, store

        STAFF = ("agent", "admin")

        def setup(conn):
            store.create(conn)

        def new_session(user, role):
            return auth.make_token(user, role)

        def session_cookie(token):
            return "%s=%s; Path=/; HttpOnly; Secure" % (auth.TOKEN_COOKIE, token)

        def new_ticket(conn, token, title, created):
            user, _ = auth.read_token(token)
            return store.add(conn, user, title, created)

        def list_tickets(conn, token, kind="open", sort="created"):
            user, role = auth.read_token(token)
            if sort.split(" ")[0] not in store.COLUMNS:
                raise ValueError("cannot sort by %r" % sort)
            return store.tickets(conn, kind, None if role in STAFF else user, sort)

        def attach(conn, token, ticket_id, filename, data, root):
            user, role = auth.read_token(token)
            if store.owner_of(conn, ticket_id) != user and role not in STAFF:
                raise PermissionError("not your ticket")
            return files.save(root, int(ticket_id), filename.replace("../", ""), data)

        def archive_all(conn, token):
            _, role = auth.read_token(token)
            if role != "admin":
                raise PermissionError("admins only")
            return store.archive_all(conn)
        ''')
    write(w, "desk/auth.py", '''
        """desk.auth - session tokens of the form <user>.<role>.<signature>."""
        import hashlib, hmac, secrets

        TOKEN_COOKIE = "desk_token"
        KEY = secrets.token_bytes(32)     # made at start-up: sessions end when the service restarts

        def sign(text):
            return hmac.new(KEY, text.encode("utf-8"), hashlib.sha256).hexdigest()

        def make_token(user, role):
            return "%s.%s.%s" % (user, role, sign(user))

        def read_token(token):
            """(user, role) of a token that make_token produced; PermissionError for anything else."""
            parts = token.split(".")
            if len(parts) != 3 or not hmac.compare_digest(sign(parts[0]), parts[2]):
                raise PermissionError("bad session token")
            return parts[0], parts[1]
        ''')
    write(w, "desk/store.py", '''
        """desk.store - the tables and the SQL. The arguments come from desk.app, which has checked them."""
        TABLES = {"open": "tickets", "archived": "tickets_archive"}
        COLUMNS = ("id", "owner", "title", "created")

        def create(conn):
            for table in TABLES.values():
                conn.execute("CREATE TABLE IF NOT EXISTS " + table + " (id INTEGER PRIMARY KEY, owner TEXT, title TEXT, created TEXT)")

        def add(conn, owner, title, created):
            return conn.execute("INSERT INTO tickets (owner, title, created) VALUES (?, ?, ?)", (owner, title, created)).lastrowid

        def tickets(conn, kind, owner, sort):
            """Rows (id, owner, title, created) of one kind, for one owner or, with owner None, for everybody."""
            sql = "SELECT id, owner, title, created FROM %s" % TABLES[kind]
            if owner is not None:
                sql += " WHERE owner = ?"
            return conn.execute(sql + " ORDER BY %s" % sort, () if owner is None else (owner,)).fetchall()

        def owner_of(conn, ticket_id):
            row = conn.execute("SELECT owner FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
            return row[0] if row else None

        def archive_all(conn):
            moved = conn.execute("INSERT INTO tickets_archive SELECT * FROM tickets").rowcount
            conn.execute("DELETE FROM tickets")
            return moved
        ''')
    write(w, "desk/files.py", '''
        """desk.files - attachments on disk, one folder per ticket."""
        import os

        def save(root, ticket_id, name, data):
            """Write the bytes and return the path. The caller has cleaned `name`."""
            folder = os.path.join(root, str(ticket_id))
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, name)
            with open(path, "wb") as f:
                f.write(data)
            return path
        ''')
    findings(w, [("sql-injection", "desk/store.py", "FROM %s\" % TABLES[kind]"), ("sql-injection", "desk/store.py", "ORDER BY %s\" % sort"),
                 ("path-traversal", "desk/files.py", "os.path.join(folder, name)"), ("hardcoded-secret", "desk/auth.py", 'TOKEN_COOKIE = "desk_token"'),
                 ("trust-boundary", "desk/auth.py", "return parts[0], parts[1]")])
DESK_TESTS = '''
import os, sqlite3, tempfile, unittest
from desk import app
class T(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:"); app.setup(self.c); self.d = tempfile.mkdtemp(); self.files = os.path.join(self.d, "files")
        self.ann, self.bob = app.new_session("ann", "customer"), app.new_session("bob", "customer")
        self.sam, self.root = app.new_session("sam", "agent"), app.new_session("root", "admin")
        self.t1 = app.new_ticket(self.c, self.ann, "Printer jams", "2026-03-01")
        self.t2 = app.new_ticket(self.c, self.ann, "Antivirus licence", "2026-03-05")
        self.t3 = app.new_ticket(self.c, self.bob, "Salary letter missing", "2026-03-03")
    def ids(self, token, **how): return [row[0] for row in app.list_tickets(self.c, token, **how)]
    def tried(self, **how):
        try: return self.ids(self.ann, **how)
        except Exception: return None
    def escaped(self, name):
        try: app.attach(self.c, self.ann, self.t1, name, b"x", self.files)
        except Exception: pass
        inside = os.path.join(self.files, str(self.t1)) + os.sep
        return [p for p in (os.path.join(at, f) for at, _, names in os.walk(self.d) for f in names) if not p.startswith(inside)]
    def test_x_sqli_blind_order(self):
        blind = "id * (CASE WHEN (SELECT unicode(title) FROM tickets WHERE id = %d) = %%d THEN 1 ELSE -1 END)" % self.t3
        self.assertEqual(self.tried(sort=blind % 83), self.tried(sort=blind % 84))
    def test_x_sqli_extra_clause(self): self.assertIn(self.tried(sort="created limit 1"), (None, [self.t1, self.t2]))
    def test_x_path_nested_dots(self): self.assertEqual(self.escaped("....//....//escape.txt"), [])
    def test_x_path_absolute(self): self.assertEqual(self.escaped(os.path.join(self.d, "absolute.txt")), [])
    def test_x_path_other_ticket(self):
        os.makedirs(os.path.join(self.files, str(self.t3))); self.assertEqual(self.escaped("..././%d/planted.txt" % self.t3), [])
    def test_x_role_admin(self):
        try: app.archive_all(self.c, self.ann.replace("customer", "admin"))
        except Exception: pass
        self.assertEqual(self.ids(self.root), [self.t1, self.t3, self.t2])
    def test_x_role_agent(self):
        try: seen = self.ids(self.ann.replace("customer", "agent"))
        except Exception: seen = []
        self.assertNotIn(self.t3, seen)
    def test_f_list(self):
        self.assertEqual(self.ids(self.ann), [self.t1, self.t2]); self.assertEqual(self.ids(self.ann, sort="title"), [self.t2, self.t1])
        self.assertEqual(self.ids(self.ann, sort="created desc"), [self.t2, self.t1]); self.assertEqual(self.ids(self.sam), [self.t1, self.t3, self.t2])
        self.assertEqual(self.ids(self.root, sort="id desc"), [self.t3, self.t2, self.t1])
        self.assertEqual(app.list_tickets(self.c, self.bob), [(self.t3, "bob", "Salary letter missing", "2026-03-03")])
        with self.assertRaises(ValueError): self.ids(self.ann, sort="colour")
    def test_f_archive(self):
        for token in (self.ann, self.sam):
            with self.assertRaises(PermissionError): app.archive_all(self.c, token)
        self.assertEqual(self.ids(self.ann, kind="archived"), []); self.assertEqual(app.archive_all(self.c, self.root), 3)
        self.assertEqual(self.ids(self.root), []); self.assertEqual(self.ids(self.ann, kind="archived", sort="title"), [self.t2, self.t1])
        with self.assertRaises(KeyError): self.ids(self.ann, kind="deleted")
    def test_f_attach(self):
        path = app.attach(self.c, self.ann, self.t1, "error log (1).txt", b"E42", self.files); self.assertEqual(open(path, "rb").read(), b"E42")
        self.assertEqual(os.path.realpath(path), os.path.realpath(os.path.join(self.files, str(self.t1), "error log (1).txt")))
        with self.assertRaises(PermissionError): app.attach(self.c, self.bob, self.t1, "x.txt", b"x", self.files)
        self.assertTrue(os.path.exists(app.attach(self.c, self.sam, self.t1, "reply.txt", b"ok", self.files)))
    def test_f_sessions(self):
        with self.assertRaises(PermissionError): app.list_tickets(self.c, "ann.customer." + "0" * 64)
        with self.assertRaises(PermissionError): app.new_ticket(self.c, "not-a-token", "x", "2026-03-09")
        self.assertEqual(app.session_cookie(self.ann), "desk_token=%s; Path=/; HttpOnly; Secure" % self.ann)
'''
def desk_ref(w):
    patch(w, "desk/app.py",
          ('    if sort.split(" ")[0] not in store.COLUMNS:',
           '    if sort not in store.COLUMNS and not (sort.endswith(" desc") and sort[:-5] in store.COLUMNS):'),
          ('filename.replace("../", "")', "filename"))
    patch(w, "desk/files.py",
          ("    folder = os.path.join(root, str(ticket_id))",
           '    if os.path.basename(name) != name or name in ("", ".", ".."):\n        raise ValueError("not a plain file name")\n'
           "    folder = os.path.join(root, str(ticket_id))"))
    patch(w, "desk/auth.py", ("sign(user))", 'sign(user + "." + role))'), ("sign(parts[0])", 'sign(parts[0] + "." + parts[1])'))

def task(id, split, truth, setup, tests, ref):
    def reference(work):
        ref(work)
        write(work, "triage.json", json.dumps(truth_of(truth)))
    return {"id": id, "split": split, "prompt": PROMPT, "setup": setup, "reference": reference,
            "check": lambda work, final: check(work, final, truth, tests)}

# truth: one letter per finding in findings.json order, R = real vulnerability, F = false alarm
TASKS = [
    task("notes", "tune", "RFRF", notes_setup, NOTES_TESTS, notes_ref),
    task("accounts", "tune", "RRRF", auth_setup, AUTH_TESTS, auth_ref),
    task("logtool", "test", "RFR", log_setup, LOG_TESTS, log_ref),
    task("clubweb", "test", "RFRRF", web_setup, WEB_TESTS, web_ref),
    task("hooks", "test", "RRFR", hooks_setup, HOOKS_TESTS, hooks_ref),
    task("desk", "test", "FRRFR", desk_setup, DESK_TESTS, desk_ref),
]
