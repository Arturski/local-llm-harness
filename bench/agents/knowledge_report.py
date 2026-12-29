#!/usr/bin/env python3
"""Report for knowledge_test.py: the model alone against the model with the offline library.

    python3 bench/agents/knowledge_report.py DIR      # writes DIR/report.md and prints it
"""
import json, math, os, statistics as S, sys
from collections import defaultdict
from knowledge_test import questions, verdict

ARMS = ("model", "library", "library-bare")
LABEL = {"library": "the full researcher with the library", "library-bare": "the same bare agent with the library"}


def sign_p(better, worse):
    n = better + worse
    if not n: return 1.0
    k = min(better, worse)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def pct(x, n): return "%d%%" % round(100 * x / n) if n else "-"


def med(xs):
    xs = [x for x in xs if x is not None]
    return S.median(xs) if xs else 0


def rescore(rows, patterns):
    for r in rows:
        answer = r.get("final") or r.get("said")
        if r.get("q") in patterns and answer:
            r["verdict"] = verdict(answer, patterns[r["q"]])
    return rows


def main(d):
    rows = [json.loads(l) for l in open(os.path.join(d, "results.jsonl"))]
    patterns = {q["id"]: q["patterns"] for q in questions()}
    rows = rescore(rows, patterns)
    by = {(r["model"], r["q"], r["arm"]): r for r in rows}
    models = list(dict.fromkeys(r["model"] for r in rows))
    L = []; w = L.append
    w("# Library knowledge against model knowledge\n")
    w("%d models; each question answered by the model alone, by the full researcher with the offline library, and by the "
      "same bare agent with the library; sandbox with no internet. Verdicts are recomputed from the runner's final answer "
      "(or the last assistant text when absent), not all intermediate assistant messages. Matching answer-key regexes is "
      "a mechanical score, not semantic adjudication.\n" % len(models))
    for arm in ("library", "library-bare"):
        pairs = [(by[(m, q, "model")], by[(m, q, arm)]) for (m, q, a) in by if a == "model" and (m, q, arm) in by]
        if pairs: compare(w, models, pairs, arm)
    overheads(w, models, rows)
    open(os.path.join(d, "report.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


def compare(w, models, pairs, arm):
    w("# Model alone against %s (%d paired answers)\n" % (LABEL[arm], len(pairs)))
    w("## Right answers per model\n")
    w("| Model | Model alone: right / don't know / wrong | With library: right / don't know / wrong | Library helped | Library hurt | p (sign test) |")
    w("|---|---|---|---|---|---|")
    tot = defaultdict(int)
    for m in models + ["All models"]:
        ps = [p for p in pairs if m == "All models" or p[0]["model"] == m]
        if not ps: continue
        c = {a: defaultdict(int) for a in ARMS}
        for mo, li in ps: c["model"][mo["verdict"]] += 1; c["library"][li["verdict"]] += 1
        helped = sum(1 for mo, li in ps if mo["verdict"] != "right" and li["verdict"] == "right")
        hurt = sum(1 for mo, li in ps if mo["verdict"] == "right" and li["verdict"] != "right")
        n = len(ps)
        f = lambda a: "%s / %s / %s" % (pct(c[a]["right"], n), pct(c[a]["dont_know"], n), pct(c[a]["wrong"], n))
        w("| %s | %s | %s | %d | %d | %.3g |" % (m, f("model"), f("library"), helped, hurt, sign_p(helped, hurt)))
    w("\n## By kind of question (all models)\n")
    w("| Kind | Questions × models | Model alone right | With library right | Model alone wrong | With library wrong |")
    w("|---|---|---|---|---|---|")
    for k in ("common", "specific", "recent"):
        ps = [p for p in pairs if p[0]["kind"] == k]
        n = len(ps)
        if not n: continue
        cnt = lambda i, v: sum(1 for p in ps if p[i]["verdict"] == v)
        w("| %s | %d | %s | %s | %s | %s |" % (k, n, pct(cnt(0, "right"), n), pct(cnt(1, "right"), n), pct(cnt(0, "wrong"), n), pct(cnt(1, "wrong"), n)))
    w("\n## By book (all models)\n")
    w("| Book | Questions × models | Model alone right | With library right | Change |")
    w("|---|---|---|---|---|")
    books = sorted(set(p[0]["book"] for p in pairs))
    for b in sorted(books, key=lambda b: -sum((p[1]["verdict"] == "right") - (p[0]["verdict"] == "right") for p in pairs if p[0]["book"] == b)):
        ps = [p for p in pairs if p[0]["book"] == b]; n = len(ps)
        mr = sum(1 for p in ps if p[0]["verdict"] == "right"); lr = sum(1 for p in ps if p[1]["verdict"] == "right")
        w("| %s | %d | %s | %s | %+d points |" % (b, n, pct(mr, n), pct(lr, n), round(100 * (lr - mr) / n)))
    w("\n## Where the library made an answer worse\n")
    hurt = [(mo, li) for mo, li in pairs if mo["verdict"] == "right" and li["verdict"] != "right"]
    if not hurt: w("None.")
    for mo, li in hurt[:40]:
        w("- **%s / %s** (%s, %s): with the library it answered %s: %s" % (li["model"], li["q"], li["book"], li["kind"], li["verdict"].replace("_", " "),
          " ".join((li.get("said") or li["final"]).split())[:220].replace("|", "/")))
    w("")


def overheads(w, models, rows):
    w("\n# Overheads (medians per question)\n")
    w("| Model | Arm | Time (s) | Steps | Tokens written | Tokens read | Library searches + pages | Stopped early |")
    w("|---|---|---|---|---|---|---|---|")
    for m in models:
        for a in ARMS:
            rs = [r for r in rows if r["model"] == m and r["arm"] == a]
            if not rs: continue
            w("| %s | %s | %.0f | %.0f | %.0f | %.0f | %.0f | %d |" % (m, a, med([r["wall_s"] for r in rs]), med([r["turns"] for r in rs]),
              med([r["tokens_out"] for r in rs]), med([r["tokens_in"] for r in rs]), med([r["library_calls"] for r in rs]),
              sum(1 for r in rs if r.get("tripped") or r.get("error"))))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__))
