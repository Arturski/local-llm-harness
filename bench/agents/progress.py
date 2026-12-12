#!/usr/bin/env python3
"""Where the benchmark queue is: what is done, what is running now, what is left, and a rough time to go.

  python3 bench/agents/progress.py --root DIR [--watch SECONDS] [--table]

DIR holds flightsim/queue*.sh (the queue: its MODELS, TASKS and SUITES lines say what will run), flightsim/queue*.log
(what it printed), flightsim/models/<model>/results.jsonl (one folder per model) and flightsim/agents-v1/results.jsonl
(the profile-against-plain-Pi benchmark). Nothing is changed; it only reads.
"""
import argparse, datetime, glob, importlib, json, os, re, statistics, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
sys.dont_write_bytecode = True


def rows(path):
    out = []
    if os.path.exists(path):
        for l in open(path):
            try: out.append(json.loads(l))
            except ValueError: pass
    return out


def the_queue(fs):
    """The queue script that is running, or else the newest one."""
    running = subprocess.run(["pgrep", "-fl", r"flightsim/queue[0-9]+\.sh"], capture_output=True, text=True).stdout
    names = re.findall(r"(queue\d+)\.sh", running)
    if names: return os.path.join(fs, max(names, key=lambda n: int(n[5:])) + ".sh"), True
    scripts = sorted(glob.glob(os.path.join(fs, "queue[0-9]*.sh")), key=lambda p: int(re.findall(r"\d+", os.path.basename(p))[0]))
    return (scripts[-1] if scripts else None), False


def setting(text, name):
    m = re.search(r'^%s="([^"]*)"' % name, text, re.M)
    return m.group(1) if m else ""


def mins(s):
    s = int(s or 0)
    return "%dh%02dm" % (s // 3600, s % 3600 // 60) if s >= 3600 else "%dm" % (s // 60)


def report(root):
    fs = os.path.join(root, "flightsim")
    q, alive = the_queue(fs)
    if not q: return "No queue script found under %s" % fs
    # a queue that only picks up where an earlier one stopped may leave a setting out: take it from the newest that has it
    older = sorted(glob.glob(os.path.join(fs, "queue[0-9]*.sh")), key=lambda p: -int(re.findall(r"\d+", os.path.basename(p))[0]))
    texts = [open(q).read()] + [open(p).read() for p in older if p != q]
    def first(name): return next((v for v in (setting(t, name) for t in texts) if v), "")
    text = texts[0]
    models = first("MODELS").split(); tasks = [t for t in first("TASKS").split(",") if t]
    suites = [s for s in first("SUITES").split(",") if s]
    try: cross_n = len(importlib.import_module("suites.cross").TASKS) * 2           # solo and team
    except Exception: cross_n = 8
    log = os.path.join(fs, os.path.basename(q)[:-3] + ".log")
    lines = open(log).read().splitlines() if os.path.exists(log) else []

    out = ["Benchmark queue: %s (%s), checked %s" % (os.path.basename(q), "RUNNING" if alive else "NOT RUNNING", time.strftime("%a %H:%M")), ""]
    walls_expert, walls_cross = [], []
    table, left_expert, left_cross, left_unknown = [], 0, 0, 0
    per_model_avg = {}
    for m in models:
        rs = rows(os.path.join(fs, "models", m.replace(":", "-"), "results.jsonl"))
        ex = [r for r in rs if r["suite"] != "cross"]; cr = [r for r in rs if r["suite"] == "cross"]
        walls_expert += [r["wall_s"] for r in ex if r.get("wall_s")]; walls_cross += [r["wall_s"] for r in cr if r.get("wall_s")]
        if ex: per_model_avg[m] = statistics.mean([r.get("wall_s") or 0 for r in ex])
        ep = sum(1 for r in ex if r.get("pass"))
        skip_cross = len(ex) >= len(tasks) and ep == 0
        e_txt = "%2d/%d done, %d pass" % (len(ex), len(tasks), ep) if ex else "%2d/%d" % (0, len(tasks))
        c_txt = "skipped (passed no expert task)" if skip_cross else ("%d/%d done, %d pass" % (len(cr), cross_n, sum(1 for r in cr if r.get("pass"))) if cr else "0/%d" % cross_n)
        t = sum(r.get("wall_s") or 0 for r in rs)
        table.append("  %-24s %-22s %-34s %s" % (m, e_txt, c_txt, mins(t) if t else "-"))
        left_expert += max(0, len(tasks) - len(ex))
        if not skip_cross: left_cross += max(0, cross_n - len(cr))
    out += ["MODEL COMPARISON  (expert tasks: one per expert; cross tasks: 4 tasks, each alone and as a team)",
            "  %-24s %-22s %-34s %s" % ("model", "expert tasks", "cross-expert tasks", "time used")] + table

    # the profile-against-plain-Pi benchmark that follows
    have = {(r["suite"], r["task"], r["arm"], r["run"]) for r in rows(os.path.join(fs, "agents-v1", "results.jsonl"))}
    want = set()
    for s in suites:
        try: mod = importlib.import_module("suites." + s)
        except Exception: continue
        arms = list(getattr(mod, "RUN", {}) or {}) or ["base", "profile"]
        for t in mod.TASKS:
            for run in ([1] if t["split"] == "tune" else [1, 2]):
                for a in arms: want.add((s, t["id"], a, run))
    left_v1 = len(want - have)
    out += ["", "AFTER THAT: each expert against plain Pi on the 35B (tuning tasks once, test tasks twice)",
            "  %d of %d runs done, %d to go" % (len(want & have), len(want), left_v1)]

    # what is running now: the last "== HH:MM  tag" line with no result line after it
    stage, now_tag, started = "", None, None
    for i, l in enumerate(lines):
        m1 = re.match(r"== (\d\d:\d\d) (\S.*): (each expert|cross-expert)", l)
        if m1: stage = "%s, %s" % (m1.group(2), "expert tasks" if m1.group(3) == "each expert" else "cross-expert tasks")
        elif re.match(r"== \d\d:\d\d \d+B profile benchmark|== \d\d:\d\d 35B", l): stage = l[9:]
        m2 = re.match(r"== (\d\d:\d\d)  (\S+)$", l)
        if m2: now_tag, started = m2.group(2), m2.group(1)
        elif now_tag and re.match(r"\s+(PASS|fail)\b", l): now_tag = None
    out += [""]
    if alive and now_tag:
        st = datetime.datetime.combine(datetime.date.today(), datetime.time(*map(int, started.split(":"))))
        if st > datetime.datetime.now(): st -= datetime.timedelta(days=1)
        out.append("RUNNING NOW: %s - %s, started %s (%s ago)" % (stage, now_tag, started, mins((datetime.datetime.now() - st).total_seconds())))
    elif alive: out.append("RUNNING NOW: %s (between runs)" % (stage or "waiting for the GPU"))
    else: out.append("RUNNING NOW: nothing - the queue script is not running")
    last = [l.strip() for l in lines if re.match(r"\s+(PASS|fail)\b", l)][-1:]
    if last: out.append("last finished: %s" % last[0])

    # a rough time to go: average minutes per run so far
    avg_e = statistics.mean(walls_expert) if walls_expert else 300
    avg_c = statistics.mean(walls_cross) if walls_cross else avg_e * 4
    avg_v = statistics.mean([per_model_avg.get(models[0], avg_e)]) if models else avg_e
    eta = left_expert * avg_e + left_cross * avg_c + left_v1 * avg_v
    out += ["", "LEFT: %d expert-task runs, %d cross-expert runs (models still to qualify included), %d profile runs" % (left_expert, left_cross, left_v1),
            "rough time to go: %s (from the average run so far: expert %s, cross %s%s; slow models like qwen3.8:27b take far longer)"
            % (mins(eta), mins(avg_e), mins(avg_c), "" if walls_cross else " guessed"),
            "", "For every result so far, model by model, add --table (pi-bench-status --table)."]
    return "\n".join(out)


def table(root):
    dirs = sorted(d for d in glob.glob(os.path.join(root, "flightsim", "models", "*")) if os.path.isdir(d) and not os.path.basename(d).startswith("_"))
    return subprocess.run([sys.executable, os.path.join(HERE, "compare_models.py")] + dirs, capture_output=True, text=True,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).stdout


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True); ap.add_argument("--watch", type=int, default=0, help="refresh every N seconds (Ctrl-C to stop)")
    ap.add_argument("--table", action="store_true", help="also print every result so far, model by model")
    a = ap.parse_args()
    while True:
        text = report(a.root) + ("\n\n" + table(a.root) if a.table else "")
        if a.watch: print("\033[2J\033[H" + text + "\n\n(refreshing every %ds; Ctrl-C to stop)" % a.watch, flush=True); time.sleep(a.watch)
        else: print(text); break


if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: pass
