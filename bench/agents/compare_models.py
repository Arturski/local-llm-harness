#!/usr/bin/env python3
"""Put the results of several models side by side: one benchmark folder per model, as run.py wrote them.

  python3 bench/agents/compare_models.py DIR [DIR ...] [--md FILE]

Each DIR is named after its model (run.py --out models/<model>). Per expert: did the expert's practical task pass,
and what share of its checked parts. Cross-expert tasks: the same, for one agent alone (solo) and for the team
(the project-manager plans, the experts do the steps). Time and output tokens show what each result cost.
"""
import argparse, json, os, sys

PER_AGENT_ARMS = ("profile", "plan")          # how each expert is used day to day: its profile; the project-manager plans


def load(d):
    rows = []
    p = os.path.join(d, "results.jsonl")
    if os.path.exists(p):
        for l in open(p):
            try: rows.append(json.loads(l))
            except ValueError: pass
    return rows


def cell(rs):
    if not rs: return "-"
    passed = sum(1 for r in rs if r.get("pass"))
    got = sum((r.get("parts") or [0, 1])[0] for r in rs); of = sum((r.get("parts") or [0, 1])[1] for r in rs)
    mark = "pass" if passed == len(rs) else "fail" if not passed else "%d/%d" % (passed, len(rs))
    return "%s %d/%d" % (mark, got, of)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dirs", nargs="+"); ap.add_argument("--md")
    a = ap.parse_args()
    dirs = [d for d in a.dirs if os.path.isfile(os.path.join(d, "results.jsonl"))]   # a glob also catches compare.md
    models = [(os.path.basename(os.path.normpath(d)), load(d)) for d in dirs]
    out = []
    suites = sorted({(r["suite"], r["task"]) for _, rows in models for r in rows if r["suite"] != "cross" and r["arm"] in PER_AGENT_ARMS})
    out += ["## Each expert's practical task", "", "| expert (task) | " + " | ".join(m for m, _ in models) + " |", "|---|" + "---|" * len(models)]
    for s, t in suites:
        out.append("| %s (%s) | " % (s, t) + " | ".join(cell([r for r in rows if r["suite"] == s and r["task"] == t and r["arm"] in PER_AGENT_ARMS]) for _, rows in models) + " |")
    tot = []
    for _, rows in models:
        rs = [r for r in rows if r["suite"] != "cross" and r["arm"] in PER_AGENT_ARMS]
        got = sum((r.get("parts") or [0, 1])[0] for r in rs); of = sum((r.get("parts") or [0, 1])[1] for r in rs) or 1
        mins = sum(r.get("wall_s") or 0 for r in rs) / 60
        tot.append("**%d of %d**, %d%% of parts, %.0f min" % (sum(1 for r in rs if r.get("pass")), len(rs), 100 * got / of, mins))
    out.append("| **all experts** | " + " | ".join(tot) + " |")
    cross = sorted({r["task"] for _, rows in models for r in rows if r["suite"] == "cross"})
    if cross:
        arms = sorted({r["arm"] for _, rows in models for r in rows if r["suite"] == "cross"})
        out += ["", "## Tasks that need several experts", "", "| task | arm | " + " | ".join(m for m, _ in models) + " |", "|---|---|" + "---|" * len(models)]
        for t in cross:
            for arm in arms:
                out.append("| %s | %s | " % (t, arm) + " | ".join(cell([r for r in rows if r["suite"] == "cross" and r["task"] == t and r["arm"] == arm]) for _, rows in models) + " |")
        for arm in arms:
            row = []
            for _, rows in models:
                rs = [r for r in rows if r["suite"] == "cross" and r["arm"] == arm]
                got = sum((r.get("parts") or [0, 1])[0] for r in rs); of = sum((r.get("parts") or [0, 1])[1] for r in rs) or 1
                row.append("**%d of %d**, %d%% of parts, %.0f min" % (sum(1 for r in rs if r.get("pass")), len(rs), 100 * got / of, sum(r.get("wall_s") or 0 for r in rs) / 60) if rs else "-")
            out.append("| **all** | %s | " % arm + " | ".join(row) + " |")
    trouble = []
    for m, rows in models:
        for r in rows:
            if r.get("stop") == "error" and not r.get("tokens_out"):     # the model never answered (it failed to load, the server refused): not a result
                trouble.append("- %s, %s %s %s: NO ANSWER FROM THE MODEL - this row is a setup failure, not a score" % (m, r["suite"], r["task"], r["arm"]))
            elif r.get("error") or r.get("tripped"):
                trouble.append("- %s, %s %s %s: %s" % (m, r["suite"], r["task"], r["arm"], (r.get("tripped") or r.get("error") or "")[:160].replace("\n", " ")))
    if trouble: out += ["", "## Runs that stopped early or errored", ""] + trouble
    text = "\n".join(out)
    print(text)
    if a.md: open(a.md, "w").write(text + "\n")


if __name__ == "__main__":
    main()
