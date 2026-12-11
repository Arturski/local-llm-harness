#!/usr/bin/env python3
"""mtools - exact arithmetic for mathematics problems. Standard library only; every result is an integer or a fraction.

  mtools.py exact "3/7 + 2/5*(1 - 1/3)"             rational arithmetic (+ - * / ** and brackets), no rounding
  mtools.py solve "2,1,-1; -3,-1,2; -2,1,2" "8,-11,-3"   solve A x = b (rows separated by ;) by elimination over fractions
  mtools.py det "1/2,1/3; 1/3,1/4"                  determinant
  mtools.py poly add|sub|mul|divmod P Q             polynomials are coefficient lists, highest power first: "1,0,-2" is x^2 - 2
  mtools.py poly eval P X                           value of P at X
  mtools.py poly roots P                            every rational root with its multiplicity, and the factor that is left
  mtools.py gcd A B ...      mtools.py lcm A B ...
  mtools.py inv A M                                 the inverse of A modulo M
  mtools.py crt R1 M1 R2 M2 ...                     x = R1 mod M1, x = R2 mod M2, ... (moduli need not be coprime)
  mtools.py factor N                                prime factors, number and sum of divisors, Euler phi
  mtools.py divisors N
  mtools.py binom N K | stirling2 N K | stirling1 N K | catalan N | derange N | bell N | partitions N
  mtools.py cf 415/93 | cf sqrt 23 | cf from 4,2,6,7     continued fraction with convergents; back to a fraction

Numbers may be written 7, -3/4 or 0.125 (a decimal is taken exactly). In Python: sys.path.insert(0, ".../scripts"), then
from mtools import solve, det, factor, crt, binom, ...  (solve takes lists of Fraction or int and returns a list of Fraction).
"""
import ast, math, sys
from fractions import Fraction as F


def num(text):
    return F(text.strip())


def show(x):
    x = F(x)
    return str(x) if x.denominator == 1 else "%s  (= %.12g)" % (x, float(x))


# ---------------------------------------------------------------- rational expressions
def exact(text):
    """Evaluate an arithmetic expression with every number taken as an exact fraction."""
    text = text.strip()
    def ev(n):
        if isinstance(n, ast.Expression): return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return F(ast.get_source_segment(text, n))                               # the digits as typed, so 0.1 is 1/10
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)): return -ev(n.operand) if isinstance(n.op, ast.USub) else ev(n.operand)
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add): return a + b
            if isinstance(n.op, ast.Sub): return a - b
            if isinstance(n.op, ast.Mult): return a * b
            if isinstance(n.op, ast.Div): return a / b
            if isinstance(n.op, ast.Pow):
                if b.denominator != 1: raise ValueError("only whole-number powers are exact")
                return a ** int(b)
        raise ValueError("only numbers, + - * / ** and brackets are allowed")
    return ev(ast.parse(text, mode="eval"))


# ---------------------------------------------------------------- linear algebra over the rationals
def matrix(text):
    rows = [[num(x) for x in r.split(",")] for r in text.strip().strip(";").split(";")]
    if len({len(r) for r in rows}) != 1: raise ValueError("rows have different lengths")
    return rows


def reduce_rows(M):
    """Reduced row echelon form of M (a list of rows of Fraction), in place. Returns (pivot columns, sign-adjusted product of pivots)."""
    pivots, r, scale = [], 0, F(1)
    for c in range(len(M[0])):
        p = next((i for i in range(r, len(M)) if M[i][c] != 0), None)
        if p is None: continue
        if p != r: M[r], M[p] = M[p], M[r]; scale = -scale
        scale *= M[r][c]; M[r] = [x / M[r][c] for x in M[r]]
        for i in range(len(M)):
            if i != r and M[i][c] != 0: M[i] = [x - M[i][c] * y for x, y in zip(M[i], M[r])]
        pivots.append(c); r += 1
        if r == len(M): break
    return pivots, scale


def solve(A, b):
    """The unique solution of A x = b as a list of Fraction. Raises ValueError (with the rank) when there is none or more than one."""
    n = len(A[0]); M = [[F(x) for x in row] + [F(y)] for row, y in zip(A, b)]
    if len(A) != len(b): raise ValueError("A has %d rows, b has %d entries" % (len(A), len(b)))
    pivots, _ = reduce_rows(M)
    if n in pivots: raise ValueError("no solution: the equations contradict each other")
    if len(pivots) < n: raise ValueError("infinitely many solutions: rank %d with %d unknowns" % (len(pivots), n))
    return [M[i][n] for i in range(n)]


def det(A):
    if len(A) != len(A[0]): raise ValueError("the matrix is not square")
    M = [[F(x) for x in row] for row in A]; pivots, scale = reduce_rows(M)
    return scale if len(pivots) == len(A) else F(0)


# ---------------------------------------------------------------- polynomials (coefficients, highest power first)
def poly(text):
    return trim([num(x) for x in text.split(",")])


def trim(p):
    i = 0
    while i < len(p) - 1 and p[i] == 0: i += 1
    return list(p[i:]) or [F(0)]


def padd(p, q, sign=1):
    n = max(len(p), len(q)); p = [F(0)] * (n - len(p)) + list(p); q = [F(0)] * (n - len(q)) + list(q)
    return trim([a + sign * b for a, b in zip(p, q)])


def pmul(p, q):
    out = [F(0)] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        for j, b in enumerate(q): out[i + j] += a * b
    return trim(out)


def pdivmod(p, q):
    p, q = trim(p), trim(q)
    if q == [0]: raise ZeroDivisionError("division by the zero polynomial")
    quo, rem = [], list(p)
    for _ in range(len(p) - len(q) + 1):
        c = rem[0] / q[0]; quo.append(c)
        rem = [a - c * b for a, b in zip(rem, q + [F(0)] * (len(rem) - len(q)))][1:]
    return trim(quo or [F(0)]), trim(rem or [F(0)])


def peval(p, x):
    v = F(0)
    for a in p: v = v * x + a
    return v


def proots(p):
    """Rational roots of p by the rational root theorem: ([(root, multiplicity)], the factor left over)."""
    p = trim(p); roots = []
    if p == [0]: raise ValueError("the zero polynomial")
    zero = 0
    while len(p) > 1 and p[-1] == 0: p = p[:-1]; zero += 1
    if zero: roots.append((F(0), zero))
    m = math.lcm(*[a.denominator for a in p]); ints = [int(a * m) for a in p]
    cands = sorted({F(s * a, b) for a in divisors(abs(ints[-1])) for b in divisors(abs(ints[0])) for s in (1, -1)}) if len(p) > 1 else []
    for r in cands:
        k = 0
        while len(p) > 1 and peval(p, r) == 0: p, _ = pdivmod(p, [F(1), -r]); k += 1
        if k: roots.append((r, k))
    return sorted(roots), p


def pshow(p):
    p = trim(p); n = len(p) - 1; text = ""
    for i, a in enumerate(p):
        if a == 0 and n: continue
        k = n - i; c = str(abs(a)) if a.denominator == 1 else "(%s)" % abs(a)
        body = c if k == 0 else ("" if abs(a) == 1 else c + "*") + ("x" if k == 1 else "x^%d" % k)
        text += (" - " if a < 0 else " + ") + body if text else ("-" if a < 0 else "") + body
    return "%s   [%s]" % (text, ", ".join(str(a) for a in p))


# ---------------------------------------------------------------- integers
def inv(a, m):
    if math.gcd(a, m) != 1: raise ValueError("%d has no inverse modulo %d: they share the factor %d" % (a, m, math.gcd(a, m)))
    return pow(a, -1, m)


def crt(pairs):
    """Smallest x >= 0 with x = r (mod m) for every (r, m), and the combined modulus; ValueError if the congruences clash."""
    x, mod = 0, 1
    for r, m in pairs:
        g = math.gcd(mod, m)
        if (r - x) % g: raise ValueError("no solution: x = %d (mod %d) clashes with the earlier congruences" % (r, m))
        x += mod * ((r - x) // g * pow(mod // g, -1, m // g) % (m // g)); mod = mod // g * m; x %= mod
    return x, mod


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


def rho(n):
    """One non-trivial factor of the composite n (Pollard's rho)."""
    if n % 2 == 0: return 2
    for c in range(1, 200):
        x = y = 2; d = 1
        while d == 1:
            x = (x * x + c) % n; y = (y * y + c) % n; y = (y * y + c) % n; d = math.gcd(abs(x - y), n)
        if d != n: return d
    raise ValueError("could not factor %d" % n)


def factor(n):
    """{prime: exponent} of n >= 1."""
    if n < 1: raise ValueError("factor needs a positive integer")
    out = {}; p = 2
    while p * p <= n and p < 100000:
        while n % p == 0: out[p] = out.get(p, 0) + 1; n //= p
        p += 1 if p == 2 else 2
    stack = [n] if n > 1 else []
    while stack:
        m = stack.pop()
        if isprime(m): out[m] = out.get(m, 0) + 1
        else: d = rho(m); stack += [d, m // d]
    return dict(sorted(out.items()))


def divisors(n):
    out = [1]
    for p, e in factor(n).items(): out = [d * p ** k for d in out for k in range(e + 1)]
    return sorted(out)


def phi(n):
    for p in factor(n): n = n // p * (p - 1)
    return n


# ---------------------------------------------------------------- counting numbers
def binom(n, k):
    return math.comb(n, k) if 0 <= k <= n else 0


def stirling2(n, k):
    """Ways to split n labelled things into k non-empty unlabelled groups."""
    return sum((-1) ** j * math.comb(k, j) * (k - j) ** n for j in range(k + 1)) // math.factorial(k) if 0 <= k <= n else 0


def stirling1(n, k):
    """Permutations of n things with exactly k cycles (the unsigned Stirling number of the first kind)."""
    row = [1]
    for m in range(n): row = [(row[j - 1] if j else 0) + m * (row[j] if j < len(row) else 0) for j in range(len(row) + 1)]
    return row[k] if 0 <= k <= n else 0


def catalan(n):
    return math.comb(2 * n, n) // (n + 1)


def derange(n):
    """Permutations of n things that leave nothing in its place."""
    return sum((-1) ** j * math.factorial(n) // math.factorial(j) for j in range(n + 1))


def bell(n):
    return sum(stirling2(n, k) for k in range(n + 1))


def partitions(n):
    """Ways to write n as a sum of positive integers, order ignored."""
    p = [1] + [0] * n
    for part in range(1, n + 1):
        for t in range(part, n + 1): p[t] += p[t - part]
    return p[n]


# ---------------------------------------------------------------- continued fractions
def cf(x):
    x = F(x); out = []
    while True:
        a = x.numerator // x.denominator; out.append(a); x -= a
        if x == 0: return out
        x = 1 / x


def cf_sqrt(n):
    """(a0, period) of the continued fraction of sqrt(n); the period is empty for a perfect square."""
    a0 = math.isqrt(n)
    if a0 * a0 == n: return a0, []
    m, d, a, period = 0, 1, a0, []
    while a != 2 * a0:
        m = d * a - m; d = (n - m * m) // d; a = (a0 + m) // d; period.append(a)
    return a0, period


def convergents(terms):
    h0, h1, k0, k1 = 1, terms[0], 0, 1; out = [F(h1, k1)]
    for a in terms[1:]:
        h0, h1, k0, k1 = h1, a * h1 + h0, k1, a * k1 + k0; out.append(F(h1, k1))
    return out


# ---------------------------------------------------------------- command line
def ints(args):
    return [int(x.replace(",", "").replace("_", "")) for x in args]


def main(a):
    if not a: print(__doc__); return 2
    cmd, r = a[0], a[1:]
    if cmd == "exact" and len(r) == 1: print(show(exact(r[0])))
    elif cmd == "solve" and len(r) == 2:
        A = matrix(r[0]); b = [num(x) for x in r[1].replace(";", ",").split(",")]; x = solve(A, b)
        for i, v in enumerate(x, 1): print("x%d = %s" % (i, show(v)))
        left = [sum(c * v for c, v in zip(row, x)) for row in A]
        print("check: A x - b = %s" % ("0 in every row" if left == b else [str(p - q) for p, q in zip(left, b)]))
    elif cmd == "det" and len(r) == 1: print(show(det(matrix(r[0]))))
    elif cmd == "poly" and len(r) == 3 and r[0] in ("add", "sub", "mul", "divmod", "eval"):
        p = poly(r[1])
        if r[0] == "eval": print(show(peval(p, num(r[2]))))
        elif r[0] == "divmod":
            q, rem = pdivmod(p, poly(r[2])); print("quotient  %s\nremainder %s" % (pshow(q), pshow(rem)))
        else: print(pshow(pmul(p, poly(r[2])) if r[0] == "mul" else padd(p, poly(r[2]), 1 if r[0] == "add" else -1)))
    elif cmd == "poly" and len(r) == 2 and r[0] == "roots":
        roots, left = proots(poly(r[1]))
        for x, k in roots: print("root %s%s" % (show(x), "" if k == 1 else "  (multiplicity %d)" % k))
        if not roots: print("no rational roots")
        if len(left) > 1: print("left over (no rational roots): %s" % pshow(left))
    elif cmd == "gcd" and r: print(math.gcd(*ints(r)))
    elif cmd == "lcm" and r: print(math.lcm(*ints(r)))
    elif cmd == "inv" and len(r) == 2:
        x, m = ints(r); v = inv(x, m); print("%d   (check: %d * %d = %d = 1 mod %d)" % (v, x, v, x * v, m))
    elif cmd == "crt" and len(r) >= 2 and len(r) % 2 == 0:
        v = ints(r); x, m = crt(list(zip(v[::2], v[1::2]))); print("x = %d (mod %d)" % (x, m))
    elif cmd == "factor" and len(r) == 1:
        n = ints(r)[0]; f = factor(n); tau = math.prod(e + 1 for e in f.values()); sigma = math.prod((p ** (e + 1) - 1) // (p - 1) for p, e in f.items())
        print("%d = %s" % (n, " * ".join("%d^%d" % (p, e) if e > 1 else str(p) for p, e in f.items()) or "1"))
        print("divisors: %d   sum of divisors: %d   Euler phi: %d   %s" % (tau, sigma, phi(n), "prime" if list(f.values()) == [1] else "not prime"))
    elif cmd == "divisors" and len(r) == 1: print(" ".join(map(str, divisors(ints(r)[0]))))
    elif cmd in ("binom", "stirling2", "stirling1") and len(r) == 2: print({"binom": binom, "stirling2": stirling2, "stirling1": stirling1}[cmd](*ints(r)))
    elif cmd in ("catalan", "derange", "bell", "partitions") and len(r) == 1: print({"catalan": catalan, "derange": derange, "bell": bell, "partitions": partitions}[cmd](ints(r)[0]))
    elif cmd == "cf" and len(r) == 2 and r[0] == "sqrt":
        n = ints(r[1:])[0]; a0, period = cf_sqrt(n)
        if not period: print("sqrt(%d) = %d exactly" % (n, a0)); return 0
        print("sqrt(%d) = [%d; (%s)]   the bracketed block of %d terms repeats for ever" % (n, a0, ", ".join(map(str, period)), len(period)))
        print("convergents: " + "  ".join(str(c) for c in convergents([a0] + (period * 8)[:7])))
    elif cmd == "cf" and len(r) == 2 and r[0] == "from": print(show(convergents(ints(r[1].split(",")))[-1]))
    elif cmd == "cf" and len(r) == 1:
        t = cf(num(r[0])); print("[%d; %s]" % (t[0], ", ".join(map(str, t[1:]))))
        print("convergents: " + "  ".join(str(c) for c in convergents(t)))
    else: print(__doc__); return 2
    return 0


if __name__ == "__main__":
    try: sys.exit(main(sys.argv[1:]))
    except (ValueError, ZeroDivisionError, SyntaxError) as e: print("mtools: %s" % e); sys.exit(1)
