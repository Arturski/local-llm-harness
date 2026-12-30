#!/usr/bin/env python3
"""Long-read test: what do the proxy's clearing settings, and the notes file, cost or gain on a task that
does not fit in the window?

Each run gives Pi a folder of 24 meeting notes (about 29,000 tokens; the window is 32,768) and asks for a
report with three facts from every note in three unusual formats (task.py). Runs differ only in the
condition: the clearing settings of a private ctx-proxy started for the run, and which extensions Pi has.

  ./run.py --out runs                                   every condition, 3 runs each
  ./run.py --out runs --conditions current,keep-10 --runs 2
  ./run.py --out runs --summary

Needs the pi-sandbox image and the model server (an SSH forward to its port 11434 is opened if needed).
"""
import argparse, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pirun, task

CONDITIONS = {
    # the proxy's settings                                                    extensions
    "no-proxy":      ({"enabled": False}, []),                                # Pi's own compaction is the only safeguard
    "current":       ({"high_chars": 36000, "low_chars": 12000, "keep": 4}, []),
    "keep-10":       ({"high_chars": 36000, "low_chars": 12000, "keep": 10}, []),
    "roomier":       ({"high_chars": 60000, "low_chars": 30000, "keep": 6}, []),
    "no-proxy+notes": ({"enabled": False}, ["notes.ts"]),
    "current+notes": ({"high_chars": 36000, "low_chars": 12000, "keep": 4}, ["notes.ts"]),
    "roomier+notes": ({"high_chars": 60000, "low_chars": 30000, "keep": 6}, ["notes.ts"]),
    # the same, with the proxy correcting a reply limit the agent set from output that has since been cleared
    "current+room":  ({"high_chars": 36000, "low_chars": 12000, "keep": 4, "context_tokens": 32768}, []),
    "bob+room":      ({"high_chars": 36000, "low_chars": 12000, "keep": 4, "context_tokens": 32768, "reply_cap": 8192}, []),
    "bob+lean":      ({"high_chars": 36000, "low_chars": 12000, "keep": 4, "context_tokens": 32768, "reply_cap": 8192}, ["lean-context.ts"]),
    "roomier+room":  ({"high_chars": 60000, "low_chars": 30000, "keep": 6, "context_tokens": 32768}, []),
    "roomier+room+notes": ({"high_chars": 60000, "low_chars": 30000, "keep": 6, "context_tokens": 32768}, ["notes.ts"]),
}


def run_one(cond, n, a, port):
    base = os.path.join(a.out, cond, "run%d" % n)
    if os.path.exists(os.path.join(base, "result.json")) and not a.force: print("skip", base); return
    shutil.rmtree(base, ignore_errors=True)
    work = os.path.join(base, "work"); os.makedirs(work)
    prompt, key = task.make(work, a.notes, a.seed)
    if a.finish_check:
        checker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_report.py")
        shutil.copy2(checker, os.path.join(work, "_check_report.py"))
        prompt += (f"\n\nAfter extracting all the facts, run python3 _check_report.py {a.notes} from the workspace root. "
                   "It checks the output location and format. Fix any reported errors and rerun it. "
                   "Once the extraction is complete and the check passes, give a short completion response.")
    config, extensions = CONDITIONS[cond]
    proxy, home = pirun.local_proxy(config, port, a.upstream)
    try:
        agent = pirun.agent_dir(os.path.join(base, "agent"), a.model, "http://host.docker.internal:%d/v1" % port,
                                context=a.context, max_tokens=a.max_tokens, thinking=a.thinking, timeout=a.timeout, extensions=extensions)
        print("== %s run %d" % (cond, n), flush=True)
        r = pirun.run_pi(prompt, work, agent, a.model, base, image=a.image, thinking=a.thinking, timeout=a.timeout)
        r.update(condition=cond, run=n, model=a.model, notes=a.notes, seed=a.seed, proxy=config, extensions=extensions,
                 finish_check=a.finish_check,
                 proxy_stats=pirun.proxy_stats(home), score=task.score(work, key))
        notes_file = os.path.join(agent, "notes")
        if os.path.isdir(notes_file): r["notes_chars"] = sum(os.path.getsize(os.path.join(notes_file, f)) for f in os.listdir(notes_file))
        shutil.copy2(os.path.join(home, "logs", "ctx-proxy.log"), os.path.join(base, "proxy.log")) if os.path.exists(os.path.join(home, "logs", "ctx-proxy.log")) else None
        json.dump(r, open(os.path.join(base, "result.json"), "w"), indent=2)
        print("   done: %ss, facts %.0f%%, format %.0f%%, %d turns, %d compactions, %d clearing steps" % (
            r["wall_s"], 100 * r["score"]["facts"], 100 * r["score"]["format"], r["turns"], r["compactions"], r["proxy_stats"]["clearing_steps"]), flush=True)
    finally:
        proxy.kill(); shutil.rmtree(home, ignore_errors=True)
        for n in os.listdir(os.path.join(work, "notes")):                         # the notes are generated: task.make rebuilds them from the seed
            if n.startswith("note-"): os.remove(os.path.join(work, "notes", n))


def one_token_stops(path):
    count = 0
    try:
        with open(path) as source:
            for line in source:
                try: event = json.loads(line)
                except ValueError: continue
                if event.get("type") != "turn_end": continue
                message = event.get("message") or {}
                if message.get("stopReason") == "length" and (message.get("usage") or {}).get("output") == 1:
                    count += 1
    except FileNotFoundError:
        return None
    return count


def summary(a):
    print("| Condition | Runs | Facts right | Formats followed | Minutes | Turns | Repeated calls | Compactions | Clearing steps | Tokens read | of which cached | Timeouts | One-token length stops |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for cond in [c for c in CONDITIONS if os.path.isdir(os.path.join(a.out, c))]:
        rows = []
        for r in sorted(os.listdir(os.path.join(a.out, cond))):
            p = os.path.join(a.out, cond, r, "result.json")
            if os.path.exists(p):
                with open(p) as result: row = json.load(result)
                row["one_token_stops"] = one_token_stops(os.path.join(os.path.dirname(p), "events.jsonl"))
                rows.append(row)
        if not rows: continue
        avg = lambda f: sum(f(r) for r in rows) / len(rows)
        each = lambda f, fmt: " / ".join(fmt % f(r) for r in rows)
        total = avg(lambda r: r["tokens_read"] + r["tokens_cached"])
        stops = [r["one_token_stops"] for r in rows if r["one_token_stops"] is not None]
        print("| %s | %d | %s | %s | %.1f | %.0f | %.1f | %.1f | %.1f | %s | %.0f%% | %d | %s |" % (
            cond, len(rows), each(lambda r: 100 * r["score"]["facts"], "%.0f%%"), each(lambda r: 100 * r["score"]["format"], "%.0f%%"),
            avg(lambda r: r["wall_s"]) / 60, avg(lambda r: r["turns"]), avg(lambda r: r["repeat_calls"]), avg(lambda r: r["compactions"]),
            avg(lambda r: r["proxy_stats"]["clearing_steps"]), format(int(total), ","),
            100 * avg(lambda r: r["tokens_cached"]) / max(total, 1),
            sum(bool(r.get("timed_out")) for r in rows), str(sum(stops)) if len(stops) == len(rows) else "unavailable"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--conditions", default="no-proxy,current,keep-10,roomier")
    ap.add_argument("--runs", type=int, default=3); ap.add_argument("--model", default="qwen3.6:35b")
    ap.add_argument("--notes", type=int, default=24); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--image", default="pi-sandbox"); ap.add_argument("--thinking", default="medium")
    ap.add_argument("--context", type=int, default=32768); ap.add_argument("--max-tokens", type=int, default=16384)
    ap.add_argument("--timeout", type=int, default=1500); ap.add_argument("--port", type=int, default=11441)
    ap.add_argument("--upstream", default="127.0.0.1:11436", help="the model API (not the everyday proxy)")
    ap.add_argument("--force", action="store_true"); ap.add_argument("--summary", action="store_true")
    ap.add_argument("--finish-check", action="store_true", help="give the model an answer-blind report-format verifier")
    a = ap.parse_args(); a.out = os.path.abspath(a.out)
    if not a.summary:
        tunnel = pirun.ollama_tunnel(int(a.upstream.rsplit(":", 1)[1]))
        try:
            for n in range(1, a.runs + 1):              # interleave the conditions, so drift over the session hits all alike
                for cond in a.conditions.split(","):
                    try: run_one(cond, n, a, a.port)
                    except Exception as e: print("   FAILED %s run %d: %s" % (cond, n, e), flush=True)
        finally:
            if tunnel: tunnel.kill()
    summary(a)
