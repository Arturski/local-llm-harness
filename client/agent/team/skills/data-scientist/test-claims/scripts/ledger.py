#!/usr/bin/env python3
"""ledger - record every hypothesis test and correct for how many were run. Standard library only.

  ledger.py ztest X1 N1 X2 N2            two-sided two-proportion z-test (X successes out of N); prints p
  ledger.py perm FILE_A FILE_B [N]       two-sided permutation test on the difference of means; one number per line
  ledger.py add "WHAT WAS TESTED" P      record a test (kept in hypotheses.jsonl in the current folder)
  ledger.py report [ALPHA]               Benjamini-Hochberg across everything recorded: which results survive
"""
import json, math, random, sys

FILE = "hypotheses.jsonl"


def ztest(x1, n1, x2, n2):
    p = (x1 + x2) / (n1 + n2); se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0: return 1.0
    return math.erfc(abs(x1 / n1 - x2 / n2) / se / math.sqrt(2))


def perm(a, b, n=5000, seed=1):
    rng = random.Random(seed); obs = abs(sum(a) / len(a) - sum(b) / len(b)); pool = a + b; hits = 0
    for _ in range(n):
        rng.shuffle(pool); x, y = pool[:len(a)], pool[len(a):]
        hits += abs(sum(x) / len(x) - sum(y) / len(y)) >= obs - 1e-12
    return (hits + 1) / (n + 1)


def rows():
    try: return [json.loads(l) for l in open(FILE) if l.strip()]
    except OSError: return []


def main(a):
    if len(a) == 5 and a[0] == "ztest":
        x1, n1, x2, n2 = map(float, a[1:]); print("rates %.4f vs %.4f, difference %+.4f, p = %.4g" % (x1 / n1, x2 / n2, x2 / n2 - x1 / n1, ztest(x1, n1, x2, n2)))
    elif len(a) >= 3 and a[0] == "perm":
        A, B = ([float(l) for l in open(f) if l.strip()] for f in a[1:3])
        print("means %.4g vs %.4g, p = %.4g" % (sum(A) / len(A), sum(B) / len(B), perm(A, B, int(a[3]) if len(a) > 3 else 5000)))
    elif len(a) == 3 and a[0] == "add":
        with open(FILE, "a") as f: f.write(json.dumps({"what": a[1], "p": float(a[2])}) + "\n")
        print("recorded test %d" % len(rows()))
    elif a and a[0] == "report":
        alpha = float(a[1]) if len(a) > 1 else 0.05; r = sorted(rows(), key=lambda x: x["p"]); m = len(r)
        if not m: print("no tests recorded"); return 0
        k = max([i for i, x in enumerate(r, 1) if x["p"] <= alpha * i / m] or [0])
        print("%d tests recorded; with that many, about %.1f would fall below %.2f by chance alone." % (m, m * alpha, alpha))
        for i, x in enumerate(r, 1):
            print("  %-9s p=%.4g (needs <= %.4g)  %s" % ("SURVIVES" if i <= k else "no", x["p"], alpha * i / m, x["what"]))
        print("Real after correction: %d of %d." % (k, m) + ("" if k else " Report that no effect was shown."))
    else: print(__doc__); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
