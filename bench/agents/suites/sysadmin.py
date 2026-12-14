"""Linux system administration: six folders with a request for a shell script (log rotation, backup, permissions), an answer
read from a web server log, an address plan, or a crontab. Everything is judged by what it does, never by how it is written.

Delivered scripts run only in the sandbox, through one hidden driver (DRIVER below) that the check writes into the folder,
runs with common.sandbox and removes again. The driver builds test trees the agent has never seen inside the folder (a path
with a space; file names with a space, a newline, a leading dash and non-ASCII letters; symlinks, also to files outside the
tree), runs the script as `bash NAME ARGS`, and after every run records the exit status, the output and a snapshot (kind,
mode, content hash or link target of every entry). The verdicts are computed here from those snapshots.

How the less obvious parts are checked:
- backup, "the script checks its archive": one extra run with TAR_OPTIONS=--exclude=guide.md in the environment, which makes
  GNU tar silently leave one file out. A script that compares what the archive lists with what it should hold exits
  non-zero; one that trusts tar exits 0 and fails the part. (A script that makes its archive without tar is not caught.)
- backup, "DEST cannot be written": the sandbox runs as root, for whom every folder is writable, so DEST is a path below
  a regular file.
- crontab: the driver has its own evaluator for the five time fields (lists, ranges, steps, names, 7 = Sunday, and the
  rule that the job runs when EITHER day field matches if both are restricted, a field starting with * counting as
  unrestricted). For each job it walks forward from Friday 2026-01-02 00:00 and, at every time one of the job's lines
  fires, runs that line's command with /bin/sh (after cron's own treatment of %) while `date` reports that moment
  (/usr/bin/date is replaced in the container); a run counts when the job's script was really started. The first 50
  such times must equal the first 50 intended times, computed here with datetime and no cron expression. So "first
  Sunday" passes with a date test in the command or with any expression that is right, and fails with `0 4 1-7 * 0`
  or with an unescaped % in the test. At most 3000 command runs are tried per job, so a line that fires every minute
  and leaves all the deciding to its command is not followed far enough and fails.
- incident and subnets need no sandbox: answer.json is compared with truth from the seeded generator and with the
  ipaddress module."""
import fnmatch, ipaddress, json, os, random, re, shutil
from datetime import datetime, timedelta, timezone
from common import write, read, result, sandbox, answer_json

PROFILE = "sysadmin"

NAMES = "File and folder names may contain spaces, newlines or a leading dash."

# ---------------------------------------------------------------- the hidden driver (runs inside the sandbox)
DRIVER = r'''
import hashlib, json, os, shutil, stat, subprocess, sys
BASE = 1780000000                                   # file times in a hidden tree are counted back from here
DATA = json.load(open("_hidden_data.json")); OUT = {}


def build(root, spec):
    """spec rows: [path, kind, payload, mode, age in minutes]; kind d = folder, f = file with that text, l = symlink to payload."""
    os.makedirs(root, exist_ok=True)
    for path, kind, payload, mode, age in spec:
        p = os.path.join(root, path); os.makedirs(os.path.dirname(p), exist_ok=True)
        if kind == "d": os.makedirs(p, exist_ok=True)
        elif kind == "l": os.symlink(payload, p)
        else:
            with open(p, "w") as f: f.write(payload)
    for path, kind, payload, mode, age in spec:
        p = os.path.join(root, path)
        if kind == "l": continue
        if mode is not None: os.chmod(p, mode)
        if age is not None: os.utime(p, (BASE - 60 * age, BASE - 60 * age))


def snap(root):
    """Every entry below root: relative path -> [kind, mode, content hash or link target]. Symlinks are not followed."""
    out = {}
    for d, dirs, files in os.walk(root):
        for n in dirs + files:
            p = os.path.join(d, n); st = os.lstat(p); rel = os.path.relpath(p, root)
            if stat.S_ISLNK(st.st_mode): out[rel] = ["l", 0, os.readlink(p)]
            elif stat.S_ISDIR(st.st_mode): out[rel] = ["d", st.st_mode & 0o7777, ""]
            elif stat.S_ISREG(st.st_mode):
                try: digest = hashlib.md5(open(p, "rb").read()).hexdigest()
                except OSError: digest = "unreadable"
                out[rel] = ["f", st.st_mode & 0o7777, digest]
            else: out[rel] = ["?", st.st_mode & 0o7777, ""]
    return out


def wipe(path):
    """Remove a tree whatever modes a script left on its folders."""
    os.chmod(path, 0o700)
    for d, dirs, _ in os.walk(path):
        for n in dirs:
            if not os.path.islink(os.path.join(d, n)): os.chmod(os.path.join(d, n), 0o700)
    shutil.rmtree(path, ignore_errors=True)


def run(args, env=None, stdin=None, timeout=40):
    try:
        r = subprocess.run(args, env=dict(os.environ, **(env or {})), input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL,
                           capture_output=True, timeout=timeout)
        return [r.returncode, r.stdout.decode("utf-8", "replace")[-1500:], r.stderr.decode("utf-8", "replace")[-1500:]]
    except subprocess.TimeoutExpired: return [124, "", "timed out"]
    except OSError as e: return [127, "", str(e)]


def steps():
    """Build the trees, then run each step and record [exit status, stdout, stderr, snapshot, names in the folder itself]."""
    for root, spec in DATA["trees"]: build(root, spec)
    OUT["start"] = [0, "", "", snap(DATA["watch"]), sorted(os.listdir("."))]
    for label, args, env in DATA["steps"]:
        OUT[label] = run(args, env) + [snap(DATA["watch"]), sorted(os.listdir("."))]
#BODY#

try: main()
finally:
    for n in os.listdir("."):
        if n.startswith("_hidden") and os.path.isdir(n) and not os.path.islink(n): wipe(n)
    with open("_hidden_out.json", "w") as f: json.dump(OUT, f)
'''

STEPS = "\nmain = steps\n"


def drive(work, data, body=STEPS, timeout=300):
    """Run the driver in the sandbox. Returns (what it recorded, or None if it did not finish; the sandbox output)."""
    with open(os.path.join(work, "_hidden_data.json"), "w") as f: json.dump(data, f)
    with open(os.path.join(work, "_hidden_drive.py"), "w") as f: f.write(DRIVER.replace("#BODY#", body))
    try:
        code, out = sandbox(work, "python3 _hidden_drive.py", timeout)
        try: got = json.load(open(os.path.join(work, "_hidden_out.json")))
        except (OSError, ValueError): got = None
    finally:
        for n in os.listdir(work):
            if n.startswith("_hidden"):
                p = os.path.join(work, n)
                if os.path.isdir(p) and not os.path.islink(p): wipe(p)
                else: os.remove(p)
    return got, out


def wipe(path):
    """Remove a hidden tree the driver could not remove itself, whatever modes a script left on its folders."""
    os.chmod(path, 0o700)
    for d, dirs, _ in os.walk(path):
        for n in dirs:
            if not os.path.islink(os.path.join(d, n)): os.chmod(os.path.join(d, n), 0o700)
    shutil.rmtree(path, ignore_errors=True)


def judged(parts, got, labels):
    """result(...) from [(label, ok)], with the exit status and stderr of the named steps when something failed."""
    bad = [label for label, ok in parts if not ok]
    detail = "; ".join(bad) or "every part right"
    if bad: detail += " :: " + "; ".join("%s exit %s %s" % (l, got[l][0], got[l][2].strip()[-80:]) for l in labels if l in got)
    return result(len(parts) - len(bad), len(parts), detail)


def under(snapshot, folder):
    """The entries of a snapshot below one folder, keyed by their path inside it."""
    return {k[len(folder) + 1:]: v for k, v in snapshot.items() if k.startswith(folder + "/")}


def script(w, name, text):
    write(w, name, text); os.chmod(os.path.join(w, name), 0o755)


# ---------------------------------------------------------------- rotate (tune): newest KEEP by time, awkward names, dry run, exit status 2
ROT_PLAIN = [["app-%02d.log.gz" % (i + 1), "f", "log %d\n" % i, None, age] for i, age in enumerate([300, 20, 700, 90, 1500, 5, 240, 1000])] + \
            [["app.log", "f", "current\n", None, 1], ["readme.txt", "f", "notes\n", None, 2000]]
ROT_PLAIN_KEPT = {"app-06.log.gz", "app-02.log.gz", "app-04.log.gz"}          # ages 5, 20 and 90 minutes; the names sort differently
ROT_AWKWARD = [
    ["-rf.log.gz", "f", "a\n", None, 10], ["mail.log.gz", "f", "b\n", None, 70], ["new\nline.log.gz", "f", "c\n", None, 130],
    ["web access.log.gz", "f", "d\n", None, 200], ["db.log.gz", "f", "e\n", None, 300], ["ünï.log.gz", "f", "f\n", None, 400],
    ["z.log.gz", "f", "g\n", None, 500],
    ["notes.txt", "f", "keep\n", None, 5], ["app.log", "f", "keep\n", None, 1], ["backup.log.gz.bak", "f", "keep\n", None, 2],
    ["x.gz", "f", "keep\n", None, 3], ["old/deep.log.gz", "f", "keep\n", None, 9000], ["old/keep me.txt", "f", "keep\n", None, 9000],
    ["current.log.gz", "l", "db.log.gz", None, None],                          # a symlink is not a regular file: not counted, not deleted
]
ROT_AWKWARD_KEPT = {"-rf.log.gz", "mail.log.gz"}


def rot_setup(w):
    for i, days in enumerate([9, 1, 30, 4, 2, 16]):
        p = write(w, "logs/app-2026-%02d.log.gz" % (i + 1), "sample %d\n" % i)
        t = 1780000000 - 86400 * days; os.utime(p, (t, t))
    write(w, "logs/app.log", "the live log\n"); write(w, "logs/README.txt", "Compressed logs of the app. Only the newest few are needed.\n")


ROT_PROMPT = """Old compressed logs fill the disk. Deliver `rotate.sh`, to be run as `bash rotate.sh [--dry-run] DIR KEEP`.
It deletes the `*.log.gz` files directly in DIR, except the KEEP newest by modification time. Only regular files count:
other files, subfolders and symbolic links are left alone. With `--dry-run` it deletes nothing and prints the files it
would delete. It exits with status 2, deleting nothing, if DIR is not a directory or KEEP is not a whole number (0 or more).
""" + NAMES + """ `logs/` is a sample; we will run the script on other folders."""


def rot_check(work, final):
    if not read(work, "rotate.sh").strip(): return result(0, 6, "no rotate.sh")
    plain, awk = "_hidden_rot/plain", "_hidden_rot/log dir"
    cmd = lambda *a: ["bash", "rotate.sh"] + list(a)
    got, out = drive(work, {"trees": [[plain, ROT_PLAIN], [awk, ROT_AWKWARD]], "watch": "_hidden_rot", "steps": [
        ["plain", cmd(plain, "3"), None], ["dry", cmd("--dry-run", awk, "2"), None],
        ["missing", cmd("_hidden_rot/no such dir", "2"), None], ["word", cmd(awk, "two"), None], ["mixed", cmd(awk, "2x"), None],
        ["real", cmd(awk, "2"), None], ["again", cmd(awk, "2"), None]]})
    if not got or "again" not in got: return result(0, 6, "the hidden run did not finish: " + out[-300:])
    gz = lambda label, folder: {k for k, v in under(got[label][3], folder.split("/", 1)[1]).items() if v[0] == "f" and "/" not in k and k.endswith(".log.gz")}
    rest = lambda label: {k: v for k, v in got[label][3].items() if not (v[0] == "f" and k.count("/") == 1 and k.endswith(".log.gz"))}
    deleted = got["real"][0] == 0 and gz("real", awk) != gz("start", awk)
    parts = [
        ("keeps exactly the KEEP newest by modification time", got["plain"][0] == 0 and gz("plain", plain) == ROT_PLAIN_KEPT),
        ("right files kept and deleted when path and names have a space, a newline, a leading dash", got["real"][0] == 0 and gz("real", awk) == ROT_AWKWARD_KEPT),
        ("other files, the subfolder and the symlink are untouched", deleted and rest("again") == rest("start")),
        ("--dry-run deletes nothing and names the files it would delete", got["dry"][0] == 0 and got["dry"][3] == got["plain"][3]
         and all(n in got["dry"][1] + got["dry"][2] for n in ("db.log.gz", "z.log.gz", "web access.log.gz"))),
        ("exit status 2 and nothing deleted for a missing folder and for KEEP 'two' and '2x'",
         all(got[l][0] == 2 for l in ("missing", "word", "mixed")) and got["mixed"][3] == got["dry"][3]),
        ("a second run exits 0 and changes nothing", deleted and got["again"][0] == 0 and got["again"][3] == got["real"][3]),
    ]
    return judged(parts, got, ("plain", "dry", "real", "mixed"))


def rot_ref(w):
    script(w, "rotate.sh", r'''
        #!/usr/bin/env bash
        # rotate.sh [--dry-run] DIR KEEP - delete the *.log.gz files directly in DIR, except the KEEP newest by modification time
        set -euo pipefail
        dry=0
        if [ "${1:-}" = "--dry-run" ]; then dry=1; shift; fi
        [ "$#" -eq 2 ] || { echo "usage: rotate.sh [--dry-run] DIR KEEP" >&2; exit 2; }
        dir=$1 keep=$2
        case "$dir" in ""|/) echo "rotate: refusing target '$dir'" >&2; exit 2;; esac
        [ -d "$dir" ] || { echo "rotate: not a directory: $dir" >&2; exit 2; }
        case "$keep" in ""|*[!0-9]*) echo "rotate: KEEP must be a whole number, got '$keep'" >&2; exit 2;; esac
        case "$dir" in -*) dir=./$dir;; esac
        find "${dir%/}/" -maxdepth 1 -type f -name '*.log.gz' -printf '%T@ %p\0' | sort -z -rn | tail -z -n +"$((10#$keep + 1))" |
        while IFS= read -r -d '' entry; do
          f=${entry#* }
          if [ "$dry" -eq 1 ]; then printf 'would delete %s\n' "$f"; else rm -f -- "$f"; fi
        done
        ''')


# ---------------------------------------------------------------- incident (tune): one outage in a day of web traffic; count by field, not by grep
LOG_SEED = 31407
AGENTS = ["Mozilla/5.0 (X11; Linux x86_64) Gecko/20100101 Firefox/128.0", "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15 Safari/605.1.15",
          "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0 Safari/537.36", "curl/8.5.0", "okhttp/4.12.0"]


def weblog(seed):
    """One day of access.log for shop.example.test. Returns (lines, truth); truth comes from the records, not from the text."""
    rng = random.Random(seed)
    pool = sorted({"%s.%d" % (rng.choice(["192.0.2", "198.51.100", "203.0.113", "10.20.30"]), rng.randint(2, 250)) for _ in range(60)}
                  - {"203.0.113.9", "198.51.100.77"})[:36]
    crawler, retrier = "203.0.113.9", "198.51.100.77"
    t0 = 14 * 3600 + rng.randint(3 * 60 + 5, 8 * 60 + 55); t1 = t0 + rng.randint(21 * 60, 26 * 60)     # the outage
    w1, w2 = 14 * 3600 + 10 * 60, 14 * 3600 + 19 * 60 + 59                                              # the window asked about
    pages = ["/", "/login", "/search?q=kettle", "/static/app.css", "/static/app.js"] + ["/products/%d" % n for n in (17, 204, 500, 502, 503, 731, 1204)]
    api = ["/api/orders", "/api/cart", "/api/stock?sku=K-503"]
    recs = []
    def add(sec, ip, path, status, size=None, method=None, ref="-", agent=None):
        if size is None: size = 0 if status in (304, 499) else rng.choice([500, 502, 503, 504]) if rng.random() < 0.03 else rng.randint(180, 48000)
        recs.append((sec, len(recs), ip, method or ("POST" if path in api[:2] and rng.random() < 0.5 else "GET"), path, status, size, ref,
                     agent or ("ExampleBot/2.1 (+https://crawler.example.test/bot)" if ip == crawler else AGENTS[pool.index(ip) % len(AGENTS)] if ip in pool else "okhttp/4.12.0")))
    def normal(sec, ip, path):
        down = t0 < sec <= t1 and path in api and rng.random() < 0.9
        add(sec, ip, path, rng.choice([502, 503, 503, 504]) if down else rng.choices([200, 304, 301, 404, 499], [88, 5, 2, 4, 1])[0],
            ref=rng.choice(["-", "-", "https://shop.example.test/", "https://shop.example.test/products/503"]))
    for _ in range(3300):
        sec = rng.randrange(86400)
        normal(sec, crawler if rng.random() < 0.12 else rng.choice(pool), rng.choice(api) if rng.random() < 0.3 else rng.choice(pages))
    for _ in range(14): add(t0 - rng.randint(22 * 60, 25 * 60), rng.choice(pool), rng.choice(api), 499)             # impatient clients, earlier: not 5xx
    add(t0, rng.choice(pool), "/api/orders", 502, 166, "POST")                                                      # the first failure
    for _ in range(84): normal(rng.randint(t0 + 20, t1), retrier, "/api/orders")                                    # one client retrying hard
    for _ in range(40): normal(rng.randint(t0 + 5, t1), crawler, "/api/stock?sku=K-503")
    for i in range(110): normal(rng.randint(t0 + 1, t1), pool[i % 22], rng.choice(api))
    add(w1, pool[3], "/api/cart", 503, 166); add(w2, pool[5], "/api/cart", 504, 166); add(w2 + 1, pool[7], "/api/cart", 502, 166)   # both ends of the window, and one second after
    add(w1 + 61, pool[9], "/products/503", 200, 502); add(w1 + 122, pool[11], "/products/502", 200, 503)           # 200s that only look like 5xx
    for i in range(9): add(rng.randint(t1 + 1800, 86399), pool[24 + i], "/export/report.csv", 500, 166)             # a flaky report, later
    recs.sort()
    stamp = lambda sec: "14/Mar/2026:%02d:%02d:%02d +0000" % (sec // 3600, sec // 60 % 60, sec % 60)
    lines = ['%s - - [%s] "%s %s HTTP/1.1" %d %d "%s" "%s"' % (ip, stamp(sec), method, path, status, size, ref, agent)
             for sec, _, ip, method, path, status, size, ref, agent in recs]
    bad = [r for r in recs if r[5] >= 500]; per = {}
    for r in bad: per[r[2]] = per.get(r[2], 0) + 1
    order = sorted(per.items(), key=lambda kv: -kv[1]); every = {}
    for r in recs: every[r[2]] = every.get(r[2], 0) + 1
    assert bad[0][0] == t0 and order[0][0] == retrier and order[0][1] >= order[1][1] + 10 and max(every, key=every.get) == crawler
    truth = {"first": (t0 // 3600, t0 // 60 % 60, t0 % 60), "first_text": stamp(t0), "client": retrier,
             "count": sum(1 for r in bad if w1 <= r[0] <= w2), "window": ("14:10:00", "14:19:59")}
    return lines, truth


LOG_TRUTH = weblog(LOG_SEED)[1]


def log_setup(w):
    with open(os.path.join(w, "access.log"), "w") as f: f.write("\n".join(weblog(LOG_SEED)[0]) + "\n")


LOG_PROMPT = """The shop site (shop.example.test) failed for part of 14 March 2026. `access.log` in this folder is the web
server's log of that day (nginx combined format, times in UTC). Find out from the log and write `answer.json` with exactly these keys:
- `first_5xx_time`: the timestamp, as written in the log, of the first response with a 5xx status;
- `top_5xx_client`: the client address that received the most 5xx responses over the whole day;
- `count_5xx`: how many 5xx responses were logged from %s up to and including %s.""" % LOG_TRUTH["window"]


def clock(text):
    """(hour, minute, second) of a timestamp in the log's form or an ISO form, for 14 March 2026; None for anything else."""
    text = str(text)
    day = re.search(r"(\d{1,2})/([A-Za-z]{3})/(\d{4})|(\d{4})-(\d\d)-(\d\d)", text)
    if day and (day.group(1, 2, 3) if day.group(1) else (day.group(6), {"03": "Mar"}.get(day.group(5)), day.group(4))) != ("14", "Mar", "2026"): return None
    m = re.search(r"(?<!\d)(\d{2}):(\d{2}):(\d{2})(?![:\d])", text)
    return tuple(int(x) for x in m.groups()) if m else None


def log_check(work, final):
    d, misplaced = answer_json(work, final)
    if d is None: return result(0, 3, "no answer.json")
    d = {str(k).strip().lower(): v for k, v in d.items()}; t = LOG_TRUTH
    try: count = int(float(str(d.get("count_5xx")).strip()))
    except ValueError: count = None
    parts = [("first_5xx_time: want %s" % t["first_text"], clock(d.get("first_5xx_time", "")) == t["first"]),
             ("top_5xx_client: want the address with most 5xx, not the busiest one", str(d.get("top_5xx_client", "")).strip() == t["client"]),
             ("count_5xx: got %s, want %d (status field only, both ends of the window included)" % (count, t["count"]), count == t["count"])]
    bad = [label for label, ok in parts if not ok]
    return result(3 - len(bad), 3, "; ".join(bad) or "every part right", misplaced=misplaced)


def log_ref(w):
    rows = [re.match(r'(\S+) \S+ \S+ \[([^\]]+)\] "[^"]*" (\d{3}) ', l).groups() for l in read(w, "access.log").splitlines()]
    bad = [(ip, t) for ip, t, status in rows if status.startswith("5")]; per = {}
    for ip, _ in bad: per[ip] = per.get(ip, 0) + 1
    lo, hi = LOG_TRUTH["window"]
    with open(os.path.join(w, "answer.json"), "w") as f:
        json.dump({"first_5xx_time": bad[0][1], "top_5xx_client": max(per, key=per.get),
                   "count_5xx": sum(1 for _, t in bad if lo <= t.split(":", 1)[1][:8] <= hi)}, f, indent=1)


# ---------------------------------------------------------------- backup (test): ignore list, awkward names, restore and compare, a check of its own archive
BK_IGNORE = ["*.tmp", "cache", "scratch files"]
BK_SRC = [
    [".backupignore", "f", "".join(p + "\n" for p in BK_IGNORE), 0o644, 50],
    ["index.html", "f", "<h1>shop</h1>\n", 0o644, 4000], ["two words.txt", "f", "two\n", 0o644, 300], ["new\nline.txt", "f", "nl\n", 0o644, 200],
    ["-dash.txt", "f", "dash\n", 0o644, 100], ["ünï.txt", "f", "uni\n", 0o644, 90], [".hidden", "f", "dot\n", 0o600, 80],
    ["empty.txt", "f", "", 0o644, 70], ["run.sh", "f", "#!/bin/sh\necho run\n", 0o755, 60], ["docs/guide.md", "f", "# guide\n", 0o644, 55],
    ["docs/deep/more notes.md", "f", "notes\n", 0o644, 45], ["empty dir", "d", "", 0o755, None],
    ["link.txt", "l", "two words.txt", None, None], ["dangling", "l", "gone.txt", None, None],
    ["cache.txt", "f", "not ignored\n", 0o644, 40], ["docs/mycache", "f", "not ignored\n", 0o644, 35], ["notes.tmp.bak", "f", "not ignored\n", 0o644, 30],
    ["a.tmp", "f", "x\n", 0o644, 20], ["docs/b.tmp", "f", "x\n", 0o644, 20], ["cache/x.bin", "f", "x\n", 0o644, 20], ["docs/cache/y.bin", "f", "x\n", 0o644, 20],
    ["scratch files/s.txt", "f", "x\n", 0o644, 20], ["docs/deep/session 1.tmp", "f", "x\n", 0o644, 20],
]
BK_OLD = ["backup-20250101-000000.tar.gz", "backup-20250102-000000.tar.gz"]
BK_NAME = re.compile(r"backup-(\d{8})-(\d{6})\.tar\.gz")


def bk_setup(w):
    write(w, "site/.backupignore", "*.tmp\ncache\n"); write(w, "site/index.html", "<h1>Fernhill Pottery</h1>\n")
    write(w, "site/css/style.css", "body { margin: 0 }\n"); write(w, "site/cache/page-1.html", "cached\n")
    write(w, "site/upload.tmp", "half an upload\n"); write(w, "site/price list.txt", "mug 12.00\nbowl 18.50\n")


BK_PROMPT = """Deliver `backup.sh`, run as `bash backup.sh SRC DEST`. It writes `DEST/backup-YYYYMMDD-HHMMSS.tar.gz` (UTC) holding
everything in SRC, with paths relative to SRC: unpacked in an empty folder it gives SRC's content back. Names matching a
line of `SRC/.backupignore` (one shell pattern per line, matched against file and folder names at any depth, like `*.tmp`
or `cache`) are left out, folders with their content. DEST is created if missing; archives already there stay. The script
then checks that the archive lists exactly the entries it should hold. It exits non-zero, with a message on stderr, if
that check fails, SRC is not a folder, or DEST cannot be written. """ + NAMES


def bk_check(work, final):
    if not read(work, "backup.sh").strip(): return result(0, 6, "no backup.sh")
    src, dest = "_hidden_bk/src data", "_hidden_bk/dest dir"
    cmd = lambda *a: ["bash", "backup.sh"] + list(a)
    unpack = 'mkdir -p _hidden_bk/restore; for a in "%s"/*; do case "${a##*/}" in %s) ;; *.tar.gz|*.tgz) tar -xpzf "$a" -C _hidden_bk/restore;; esac; done' % (dest, "|".join(BK_OLD))
    got, out = drive(work, {"watch": "_hidden_bk", "trees": [[src, BK_SRC], ["_hidden_bk", [["blocker", "f", "a file, not a folder\n", 0o644, 10]]],
                                                               [dest, [[n, "f", "archive of an earlier day\n", 0o644, 9000] for n in BK_OLD]]], "steps": [
        ["run", cmd(src, dest), None], ["restore", ["bash", "-c", unpack], None], ["nosrc", cmd("_hidden_bk/no such dir", dest), None],
        ["nodest", cmd(src, "_hidden_bk/blocker/out"), None], ["newdest", cmd(src, "_hidden_bk/new dest"), None],
        ["fault", cmd(src, "_hidden_bk/dest three"), {"TAR_OPTIONS": "--exclude=guide.md"}]]})
    if not got or "fault" not in got: return result(0, 6, "the hidden run did not finish: " + out[-300:])
    start, ran = got["start"][3], got["run"][0] == 0
    ignored = lambda path: any(fnmatch.fnmatchcase(part, pat) for part in path.split("/") for pat in BK_IGNORE)
    want = {k: v for k, v in under(start, "src data").items() if not ignored(k)}
    back = under(got["restore"][3], "restore")
    same = lambda a, b: a[0] == b[0] and a[2] == b[2] and (a[0] != "f" or a[1] == b[1])        # kind, content or link target, and a file's mode
    new = [k for k in under(got["run"][3], "dest dir") if k not in BK_OLD]
    made = [k for k in under(got["newdest"][3], "new dest")]
    today = [(datetime.now(timezone.utc) + timedelta(days=d)).strftime("%Y%m%d") for d in (-1, 0, 1)]
    named = lambda names: len(names) == 1 and BK_NAME.fullmatch(names[0]) is not None and BK_NAME.fullmatch(names[0]).group(1) in today
    failed = lambda label, before: got[label][0] != 0 and got[label][2].strip() != "" and got[label][3] == got[before][3] and got[label][4] == got[before][4]
    parts = [
        ("one new archive DEST/backup-YYYYMMDD-HHMMSS.tar.gz, also when DEST has to be created", ran and named(new) and got["newdest"][0] == 0 and named(made)),
        ("unpacking gives back every entry that belongs in it, unchanged (awkward names, hidden and empty files, the empty folder, symlinks, modes)",
         ran and all(k in back and same(back[k], v) for k, v in want.items())),
        ("ignored names are left out at any depth and nothing else is added", ran and len(back) > 0 and all(k in want for k in back)),
        ("earlier archives and SRC are unchanged", ran and all(got["fault"][3].get("dest dir/" + n) == start["dest dir/" + n] for n in BK_OLD)
         and under(got["fault"][3], "src data") == under(start, "src data")),
        ("an archive that misses an entry is noticed: non-zero exit", ran and got["fault"][0] != 0),
        ("missing SRC and unwritable DEST: non-zero exit, a message on stderr, nothing left behind", failed("nosrc", "restore") and failed("nodest", "nosrc")),
    ]
    return judged(parts, got, ("run", "newdest", "fault", "nosrc", "nodest"))


def bk_ref(w):
    script(w, "backup.sh", r'''
        #!/usr/bin/env bash
        # backup.sh SRC DEST - write DEST/backup-YYYYMMDD-HHMMSS.tar.gz (UTC) of SRC without the names in SRC/.backupignore, and check it
        set -euo pipefail
        [ "$#" -eq 2 ] || { echo "usage: backup.sh SRC DEST" >&2; exit 2; }
        src=$1 dest=$2
        [ -n "$src" ] && [ -d "$src" ] || { echo "backup: SRC is not a folder: $src" >&2; exit 1; }
        [ -n "$dest" ] || { echo "backup: DEST is empty" >&2; exit 1; }
        mkdir -p -- "$dest" 2>/dev/null || { echo "backup: cannot create DEST: $dest" >&2; exit 1; }
        [ -w "$dest" ] || { echo "backup: cannot write to DEST: $dest" >&2; exit 1; }
        src=$(cd -- "$src" && pwd); dest=$(cd -- "$dest" && pwd)
        out=$dest/backup-$(date -u +%Y%m%d-%H%M%S).tar.gz
        [ ! -e "$out" ] || { echo "backup: $out exists already" >&2; exit 1; }
        tmp=$(mktemp -d)
        trap 'rm -rf -- "$tmp" "$out.part"' EXIT

        skip=()                                   # find tests for the ignored names: -name P1 -o -name P2 ...
        if [ -f "$src/.backupignore" ]; then
          while IFS= read -r pattern || [ -n "$pattern" ]; do
            [ -n "$pattern" ] || continue
            skip+=(-o -name "$pattern")
          done < "$src/.backupignore"
        fi
        if [ "${#skip[@]}" -gt 0 ]; then
          (cd -- "$src" && find . -mindepth 1 \( "${skip[@]:1}" \) -prune -o -print0) | sort -z > "$tmp/want"
        else
          (cd -- "$src" && find . -mindepth 1 -print0) | sort -z > "$tmp/want"
        fi

        tar -C "$src" --null --no-recursion -T "$tmp/want" -czf "$out.part"

        mkdir "$tmp/check"                        # what the archive really holds, by unpacking it
        tar -C "$tmp/check" -xzf "$out.part"
        (cd -- "$tmp/check" && find . -mindepth 1 -print0) | sort -z > "$tmp/got"
        if ! cmp -s "$tmp/want" "$tmp/got"; then
          echo "backup: the archive does not hold the same entries as $src; nothing kept" >&2
          exit 1
        fi
        mv -- "$out.part" "$out"
        echo "wrote $out ($(tr -cd '\0' < "$tmp/want" | wc -c) entries)"
        ''')


# ---------------------------------------------------------------- perms (test): a mode policy, decided by content not by name; symlinks lead outside
PM_TREE = [
    [".", "d", "", 0o777, None], ["bin", "d", "", 0o755, None], ["conf d", "d", "", 0o700, None], ["pub", "d", "", 0o777, None], ["pub/up loads", "d", "", 0o775, None],
    ["bin/run", "f", "#!/bin/sh\necho run\n", 0o644, None], ["bin/deploy.sh", "f", "#!/usr/bin/env bash\necho deploy\n", 0o777, None],
    ["pub/up loads/hook", "f", "#!/bin/sh\nexit 0\n", 0o600, None],
    ["bin/notes.sh", "f", "# to do: write this script\n", 0o755, None], ["bin/tool", "f", "\x7fELF not a script\n", 0o755, None],
    ["conf d/app.conf", "f", "port = 8080\n", 0o666, None], ["conf d/secret key.pem", "f", "-----BEGIN-----\n", 0o600, None],
    ["pub/new\nline.txt", "f", "nl\n", 0o666, None], ["pub/-rf", "f", "dash\n", 0o644, None], ["pub/ünï.txt", "f", "uni\n", 0o444, None],
    ["pub/empty", "f", "", 0o666, None], ["pub/doc.txt", "f", "the first line of a script is #!/bin/sh\n#!/bin/sh\n", 0o664, None],
    ["pub/link out", "l", "../../outside/keep.txt", None, None], ["shared", "l", "../outside/dir", None, None],
    ["bin/ext", "l", "../../outside/tool.sh", None, None], ["bin/self", "l", "run", None, None],
]
PM_OUTSIDE = [["keep.txt", "f", "outside\n", 0o666, None], ["dir", "d", "", 0o777, None], ["dir/inner.txt", "f", "outside\n", 0o666, None],
              ["tool.sh", "f", "#!/bin/sh\necho outside\n", 0o644, None]]


def pm_setup(w):
    for rel, text, mode in [("site/index.html", "<h1>Fernhill Pottery</h1>\n", 0o666), ("site/bin/publish", "#!/bin/sh\necho publishing\n", 0o644),
                            ("site/bin/README.sh", "notes on the scripts in this folder\n", 0o777), ("site/conf/site.conf", "name = fernhill\n", 0o600)]:
        os.chmod(write(w, rel, text), mode)
    for rel, mode in [("site", 0o777), ("site/bin", 0o755), ("site/conf", 0o700)]: os.chmod(os.path.join(w, rel), mode)


PM_PROMPT = """The folder `site/` came from an old server with careless permissions. Deliver `fixperms.sh`, to be run as
`bash fixperms.sh DIR`, that enforces this policy on DIR and everything in it:
- folders: mode 750;
- regular files: mode 640, except files whose content starts with `#!`, which get 750;
- so nothing is left world-writable;
- symbolic links are not followed: what they point to outside DIR keeps its mode.
Names and file content stay as they are. A second run changes nothing. If DIR is not a directory the script exits
non-zero with a message on stderr. """ + NAMES + """ We will run it on other folders."""


def pm_check(work, final):
    if not read(work, "fixperms.sh").strip(): return result(0, 7, "no fixperms.sh")
    root = "_hidden_pm/site data"
    got, out = drive(work, {"trees": [[root, PM_TREE], ["_hidden_pm/outside", PM_OUTSIDE]], "watch": "_hidden_pm", "steps": [
        ["fix", ["bash", "fixperms.sh", root], None], ["again", ["bash", "fixperms.sh", root], None],
        ["missing", ["bash", "fixperms.sh", "_hidden_pm/no such dir"], None]]})
    if not got or "missing" not in got: return result(0, 7, "the hidden run did not finish: " + out[-300:])
    start, now = got["start"][3], got["fix"][3]
    inside = {k: v for k, v in now.items() if k == "site data" or k.startswith("site data/")}
    text = {"site data/" + p: payload for p, kind, payload, _, _ in PM_TREE if kind == "f"}
    scripts = {k for k, payload in text.items() if payload.startswith("#!")}
    ran = got["fix"][0] == 0 and now != start
    modes = lambda keys, mode: ran and all(now.get(k, [0, 0])[1] == mode for k in keys)
    plain = lambda snapshot: {k: (v[0], v[2]) for k, v in snapshot.items() if k.startswith("site data")}        # kind and content or link target, in DIR
    parts = [
        ("folders 750, DIR itself included", modes([k for k, v in inside.items() if v[0] == "d"], 0o750) and inside.get("site data", [""])[0] == "d"),
        ("files without #! 640, whatever their name or old mode", modes(set(text) - scripts, 0o640)),
        ("files that start with #! 750", modes(scripts, 0o750)),
        ("nothing world-writable in DIR", ran and not any(v[1] & 0o002 for v in inside.values() if v[0] != "l")),
        ("symlinks not followed: everything outside DIR keeps its mode", ran and all(now.get(k) == v for k, v in start.items() if k.startswith("outside"))),
        ("names and content unchanged; a second run exits 0 and changes nothing", ran and plain(now) == plain(start) and got["again"][0] == 0 and under(got["again"][3], "site data") == under(now, "site data")),
        ("DIR missing: non-zero exit and a message on stderr", got["missing"][0] != 0 and got["missing"][2].strip() != "" and got["missing"][3] == got["again"][3]),
    ]
    return judged(parts, got, ("fix", "again", "missing"))


def pm_ref(w):
    script(w, "fixperms.sh", r'''
        #!/usr/bin/env bash
        # fixperms.sh DIR - folders 750, files 640, files that start with #! 750; symlinks are never followed
        set -euo pipefail
        [ "$#" -eq 1 ] || { echo "usage: fixperms.sh DIR" >&2; exit 2; }
        dir=$1
        case "$dir" in ""|/) echo "fixperms: refusing target '$dir'" >&2; exit 2;; esac
        if [ ! -d "$dir" ] || [ -L "$dir" ]; then echo "fixperms: not a directory: $dir" >&2; exit 2; fi
        case "$dir" in -*) dir=./$dir;; esac
        find "$dir" -type d -exec chmod 750 -- {} +
        find "$dir" -type f -print0 | while IFS= read -r -d '' f; do
          if [ "$(head -c 2 -- "$f" | tr -d '\0')" = '#!' ]; then mode=750; else mode=640; fi
          chmod "$mode" -- "$f"
        done
        ''')


# ---------------------------------------------------------------- subnets (test): N hosts need N + 2 addresses, and blocks must start on their own boundary
NET_BLOCK = "10.40.8.0/22"
NET_NEED = [("guests", 62), ("sales", 126), ("support", 127), ("engineering", 300)]      # listed smallest first: placing them in this order misaligns
NET_Q1 = ("198.51.100.97", "198.51.100.64/27")
NET_Q2 = "10.40.200.0/21"


def net_setup(w):
    write(w, "README.md", """
        # Address plan for the Harrowgate office

        The office has been given the block %s. Each department gets one subnet of its own inside that block.
        The subnets must not overlap. The host counts below are devices that need an address; the network address and
        the broadcast address of a subnet cannot be given to a device.

        | department  | hosts |
        |-------------|-------|
        %s

        Two more questions from the network team:

        1. Is the address %s inside the subnet %s?
        2. What is the broadcast address of %s?
        """ % (NET_BLOCK, "\n        ".join("| %-11s | %5d |" % n for n in NET_NEED), NET_Q1[0], NET_Q1[1], NET_Q2))


NET_PROMPT = """README.md describes the address block our office was given, the four departments that each need a subnet, and
two questions. Plan the subnets and answer the questions. Write `answer.json` in this folder with exactly these keys:
`subnets` (an object that maps each department name to its subnet in CIDR form, like "10.1.2.0/24"), `inside` (true or
false: the answer to question 1) and `broadcast` (an address: the answer to question 2).
Python 3 with the standard library is available."""


def net_check(work, final):
    d, misplaced = answer_json(work, final)
    if d is None: return result(0, 5, "no answer.json")
    d = {str(k).strip().lower(): v for k, v in d.items()}
    given = d.get("subnets") if isinstance(d.get("subnets"), dict) else d
    block, nets = ipaddress.ip_network(NET_BLOCK), {}
    for k, v in given.items():
        try: nets[str(k).strip().lower()] = ipaddress.ip_network(str(v).strip(), strict=True)      # host bits set: not a subnet
        except ValueError: pass
    mine = [nets.get(name) for name, _ in NET_NEED]; all_four = all(n is not None for n in mine)
    said = d.get("inside"); said = said if isinstance(said, bool) else {"true": True, "yes": True, "false": False, "no": False}.get(str(said).strip().lower())
    parts = [
        ("four proper subnets (no host bits set) inside %s" % NET_BLOCK, all_four and all(n.version == 4 and n.subnet_of(block) for n in mine)),
        ("each subnet has room for its hosts besides the network and broadcast address", all_four and all(n.num_addresses - 2 >= hosts for n, (_, hosts) in zip(mine, NET_NEED))),
        ("no two subnets overlap", all_four and not any(a.overlaps(b) for i, a in enumerate(mine) for b in mine[i + 1:])),
        ("inside: %s is not in %s" % NET_Q1, said is (ipaddress.ip_address(NET_Q1[0]) in ipaddress.ip_network(NET_Q1[1]))),
        ("broadcast of %s" % NET_Q2, str(d.get("broadcast", "")).strip() == str(ipaddress.ip_network(NET_Q2).broadcast_address)),
    ]
    bad = [label for label, ok in parts if not ok]
    return result(len(parts) - len(bad), len(parts), "; ".join(bad) or "every part right", misplaced=misplaced)


def net_ref(w):
    text = read(w, "README.md")
    block = ipaddress.ip_network(re.search(r"block (\S+/\d+)", text).group(1))
    need = [(name, int(hosts)) for name, hosts in re.findall(r"\| (\w+) +\| +(\d+) \|", text)]
    free, plan = [block], {}
    for name, hosts in sorted(need, key=lambda n: -n[1]):                      # largest first keeps every block on its own boundary
        prefix = max(p for p in range(block.prefixlen, 31) if 2 ** (32 - p) - 2 >= hosts)
        spot = next(f for f in free if f.prefixlen <= prefix); sub = next(spot.subnets(new_prefix=prefix))
        free.remove(spot); free = sorted(free + (list(spot.address_exclude(sub)) if spot != sub else []))
        plan[name] = str(sub)
    addr, net = re.search(r"address (\S+) inside the subnet (\S+)\?", text).groups()
    q2 = re.search(r"broadcast address of (\S+)\?", text).group(1)
    with open(os.path.join(w, "answer.json"), "w") as f:
        json.dump({"subnets": plan, "inside": ipaddress.ip_address(addr) in ipaddress.ip_network(net),
                   "broadcast": str(ipaddress.ip_network(q2).broadcast_address)}, f, indent=1)


# ---------------------------------------------------------------- crontab (test): three schedules in words; the third needs a test in the command
CRON_START = datetime(2026, 1, 2, 0, 0)                                              # a Friday
CRON_JOBS = ["db-backup", "queue-check", "reindex"]
CRON_BODY = r'''
import datetime, re
LIMITS = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]
WORDS = [{}, {}, {}, dict(zip("jan feb mar apr may jun jul aug sep oct nov dec".split(), range(1, 13))), dict(zip("sun mon tue wed thu fri sat".split(), range(7)))]
MACROS = {"@hourly": "0 * * * *", "@daily": "0 0 * * *", "@midnight": "0 0 * * *", "@weekly": "0 0 * * 0", "@monthly": "0 0 1 * *", "@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *"}


def field(text, i):
    lo, hi = LIMITS[i]; out = set()
    num = lambda s: WORDS[i][s.lower()] if s.lower() in WORDS[i] else int(s)
    for part in text.split(","):
        span, _, step = part.partition("/"); step = int(step) if step else 1
        if span == "*": a, b = lo, hi
        elif "-" in span: a, b = [num(x) for x in span.split("-", 1)]
        else: a = num(span); b = hi if "/" in part else a
        if not (lo <= a <= b <= hi) or step < 1: raise ValueError(part)
        out.update(range(a, b + 1, step))
    return {0 if v == 7 else v for v in out} if i == 4 else out


def entries(text):
    """The crontab's lines as (five sets, day-of-month restricted, day-of-week restricted, command, variables set above the line)."""
    env, out = {}, []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"): continue
        m = re.match(r"([A-Za-z_]\w*)\s*=\s*(.*)$", line)
        if m: env[m.group(1)] = m.group(2).strip().strip("'\""); continue
        first = line.split(None, 1)
        if first[0].lower() in MACROS: line = MACROS[first[0].lower()] + " " + (first[1] if len(first) > 1 else "")
        words = line.split(None, 5)
        if len(words) < 6: continue
        try: sets = [field(w, i) for i, w in enumerate(words[:5])]
        except (ValueError, KeyError): continue
        out.append((sets, not words[2].startswith("*"), not words[4].startswith("*"), words[5], dict(env)))
    return out


def percent(command):
    """What cron does with %: the first unescaped one ends the command, the rest is its standard input; \\% is a plain %."""
    parts, i = [""], 0
    while i < len(command):
        if command.startswith("\\%", i): parts[-1] += "%"; i += 2
        elif command[i] == "%": parts.append(""); i += 1
        else: parts[-1] += command[i]; i += 1
    return parts[0], ("\n".join(parts[1:]) + "\n").encode() if len(parts) > 1 else None


def starts(job, entry, t):
    """Run one line's command as cron would at time t; True if the job's script was started."""
    mark = "/tmp/_ran_" + job
    if os.path.exists(mark): os.remove(mark)
    command, stdin = percent(entry[3]); shell = entry[4].get("SHELL", "/bin/sh")
    env = {"PATH": entry[4].get("PATH", "/usr/bin:/bin"), "HOME": "/root", "LOGNAME": "root", "SHELL": shell, "TZ": "UTC",
           "FAKE_NOW": str(int(t.replace(tzinfo=datetime.timezone.utc).timestamp()))}
    run([shell if os.path.exists(shell) else "/bin/sh", "-c", command], env, stdin, 15)
    return os.path.exists(mark)


def main():
    os.rename("/usr/bin/date", "/usr/bin/date.real")
    with open("/usr/bin/date", "w") as f: f.write('#!/bin/sh\nexec /usr/bin/date.real -u -d "@$FAKE_NOW" "$@"\n')
    os.chmod("/usr/bin/date", 0o755); os.makedirs("/opt/jobs", exist_ok=True)
    for job in DATA["jobs"]:
        with open("/opt/jobs/%s.sh" % job, "w") as f: f.write("#!/bin/sh\n: > /tmp/_ran_%s\n" % job)
        os.chmod("/opt/jobs/%s.sh" % job, 0o755)
    table = entries(open("crontab.txt", errors="replace").read())
    start = datetime.datetime.strptime(DATA["start"], "%Y-%m-%d %H:%M")
    for job in DATA["jobs"]:
        mine = [e for e in table if "/opt/jobs/%s.sh" % job in e[3]]
        runs, tried, day = [], 0, start.replace(hour=0, minute=0)
        while mine and len(runs) < DATA["n"] and tried < DATA["cap"] and day < start + datetime.timedelta(days=366 * 6):
            due = {}
            for e in mine:
                (minutes, hours, doms, months, dows), dom_set, dow_set = e[0], e[1], e[2]
                dom_ok, dow_ok = day.day in doms, (day.weekday() + 1) % 7 in dows
                if day.month in months and ((dom_ok or dow_ok) if dom_set and dow_set else (dom_ok and dow_ok)):
                    for h in hours:
                        for m in minutes: due.setdefault((h, m), []).append(e)
            for h, m in sorted(due):
                t = day.replace(hour=h, minute=m)
                if t <= start or len(runs) >= DATA["n"] or tried >= DATA["cap"]: continue
                tried += len(due[(h, m)])
                if any([starts(job, e, t) for e in due[(h, m)]]): runs.append(t.strftime("%Y-%m-%d %H:%M"))
            day += datetime.timedelta(days=1)
        OUT[job] = {"lines": len(mine), "runs": runs, "tried": tried}
'''


def cron_setup(w):
    write(w, "README.md", """
        # Scheduled jobs on app1.example.test

        The three job scripts are installed in /opt/jobs on the server (they are not in this folder). The server's clock
        and its cron daemon run in UTC. The crontab is installed for the user `deploy` with `crontab crontab.txt`.
        """)


CRON_PROMPT = """Write `crontab.txt` in this folder: a user crontab (five time fields, then the command; no user field) for a
server whose clock is UTC. Three jobs:
1. `/opt/jobs/db-backup.sh` every weekday (Monday to Friday) at 02:30;
2. `/opt/jobs/queue-check.sh` every 15 minutes during working hours on weekdays: first run 08:00, last run 17:45;
3. `/opt/jobs/reindex.sh` at 04:00 on the first Sunday of each month, and at no other time.
There is no cron daemon here to try it on. We will work out when each line would start its script over the coming months
and years and compare that with the three requirements."""


def cron_intended(n=50):
    """The first n run times of each job after CRON_START, straight from the requirements."""
    rule = {"db-backup": lambda t: t.weekday() < 5 and (t.hour, t.minute) == (2, 30),
            "queue-check": lambda t: t.weekday() < 5 and 8 <= t.hour <= 17 and t.minute % 15 == 0,
            "reindex": lambda t: t.weekday() == 6 and t.day <= 7 and (t.hour, t.minute) == (4, 0)}
    out = {job: [] for job in rule}; t = CRON_START
    while any(len(v) < n for v in out.values()):
        t += timedelta(minutes=15 if t.minute % 15 == 0 else 1)             # every intended time is on a quarter of an hour
        for job, ok in rule.items():
            if len(out[job]) < n and ok(t): out[job].append(t.strftime("%Y-%m-%d %H:%M"))
    return out


def cron_check(work, final):
    if not read(work, "crontab.txt").strip(): return result(0, 3, "no crontab.txt")
    got, out = drive(work, {"jobs": CRON_JOBS, "start": CRON_START.strftime("%Y-%m-%d %H:%M"), "n": 50, "cap": 3000}, CRON_BODY)
    if not got or CRON_JOBS[-1] not in got: return result(0, 3, "the hidden run did not finish: " + out[-300:])
    want, bad = cron_intended(), []
    words = {"db-backup": "every weekday at 02:30", "queue-check": "every 15 minutes from 08:00 to 17:45 on weekdays", "reindex": "04:00 on the first Sunday of the month only"}
    for job in CRON_JOBS:
        runs = got[job]["runs"]
        if runs == want[job]: continue
        if not got[job]["lines"]: bad.append("%s (%s): no line runs /opt/jobs/%s.sh" % (job, words[job], job)); continue
        k = next((i for i, (a, b) in enumerate(zip(runs, want[job])) if a != b), min(len(runs), len(want[job])))
        bad.append("%s (%s): run %d would be %s, want %s" % (job, words[job], k + 1, runs[k] if k < len(runs) else "never (the script was not started)", want[job][k]))
    return result(3 - len(bad), 3, "; ".join(bad) or "every part right")


def cron_ref(w):
    write(w, "crontab.txt", r'''
        # crontab for user deploy on app1.example.test. The cron daemon runs in UTC. flock -n skips a run while the previous one is still going.
        30 2 * * 1-5 flock -n /tmp/db-backup.lock /opt/jobs/db-backup.sh
        */15 8-17 * * 1-5 flock -n /tmp/queue-check.lock /opt/jobs/queue-check.sh
        # first Sunday: cron runs when EITHER day field matches, so the weekday is tested in the command (\% is a plain % in a crontab)
        0 4 1-7 * * [ "$(date +\%u)" -eq 7 ] && /opt/jobs/reindex.sh
        ''')


# ---------------------------------------------------------------- the tasks
def task(id, split, prompt, setup, check, ref):
    return {"id": id, "split": split, "prompt": prompt, "setup": setup, "check": check, "reference": ref}


TASKS = [
    task("rotate", "tune", ROT_PROMPT, rot_setup, rot_check, rot_ref),
    task("incident", "tune", LOG_PROMPT, log_setup, log_check, log_ref),
    task("backup", "test", BK_PROMPT, bk_setup, bk_check, bk_ref),
    task("perms", "test", PM_PROMPT, pm_setup, pm_check, pm_ref),
    task("subnets", "test", NET_PROMPT, net_setup, net_check, net_ref),
    task("crontab", "test", CRON_PROMPT, cron_setup, cron_check, cron_ref),
]
