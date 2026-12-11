---
name: test-a-conjecture
description: Decide whether a general claim holds by searching for a counterexample before attempting any proof. Use for "prove or disprove", "is it always true that", "for every n" and any statement about all integers or all cases.
---

# Look for a counterexample first

1. Write the claim as: for every [variables in a domain], if [condition] then [property]. Fix the domain exactly: n >= 1 or n >= 0, integers or primes, distinct or not. Several numbered claims are several separate jobs.
2. Search before you think about a proof:

   `python3 scripts/search.py "PROPERTY" n=1..100000 --where "CONDITION"`

   PROPERTY and CONDITION are Python expressions in the variables, for example `"gcd(n**3 + 2, (n+1)**3 + 2) == 1"`. Available inside them: `gcd`, `lcm`, `isprime`, `factor`, `divisors`, `sigma`, `tau`, `phi`, `is_square`, `digsum`, `comb`, `pow(a, e, m)`. Two variables: `a=1..300 b=a..300`. Run `search.py` with no arguments for the full list.
3. Search far enough. Minimum bounds: one variable to 100,000 (10,000 when each case is slow), two variables to 300 each, three to 60 each. Small cases prove nothing; first counterexamples in the thousands are common. If the script reports that it ran out of time, raise `--seconds` or narrow the ranges, and report the bound actually reached.
4. If it prints COUNTEREXAMPLE, confirm it separately: compute the quantities for those values in a fresh `python3 -c "..."` line and read the output. Then the claim is false. One confirmed counterexample is a complete disproof; report the values and the numbers that show the failure.
5. If it prints "none up to the bound", the claim is not yet proved. Look for an argument that covers every case:
   - a property that depends only on n modulo m is proved by checking all m residues: `search.py "PROPERTY" n=0..m-1` with the number m written out;
   - a finite domain is proved by checking all of it;
   - otherwise write the proof idea (a factorisation, an induction step, parity, a bound) and test each step numerically with `search.py`.
6. Check the edges on purpose: the smallest allowed values, 0 and 1, the primes 2 and 3, equal variables, perfect squares, powers of 2. Many claims fail only there.
7. Give one verdict per claim:
   - "false": the counterexample and its confirmation;
   - "true": the argument that covers all cases, and the bound searched;
   - "not determined": no counterexample up to the stated bound and no complete argument.

   If the task accepts only true or false, give the better-supported one and say that it rests on the search alone.
