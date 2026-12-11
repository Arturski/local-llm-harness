#!/usr/bin/env python3
"""Judge the builds automatically: does each page load, draw, and react to keys?

For every run under --out this opens each .html page the model wrote in a headless browser (client/pagecheck)
and records the best one in the run's result.json under "auto":

  level 0  no page          the model left no .html file
  level 1  broken           an uncaught script error, or a file that fails to load
                            ("despite_errors" records what it shows anyway, if anything)
  level 2  nothing to see   loads cleanly, but the screen is blank or the 3D view is off screen
  level 3  draws            loads cleanly and shows a picture
  level 4  responds         and the picture or the readouts differ when keys are held, compared with leaving it alone

The page is served the way the model left it: its folder as the site root. A page that fails only because of
where it looks for three.js is checked again with those paths answered ("with_library_fix"), to tell a wrong
path from a broken game. Level 4 is the most this can say: it does not know whether the game is any good.

  ./judge.py --out results --three three            judge everything not yet judged (--force to redo)
  ./judge.py --out results --three three --compare hand-verdicts.json
  ./judge.py --out results --three three --local    use this machine's Chrome instead of the sandbox image
"""
import argparse, concurrent.futures, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PAGECHECK = os.path.join(os.path.dirname(os.path.dirname(HERE)), "client", "pagecheck")
KEYS = "w+ArrowUp+Shift+=+t:6 a+ArrowLeft:2"        # throttle and pitch in most layouts, then a turn
IDLE = "none:8"
LEVELS = ["no page", "broken", "nothing to see", "draws", "responds"]
LIBRARY_PREFIXES = ["/root/lib/js/three", "/lib/js/three", "/node_modules/three/build", "/three", "/vendor", "/lib", "/js", "/libs", ""]


def pagecheck(a, work, three, page, keys, fix):
    # the request was for something to play with no wifi, so the page gets no internet either
    args = [page, "--json", "--start", "--keys", keys, "--wait", "2"] + ([] if a.online else ["--offline"])
    if a.local:
        cmd = [PAGECHECK] + args + ["--root", work, "--shot", os.path.join(work, ".shot.jpg")]
        for p in LIBRARY_PREFIXES if fix else []: cmd += ["--alias", "%s/=%s" % (p, three)]
        cwd = work
    else:
        cmd = ["docker", "run", "--rm", "--entrypoint", "pagecheck", "-v", work + ":/root/sim", "-w", "/root/sim",
               "-v", PAGECHECK + ":/usr/local/bin/pagecheck:ro",      # this repository's copy, not the one built into the image
               "-v", three + ":/root/lib/js/three:ro", a.image] + args + ["--shot", "/root/sim/.shot.jpg"]
        for p in LIBRARY_PREFIXES if fix else []: cmd += ["--alias", "%s/=/root/lib/js/three" % p]
        cwd = None
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=240)
    try: return json.loads(r.stdout)
    except ValueError: return {"check_failed": (r.stderr or r.stdout).strip()[-300:]}


def numbers(text):
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", (text or "").replace(",", ""))]


def differs(idle, keyed):
    """Did holding keys lead somewhere different from leaving the page alone for the same time?"""
    why = []
    a, b = numbers(idle.get("page", {}).get("text")), numbers(keyed.get("page", {}).get("text"))
    if len(a) == len(b) and a:
        moved = sum(1 for x, y in zip(a, b) if abs(x - y) > max(2.0, 0.1 * max(abs(x), abs(y))))
        if moved: why.append("%d of %d numbers on the page ended up different" % (moved, len(a)))
    elif a or b:
        if idle.get("page", {}).get("text") != keyed.get("page", {}).get("text"): why.append("the text on the page ended up different")
    ga, gb = idle.get("picture", {}).get("grid"), keyed.get("picture", {}).get("grid")
    if ga and gb and len(ga) == len(gb):
        cells = sum(1 for p, q in zip(ga, gb) if sum(abs(x - y) for x, y in zip(p, q)) > 45)
        if cells >= 0.08 * len(ga): why.append("%d%% of the picture ended up different" % round(100 * cells / len(ga)))
    return why


def judge_page(a, work, three, page, fix):
    keyed = pagecheck(a, work, three, page, KEYS, fix)
    if "check_failed" in keyed: return {"page": page, "level": 1, "problems": ["the check itself failed: " + keyed["check_failed"]]}
    # an uncaught error or a missing file breaks a page; something the page only logs (a shader that failed, say) is kept apart
    fatal = [e for e in keyed["errors"] if not e.startswith("console: ")]
    out = {"page": page, "errors": fatal[:6], "logged_errors": [e[9:] for e in keyed["errors"] if e.startswith("console: ")][:6],
           "failed_requests": keyed["failed_requests"][:6], "problems": keyed["problems"]}
    if keyed.get("internet"): out["asks_the_internet_for"] = keyed["internet"][:6]
    pic, canv = keyed.get("picture", {}), [c for c in keyed.get("page", {}).get("canvases", []) if not c.get("hidden")]
    blank = pic.get("colours", 0) <= 2 or pic.get("commonest_share", 0) >= 0.995
    big = [c for c in canv if c["w"] * c["h"] >= 10000]
    unseen = keyed.get("main_view_off_screen") or (big and all(c["on_screen"] < 0.5 for c in big))
    seen = 2
    shot, kept = os.path.join(work, ".shot.jpg"), os.path.join(work, ".shot-keys.jpg")      # keep the picture taken after the keys
    if os.path.exists(shot): os.replace(shot, kept)
    if not (blank or unseen or keyed["failed_requests"]):
        idle = pagecheck(a, work, three, page, IDLE, fix)
        why = differs(idle, keyed) if "check_failed" not in idle else []
        seen = 4 if why else 3
        if why: out["responds_because"] = why
    if fatal or keyed["failed_requests"]:
        out["level"] = 1
        if seen > 2: out["despite_errors"] = LEVELS[seen]      # it draws (or answers the keys) and also throws an error
    else: out["level"] = seen
    out["verdict"] = LEVELS[out["level"]]
    if os.path.exists(kept): out["_shot"] = kept
    return out


def restore(run_dir, three):
    """A scratch copy of the run's folder, with the three.js copies the model made put back (they are not stored)."""
    src = os.path.join(run_dir, "work")
    tmp = tempfile.mkdtemp(prefix="judge-")
    work = os.path.join(tmp, "sim")
    shutil.copytree(src, work, symlinks=True) if os.path.isdir(src) else os.makedirs(work)
    try: copies = json.load(open(os.path.join(run_dir, "result.json"))).get("three_copies", [])
    except (OSError, ValueError): copies = []
    for c in copies:
        dst, s = os.path.join(work, c["path"]), os.path.join(three, c.get("source", ""))
        if os.path.exists(dst) or not os.path.exists(s): continue
        os.makedirs(os.path.dirname(dst) or work, exist_ok=True)
        shutil.copytree(s, dst) if os.path.isdir(s) else shutil.copy2(s, dst)
    return tmp, work


def judge_run(a, run_dir):
    three = os.path.abspath(a.three)
    tmp, work = restore(run_dir, three)
    try:
        pages = []
        for root, dirs, names in os.walk(work):
            dirs[:] = [d for d in dirs if not os.path.exists(os.path.join(root, d, "three.module.js")) and d not in ("node_modules", ".git")]
            pages += [os.path.relpath(os.path.join(root, n), work) for n in names if n.lower().endswith((".html", ".htm"))]
        if not pages: return {"level": 0, "verdict": LEVELS[0], "pages": 0}
        best = None
        size = {p: os.path.getsize(os.path.join(work, p)) for p in pages}
        pages = [p for p in pages if size[p] >= 0.1 * max(size.values())]      # not the scratch pages a model writes to try something
        for page in sorted(pages, key=lambda p: (p.count(os.sep), p != "index.html", p))[:4]:
            r = judge_page(a, work, three, page, fix=False)
            if r["level"] == 1 and r.get("failed_requests"):
                f = judge_page(a, work, three, page, fix=True)
                if f["level"] > 1: r["with_library_fix"] = {k: f[k] for k in ("level", "verdict", "problems") if k in f} | (
                    {"responds_because": f["responds_because"]} if "responds_because" in f else {})
                if f.get("_shot"): r["_shot"] = f["_shot"]
            if a.shots and r.get("_shot"):
                os.makedirs(a.shots, exist_ok=True)
                name = "%s-%s.jpg" % (os.path.basename(os.path.dirname(run_dir)), os.path.basename(run_dir))
                shutil.copy2(r["_shot"], os.path.join(a.shots, name))
            r.pop("_shot", None)
            if best is None or (r["level"], (r.get("with_library_fix") or {}).get("level", 0)) > (best["level"], (best.get("with_library_fix") or {}).get("level", 0)): best = r
        best["pages"] = len(pages)
        return best
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def runs(out):
    for m in sorted(os.listdir(out)):
        d = os.path.join(out, m)
        if not os.path.isdir(d): continue
        for r in sorted(os.listdir(d)):
            if os.path.exists(os.path.join(d, r, "result.json")): yield m, r, os.path.join(d, r)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True); ap.add_argument("--three", required=True)
    ap.add_argument("--image", default="pi-sandbox"); ap.add_argument("--local", action="store_true")
    ap.add_argument("--force", action="store_true"); ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--shots", help="folder to keep one screenshot per run in")
    ap.add_argument("--online", action="store_true", help="let the pages reach the internet (the default refuses it)")
    ap.add_argument("--compare", help="JSON file of hand verdicts, {\"model-slug/runN\": level}, judged with library paths answered")
    a = ap.parse_args()
    todo = [(m, r, d) for m, r, d in runs(a.out) if a.force or "auto" not in json.load(open(os.path.join(d, "result.json")))]
    def one(item):
        m, r, d = item
        auto = judge_run(a, d)
        p = os.path.join(d, "result.json"); res = json.load(open(p)); res["auto"] = auto
        json.dump(res, open(p, "w"), indent=2)
        print("judged %s/%s: %s" % (m, r, auto["verdict"]), flush=True)
    with concurrent.futures.ThreadPoolExecutor(max(1, a.jobs)) as ex: list(ex.map(one, todo))

    hand = json.load(open(a.compare)) if a.compare else {}
    print("\n| Model | Run | Automatic verdict | With library paths fixed |" + (" By hand | Agree |" if hand else ""))
    print("|---|---|---|---|" + ("---|---|" if hand else ""))
    agree = total = 0
    for m, r, d in runs(a.out):
        auto = json.load(open(os.path.join(d, "result.json"))).get("auto") or {}
        fix = (auto.get("with_library_fix") or {}).get("verdict", "")
        verdict = auto.get("verdict", "not judged") + (" (%s until an error)" % auto["despite_errors"] if auto.get("despite_errors") else "")
        row = "| %s | %s | %s | %s |" % (m, r[3:], verdict, fix)
        h = hand.get("%s/%s" % (m, r))
        if hand and h is not None:      # the hand verdicts were made with library paths answered, so compare on that footing
            same = (auto.get("with_library_fix") or auto).get("level") == h
            total += 1; agree += same
            row += " %s | %s |" % (LEVELS[h], "yes" if same else "NO")
        print(row)
    if total: print("\nAgreement with the hand verdicts: %d of %d" % (agree, total))


if __name__ == "__main__":
    main()
