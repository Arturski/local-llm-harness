#!/usr/bin/env python3
"""Read DIR/results.jsonl from bench/agents/run.py and print the comparison.   python3 bench/agents/report.py DIR [--md]

Per suite and arm: tasks passed out of runs with a 95% Wilson interval, mean share of check parts passed, minutes and
generated tokens per run. Then task by task, and the paired count: on how many (task, repeat) pairs one arm passed
where the other failed, with the two-sided sign-test probability of a split at least that uneven.
"""
import json, math, os, sys
from collections import defaultdict


def wilson(k, n, z=1.96):
    if not n: return (0.0, 0.0)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (max(0.0, (c - h) / d), min(1.0, (c + h) / d))


def sign_p(a, b):
    n = a + b
    if not n: return 1.0
    k = min(a, b); return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def main():
    d = sys.argv[1]; rows = [json.loads(l) for l in open(os.path.join(d, "results.jsonl"))]
    arms = sorted({r["arm"] for r in rows}, key=lambda a: ["base", "profile", "skill"].index(a) if a in ("base", "profile", "skill") else 9)
    by = defaultdict(list)
    for r in rows: by[(r["suite"], r["arm"])].append(r)
    mean = lambda xs: sum(xs) / len(xs) if xs else 0.0
    print("%-10s %-8s %9s  %-13s %6s %8s %8s %6s %8s" % ("suite", "arm", "passed", "95% interval", "parts", "minutes", "tokens", "steps", "stopped"))
    for s in sorted({r["suite"] for r in rows}) + ["ALL"]:
        for a in arms:
            rs = [r for r in rows if r["arm"] == a] if s == "ALL" else by[(s, a)]
            if not rs: continue
            k = sum(r["pass"] for r in rs); lo, hi = wilson(k, len(rs))
            print("%-10s %-8s %4d/%-4d  %3.0f%% to %3.0f%%   %4.0f%% %8.1f %8.0f %6.1f %8d" % (s, a, k, len(rs), 100 * lo, 100 * hi, 100 * mean([r["score"] for r in rs]),
                  mean([(r.get("wall_s") or 0) / 60 for r in rs]), mean([r.get("tokens_out") or 0 for r in rs]), mean([r.get("turns") or 0 for r in rs]), sum(1 for r in rs if r.get("tripped"))))
        print()
    print("Task by task (passes out of repeats):")
    tasks = sorted({(r["suite"], r["task"], r["split"]) for r in rows})
    print("%-10s %-14s %-5s " % ("suite", "task", "split") + " ".join("%-8s" % a for a in arms))
    for s, t, sp in tasks:
        cells = []
        for a in arms:
            rs = [r for r in rows if (r["suite"], r["task"], r["arm"]) == (s, t, a)]
            cells.append("%d/%d" % (sum(r["pass"] for r in rs), len(rs)) if rs else "-")
        print("%-10s %-14s %-5s " % (s, t, sp) + " ".join("%-8s" % c for c in cells))
    print()
    key = {(r["suite"], r["task"], r["run"], r["arm"]): r["pass"] for r in rows}
    for other in arms[1:]:
        pairs = [(key[(s, t, n, arms[0])], key[(s, t, n, other)]) for (s, t, n, a) in key if a == other and (s, t, n, arms[0]) in key]
        up = sum(1 for b, o in pairs if o and not b); down = sum(1 for b, o in pairs if b and not o)
        print("%s against %s over %d pairs: better on %d, worse on %d, same on %d; sign test p = %.3f" % (other, arms[0], len(pairs), up, down, len(pairs) - up - down, sign_p(up, down)))
    used = [r for r in rows if r["arm"] != "base"]
    if used:
        print("Skills: a skill file was read in %d of %d profile runs; one was put in front of the task in %d." % (
            sum(1 for r in used if r.get("skills_read")), len(used), sum(1 for r in used if r.get("skill_given"))))


if __name__ == "__main__":
    main()
