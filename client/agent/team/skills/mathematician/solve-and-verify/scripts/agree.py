#!/usr/bin/env python3
"""agree - do two results for the same quantity agree? Standard library only.

  agree.py exact A B              two values from two methods; fractions, integers or decimals (3/13, 42, 0.230769)
  agree.py mc EXACT HITS TRIALS   an exact probability against a simulation that gave HITS successes in TRIALS runs
  agree.py mean EXACT MEAN SD N   an exact expected value against a simulated mean, its sample standard deviation and N runs

exact: two fractions or integers must be equal; a decimal must match to 9 significant digits.
mc and mean: the exact value must lie inside the estimate plus or minus 3 standard errors (3 sigma). A correct value
falls outside that band about once in 370 runs, so on DISAGREE rerun once with another seed and four times the runs
before deciding. Prints AGREE or DISAGREE with the numbers. Exit status 0 either way; 2 for bad input.
"""
import math, sys
from fractions import Fraction


def value(text):
    """(Fraction, written as a decimal?)"""
    t = text.strip().replace(",", "").replace(" ", "")
    return Fraction(t), ("." in t or "e" in t.lower())


def band(exact, est, se, what):
    lo, hi = est - 3 * se, est + 3 * se; x = float(exact)
    ok = lo <= x <= hi if se > 0 else x == est
    print("exact %s = %.8g; %s %.8g, standard error %.3g, 3-sigma band %.8g to %.8g" % (exact, x, what, est, se, lo, hi))
    print("%s (the exact value is %s standard errors from the estimate)" % ("AGREE" if ok else "DISAGREE", "%.2f" % (abs(x - est) / se) if se > 0 else "0" if ok else "infinitely many"))
    if ok and se > 0 and 3 * se > 0.02 * max(abs(x), 1e-12): print("note: the band is wider than 2%% of the value; use about %d times the runs for a sharper check." % math.ceil((3 * se / (0.01 * abs(x))) ** 2))
    return 0


def main(a):
    try:
        if len(a) == 3 and a[0] == "exact":
            (x, xd), (y, yd) = value(a[1]), value(a[2])
            ok = x == y or ((xd or yd) and abs(x - y) <= Fraction(1, 10 ** 9) * max(abs(x), abs(y)))
            print("%s = %.12g\n%s = %.12g" % (a[1], float(x), a[2], float(y)))
            print("AGREE" if ok else "DISAGREE (difference %.6g): find which method is wrong before you report anything" % float(abs(x - y)))
            return 0
        if len(a) == 4 and a[0] == "mc":
            p = value(a[1])[0]; hits, n = int(a[2]), int(a[3])
            if not 0 <= p <= 1 or not 0 <= hits <= n or n < 1: print("agree: a probability must be between 0 and 1, and HITS at most TRIALS"); return 2
            return band(p, hits / n, math.sqrt(float(p) * (1 - float(p)) / n), "simulation %d/%d =" % (hits, n))
        if len(a) == 5 and a[0] == "mean":
            x = value(a[1])[0]; mean, sd, n = float(a[2]), float(a[3]), int(a[4])
            if n < 2 or sd < 0: print("agree: needs N of at least 2 and a standard deviation that is not negative"); return 2
            return band(x, mean, sd / math.sqrt(n), "simulated mean")
    except (ValueError, ZeroDivisionError) as e: print("agree: %s" % e); return 2
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
