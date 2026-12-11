---
name: solve-and-verify
description: Solve a mathematical problem with exact arithmetic and confirm the answer with a second, independent method before reporting it. Use for any problem with a definite answer, such as counting, probability, equations, sums, recurrences, number theory or optimisation.
---

# Solve, then verify another way

1. Restate the problem in three lines: the objects and their domains; the rule (what is counted, what counts as the same, which ends are included); the quantity asked. Take ambiguous words ("between", "at random") literally and write down the reading.
2. Solve it in `solve.py` with integers and `fractions.Fraction` (`Fraction(1, 3)`, never `1/3`). Print the exact answer. The exact-tools skill has linear systems, gcd, binomials and factorisation.
3. Check it in `check.py`, which must not reuse the formula or code of step 2. Choose the check by the kind of problem:

   | Problem | Independent check |
   |---|---|
   | Counting | Enumerate every case with `itertools` and count those that obey the rule. With symmetry (rotations, reflections, order ignored) reduce each case to the smallest of its images and count distinct ones. |
   | Probability, expected value | Enumerate all equally likely outcomes and add up exactly. If too many, simulate 200,000 runs with `random.Random(1)` and use step 5. |
   | Equation, system | Substitute the solution into every original equation with `Fraction`; each difference must be 0. |
   | Optimisation | Evaluate every candidate when there are fewer than 10^7; otherwise a grid around the claimed optimum plus the boundary. Nothing may be better. |
   | Sum, recurrence, closed form | Compute the first 20 terms from the definition and compare each with the formula. |
   | Number theory (count, remainder, last digits) | Brute force up to a bound of at least 10^5, or on a shorter range or smaller exponent whose ends have the property. |
   | Derivative, integral, limit | Central difference with h = 1e-5, midpoint rule with 10^5 steps, or the sequence at n = 10^3, 10^4, 10^5. Agreement to 6 digits. |

4. If the full problem is too large to enumerate, run both scripts on three smaller versions (smaller n, shorter range, fewer objects). The formula must match on all three.
5. Compare the two results: `python3 scripts/agree.py exact A B`; a simulated probability: `agree.py mc EXACT HITS TRIALS`; a simulated mean: `agree.py mean EXACT MEAN SD N`. It prints AGREE or DISAGREE.
6. On DISAGREE do not choose. Run both methods on the smallest case where they differ and find which one breaks the rule of step 1. Usual causes: an end point counted or dropped; symmetric cases counted twice or halved; "given that" computed as "and"; a float in place of a fraction; a product in place of a least common multiple.
7. Report the exact answer, its decimal, both methods and the AGREE line. If they still disagree after three attempts, report "not determined" with both values.
