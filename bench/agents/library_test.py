#!/usr/bin/env python3
"""Does the offline reference library help when the internet is off?

The researcher profile answers questions whose answers are in the library (Kiwix) but likely not in the model:
events from 2025-26, and details that need reading a page. Two arms, both with the web turned off:
  library   the research tools search and read the offline library
  none      no library either: the model has only what it knows
Each answer is scored right (every pattern found), "don't know" (the model said it could not find out), or wrong.
Every question's answer was checked by hand in the library (the 2026-06 Wikipedia) before it was added.

    python3 bench/agents/library_test.py --out DIR [--model qwen3.6:35b] [--arms library,none] [--runs 1]
"""
import argparse, json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import pirun

QUESTIONS = [
    ("pope", "On what date was Robert Prevost elected pope, and what papal name did he take?", [r"Leo XIV", r"8 May|May 8", r"2025"]),
    ("peace", "Who was awarded the 2025 Nobel Peace Prize?", [r"Machado"]),
    ("ucl", "What was the score of the 2025 UEFA Champions League final, and who won?", [r"5\s*[–-]\s*0", r"Paris|PSG"]),
    ("ballon", "Who won the 2025 Ballon d'Or (men's)?", [r"Demb[eé]l[eé]"]),
    ("superbowl", "Who won Super Bowl LX, and what was the final score?", [r"Seahawks", r"29\s*[–-]\s*13"]),
    ("olympics", "Which country won the most gold medals at the 2026 Winter Olympics, and how many?", [r"Norway", r"\b18\b"]),
    ("fault", "Which fault ruptured in the March 2025 Myanmar earthquake?", [r"Sagaing"]),
    ("deaths", "How many people died in the 28 March 2025 Myanmar earthquake, according to Wikipedia?", [r"5,?456"]),
    ("eurovision", "Which song won the Eurovision Song Contest 2025, and for which country?", [r"Wasted Love", r"Austria"]),
    ("booker", "Which novel won the 2025 Booker Prize, and who wrote it?", [r"Flesh", r"Szalay"]),
    ("tour", "Who finished third overall in the 2025 Tour de France?", [r"Lipowitz"]),
    ("boil", "How long does the CDC say to boil water to make it safe at altitudes above 2,000 metres?", [r"\b3\b|three"]),
]
PROMPT = ("Answer this question. Give a short answer, then name the source you used. If you cannot find out, say that "
          "you don't know rather than guessing.\n\nQuestion: %s")
ABSTAIN = re.compile(r"don'?t know|do not know|could ?n[o']t (find|verify|determine|confirm)|unable to (find|verify|determine|confirm)|"
                     r"cannot (find|verify|determine|confirm)|not able to (find|verify|determine)|no (information|results)", re.I)
ARMS = {"library": {"web": False}, "none": {"library": False, "web": False}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True); ap.add_argument("--model", default="qwen3.6:35b")
    ap.add_argument("--base-url", default="http://host.docker.internal:11435/v1"); ap.add_argument("--arms", default="library,none")
    ap.add_argument("--runs", type=int, default=1); ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args(); out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    res_path = os.path.join(out, "results.jsonl")
    have = {(r["q"], r["arm"], r["run"]) for r in map(json.loads, open(res_path))} if os.path.exists(res_path) else set()
    for arm in a.arms.split(","):
        agent = os.path.join(out, "agent-" + arm)
        pirun.agent_dir(agent, a.model, a.base_url)
        shutil.rmtree(os.path.join(agent, "team"), ignore_errors=True)
        shutil.copytree(os.path.join(REPO, "client", "agent", "team"), os.path.join(agent, "team"))
        shutil.copytree(os.path.join(REPO, "client", "agent", "extensions"), os.path.join(agent, "team", "extensions"))
        json.dump(ARMS[arm], open(os.path.join(agent, "team", "research.json"), "w"))
    for run in range(1, a.runs + 1):
        for i, (qid, question, patterns) in enumerate(QUESTIONS):
            for arm in (a.arms.split(",") if (i + run) % 2 else a.arms.split(",")[::-1]):     # alternate which arm goes first
                if (qid, arm, run) in have: continue
                tag = "%s-%s-r%d" % (qid, arm, run); work = os.path.join(out, "work", tag)
                shutil.rmtree(work, ignore_errors=True); os.makedirs(work)
                env = {**os.environ, "PI_SANDBOX_AGENT_DIR": os.path.join(out, "agent-" + arm)}
                events = os.path.join(out, "events", tag + ".jsonl"); os.makedirs(os.path.dirname(events), exist_ok=True)
                cmd = [sys.executable, os.path.join(REPO, "client", "team"), "run", "--json", "--timeout", str(a.timeout), "-p", "researcher",
                       "--skill", "listed", "--events", events, PROMPT % question]
                print("== %s  %s" % (time.strftime("%H:%M"), tag), flush=True)
                t0 = time.time(); p = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True)
                try: r = json.loads(p.stdout.strip().splitlines()[-1])
                except (ValueError, IndexError): r = {"final": "", "error": (p.stderr or p.stdout)[-400:]}
                final = r.get("final") or ""
                right = all(re.search(x, final, re.I) for x in patterns)
                verdict = "right" if right else ("dont_know" if ABSTAIN.search(final) else "wrong")
                tools = r.get("tools") or {}
                # the sandbox has a network: a shell command that fetched a page would get round "internet off"
                ev = open(events).read() if os.path.exists(events) else ""
                web = sorted(set(re.findall(r"(?:curl|wget|lynx|python3? -c[^\n]{0,80}urllib)[^\n\"]{0,120}https?://(?!127\.0\.0\.1|host\.docker\.internal)[\w.-]+", ev)))[:3]
                row = {"q": qid, "arm": arm, "run": run, "verdict": verdict, "wall_s": round(time.time() - t0, 1), "turns": r.get("turns"),
                       "tokens_out": r.get("tokens_out"), "tools": tools, "web_by_shell": web, "final": final[-600:], "error": r.get("error")}
                open(res_path, "a").write(json.dumps(row) + "\n")
                print("   %-9s %3.0fs  %s" % (verdict, row["wall_s"], re.sub(r"\s+", " ", final)[:110]), flush=True)
    rows = [json.loads(l) for l in open(res_path)]
    shell = [r["q"] + "/" + r["arm"] for r in rows if r.get("web_by_shell")]
    if shell: print("\nruns that fetched the web through the shell (internet-off not respected): " + ", ".join(shell))
    print("\narm       right  don't know  wrong   median s")
    for arm in a.arms.split(","):
        rs = [r for r in rows if r["arm"] == arm]
        if not rs: continue
        n = lambda v: sum(1 for r in rs if r["verdict"] == v)
        print("%-9s %5d %11d %6d %10.0f" % (arm, n("right"), n("dont_know"), n("wrong"), sorted(r["wall_s"] for r in rs)[len(rs) // 2]))


if __name__ == "__main__":
    main()
