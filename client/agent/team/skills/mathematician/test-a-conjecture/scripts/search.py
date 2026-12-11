#!/usr/bin/env python3
"""search - look for a counterexample to a claim about integers. Standard library only.

  search.py "CLAIM" VAR=LO..HI [VAR=LO..HI ...] [--where "CONDITION"] [--all N] [--seconds S]

CLAIM is a Python expression in the named variables that should be true in every case, for example
  search.py "isprime(n*n + n + 41)" n=0..100
  search.py "gcd(a*a + b*b, a*b + 1) == 1" a=1..300 b=a..300 --where "gcd(a, b) == 1"
Cases are tried in order, the first variable slowest; a bound may use an earlier variable (b=a..300). Both ends count.
--where keeps only the cases in which CONDITION holds (the "if" part of the claim).
--all N lists up to N counterexamples instead of stopping at the first. --seconds S stops after S seconds (default 60).

Available in CLAIM and CONDITION: gcd, lcm, isqrt, comb, factorial, Fraction, isprime(n), factor(n) -> {prime: exponent},
divisors(n), sigma(n) (sum of divisors), tau(n) (number of divisors), phi(n), is_square(n), digits(n), digsum(n),
and Python's own pow(a, e, m), sum, all, any, range, abs, min, max.

It prints the first counterexample, or "none up to the bound" with the number of cases checked. Finding none is
evidence, not a proof (unless the ranges cover every case, such as all residues modulo m). Exit status 0 either way;
2 when the claim cannot be evaluated.
"""
import math, re, sys, time
from fractions import Fraction
from math import gcd, lcm, isqrt, comb, factorial


def isprime(n):
    if n < 2: return False
    small = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41)
    for p in small:
        if n % p == 0: return n == p
    d, s = n - 1, 0
    while d % 2 == 0: d //= 2; s += 1
    for a in small:                                                                 # these bases decide every n below 3.3e24
        x = pow(a, d, n)
        if x in (1, n - 1): continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1: break
        else: return False
    return True


def factor(n):
    """{prime: exponent} of n >= 1, by trial division (fine up to about 1e13)."""
    n = abs(int(n)); out = {}; p = 2
    while p * p <= n:
        while n % p == 0: out[p] = out.get(p, 0) + 1; n //= p
        p += 1 if p == 2 else 2
    if n > 1: out[n] = out.get(n, 0) + 1
    return out


def divisors(n):
    out = [1]
    for p, e in factor(n).items(): out = [d * p ** k for d in out for k in range(e + 1)]
    return sorted(out)


def sigma(n): return math.prod((p ** (e + 1) - 1) // (p - 1) for p, e in factor(n).items())
def tau(n): return math.prod(e + 1 for e in factor(n).values())
def is_square(n): return n >= 0 and isqrt(n) ** 2 == n
def digits(n, base=10): return [int(c) for c in str(abs(n))] if base == 10 else (digits(abs(n) // base, base) if abs(n) >= base else []) + [abs(n) % base]
def digsum(n, base=10): return sum(digits(n, base))


def phi(n):
    for p in factor(n): n = n // p * (p - 1)
    return n


NAMES = {f.__name__: f for f in (gcd, lcm, isqrt, comb, factorial, isprime, factor, divisors, sigma, tau, phi, is_square, digits, digsum)}
NAMES["Fraction"] = Fraction


def main(argv):
    opts = {"--where": None, "--all": "1", "--seconds": "60"}; ranges = []; claim = None; i = 0
    while i < len(argv):
        a = argv[i]
        if a in opts and i + 1 < len(argv): opts[a] = argv[i + 1]; i += 1
        elif re.fullmatch(r"[A-Za-z_]\w*=.+\.\..+", a):
            name, span = a.split("=", 1); lo, hi = span.split("..", 1); ranges.append((name, compile(lo, "<lower bound>", "eval"), compile(hi, "<upper bound>", "eval"), span))
        elif claim is None: claim = a
        else: print("search: did not understand %r\n" % a + __doc__); return 2
        i += 1
    if claim is None or not ranges: print(__doc__); return 2
    try:
        test = compile(claim.strip(), "<claim>", "eval"); where = compile(opts["--where"].strip(), "<where>", "eval") if opts["--where"] else None
        want, limit = int(opts["--all"]), float(opts["--seconds"])
    except (SyntaxError, ValueError) as e: print("search: cannot read the claim or an option: %s" % e); return 2
    start = time.time(); found = []; checked = skipped = 0; env = dict(NAMES); stopped = None

    def label(): return " ".join("%s=%s" % (name, env[name]) for name, _, _, _ in ranges)

    def walk(depth):
        nonlocal checked, skipped, stopped
        if depth == len(ranges):
            if (checked + skipped) % 256 == 255 and time.time() - start > limit: stopped = label(); return
            if where is not None and not eval(where, env): skipped += 1; return
            checked += 1
            if not eval(test, env): found.append(label())
            return
        name, lo, hi, _ = ranges[depth]
        for v in range(int(eval(lo, env)), int(eval(hi, env)) + 1):
            env[name] = v; walk(depth + 1)
            if stopped or len(found) >= want: return

    try: walk(0)
    except Exception as e:
        print("search: the claim could not be evaluated at %s: %s: %s" % (label() if all(r[0] in env for r in ranges) else "the bounds", type(e).__name__, e))
        print("Fix the expression, or exclude such cases with --where."); return 2
    span = ", ".join("%s=%s" % (name, text) for name, _, _, text in ranges)
    cases = "%d cases checked (%s%s)" % (checked, span, ", %d skipped by --where" % skipped if where is not None else "")
    for f in found: print("COUNTEREXAMPLE %s" % f)
    if found:
        print("%s: the claim is false. Substitute the values yourself to confirm before you report it." % cases
              + (" The search stopped at the limit of %d counterexamples." % want if want > 1 and len(found) >= want else ""))
    elif stopped: print("none found, but the search ran out of time at %s: %s. Narrow the ranges or raise --seconds." % (stopped, cases))
    else: print("none up to the bound: %s. No counterexample is evidence, not a proof, unless these are all the cases there are." % cases)
    if where is not None and checked == 0: print("warning: --where excluded every case, so nothing was tested.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
