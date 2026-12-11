---
name: exact-tools
description: Exact rational and integer calculations from the command line (linear systems, determinants, polynomials and rational roots, gcd, modular inverse, Chinese remainders, factorisation, binomial and other counting numbers, continued fractions). Use whenever a step needs one of these, instead of writing it again or using floats.
---

# Exact calculations with mtools

1. Run `python3 scripts/mtools.py` with no arguments to list every command. Numbers are written 7, -3/4 or 0.125 (taken exactly). Results are integers or fractions.
2. Pick the command:

   | Need | Command |
   |---|---|
   | Arithmetic with fractions | `mtools.py exact "3/7 + 2/5*(1 - 1/3)"` |
   | Solve A x = b | `mtools.py solve "2,1,-1; -3,-1,2; -2,1,2" "8,-11,-3"` (rows separated by `;`) |
   | Determinant | `mtools.py det "1/2,1/3; 1/3,1/4"` |
   | Polynomial product, division, value | `mtools.py poly mul "1,2" "1,-3"`, `poly divmod P Q`, `poly eval P 3/2` (coefficients, highest power first) |
   | Rational roots | `mtools.py poly roots "2,-3,-2,3"` |
   | gcd, lcm, inverse modulo m | `mtools.py gcd 84 126`, `lcm 12 18 30`, `inv 17 3120` |
   | Several congruences at once | `mtools.py crt 2 3 3 5 2 7` (x = 2 mod 3, 3 mod 5, 2 mod 7) |
   | Prime factors, number and sum of divisors, phi | `mtools.py factor 360`, `divisors 360` |
   | Counting numbers | `mtools.py binom 52 5`, `stirling2 10 3`, `stirling1 7 3`, `catalan 10`, `derange 7`, `bell 8`, `partitions 100` |
   | Continued fraction | `mtools.py cf 415/93`, `cf sqrt 23`, `cf from 4,2,6,7` |

3. For a matrix too large to type or given by a formula, use the file as a library (SCRIPTS is the `scripts` folder next to this SKILL.md):

   ```
   import sys; sys.path.insert(0, "SCRIPTS")
   from fractions import Fraction as F
   from mtools import solve, det
   A = [[F(1, i + j) for j in range(1, 6)] for i in range(1, 6)]
   x = solve(A, [F(1)] * 5)
   ```

   `solve` raises an error that says "no solution" or "infinitely many solutions". `factor`, `divisors`, `phi`, `crt`, `binom` and `proots` import the same way.
4. Rules that keep results exact:
   - never put a float into `F(...)`: `F(0.1)` is not 1/10; write `F(1, 10)` or `F("0.1")`;
   - a large power modulo m is `pow(a, e, m)`; reduce an exponent modulo phi(m) only when gcd(a, m) = 1;
   - combine divisibility conditions with the lcm, not the product (`lcm 12 18` is 36, not 216);
   - check that a counting number means what the problem means on a small case: `stirling2 4 2` is 7 (4 labelled things in 2 non-empty unlabelled groups), `derange 3` is 2.
5. Check each result once in a different way: `solve` prints "A x - b = 0 in every row"; multiply the roots back with `poly mul`; multiply the factors from `factor`; confirm `inv` with `exact`.
6. Report the exact value. A decimal goes beside it, never in its place.
