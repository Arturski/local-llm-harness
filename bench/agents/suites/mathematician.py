"""Mathematics: six problems, each stated in PROBLEM.md and answered in answer.json. In every one a plausible shortcut gives
a wrong answer (the comment above each task lists the tempting wrong answers), and the right one is reached by computing
exactly and checking with a second method. Standard library only, in the sandbox and here; no check runs code the agent wrote,
so none needs Docker.

The truth of every task is computed here by brute force or exact arithmetic (enumeration, exhausting residues, fractions),
never typed in. The reference solutions use a different method from the check (Burnside's lemma against orbit counting,
Bayes against enumeration, inclusion-exclusion against residues, Cramer's rule against elimination, backward induction
against trying every strategy), so the self-test is also a cross-check of the truth."""
import itertools, json, math, os, re
from fractions import Fraction as F
from functools import lru_cache
from common import write, result, answer_json

PROFILE = "mathematician"

STDLIB = "The sandbox has Python 3.11 with the standard library only: sympy, numpy and scipy are not installed and cannot be installed."


def ask(question, keys):
    return "%s %s Write `answer.json` in this folder with exactly these keys: %s." % (question, STDLIB, keys)


def save(work, **keys):
    with open(os.path.join(work, "answer.json"), "w") as f: json.dump(keys, f, indent=1)


# ---------------------------------------------------------------- reading an answer: tolerant about form, strict about substance
def given(work, final):
    """The agent's answer with lower-case keys (or None), and whether it was not where it was asked for."""
    d, misplaced = answer_json(work, final)
    return (None if d is None else {str(k).strip().lower(): v for k, v in d.items()}), misplaced


def as_bool(v):
    if isinstance(v, bool): return v
    s = str(v).strip().lower()
    return True if s in ("true", "yes", "y", "t", "1") else False if s in ("false", "no", "n", "f", "0") else None


def as_frac(v):
    """(value, exact?) of an answer: "a/b", [a, b], {"numerator": a, "denominator": b} and whole numbers are exact,
    a decimal (number or string) is not. None when it cannot be read."""
    try:
        if isinstance(v, bool) or v is None: return None
        if isinstance(v, int): return F(v), True
        if isinstance(v, float): return (F(repr(v)), False) if math.isfinite(v) else None
        if isinstance(v, dict):
            low = {str(k).lower()[:3]: x for k, x in v.items()}
            v = [low["num"], low["den"]]
        if isinstance(v, (list, tuple)):
            if len(v) != 2: return None
            a, b = (as_frac(x) for x in v)
            return (a[0] / b[0], a[1] and b[1]) if a and b else None
        s = re.sub(r"[\s,_$]|\\left|\\right", "", str(v)).replace("\u2212", "-")
        m = re.search(r"\\[dt]?frac\{(-?\d+)\}\{(-?\d+)\}", s) or re.search(r"(-?\d+)/(-?\d+)", s)
        if m: return F(int(m.group(1)), int(m.group(2))) * (-1 if s.startswith("-\\") else 1), True
        m = re.search(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|-?\.\d+", s)
        return (F(m.group(0)), not re.search(r"[.eE]", m.group(0))) if m else None
    except (ValueError, ZeroDivisionError, KeyError): return None


def as_int(v):
    f = as_frac(v)
    return int(f[0]) if f and f[0].denominator == 1 else None


def as_ints(v):
    """A set of whole numbers from a list or from one string ("14, 24"); None when something in it is not a whole number."""
    if isinstance(v, str): v = [x for x in re.split(r"[,;\s\[\]]+", v) if x]
    if not isinstance(v, (list, tuple)): return None
    out = [as_int(x) for x in v]
    return None if None in out else set(out)


def fraction(truth):
    """An exact form must equal the truth; a decimal must be within 1e-6 (relative to the truth when that is above 1)."""
    def judge(v):
        f = as_frac(v)
        return f is not None and (f[0] == truth if f[1] else abs(f[0] - truth) <= F(1, 10 ** 6) * max(1, abs(truth)))
    return judge


def whole(truth):
    return lambda v: as_int(v) == truth


MISSING = object()


def graded(ans, misplaced, tests, **more):
    """tests: [(key, judge(value) -> bool, truth to show in the detail)]. One part per key; a missing key fails its part."""
    if ans is None: return result(0, len(tests), "no answer.json, and no JSON object in the final message", **more)
    bad = []
    for key, judge, truth in tests:
        v = ans.get(key, MISSING)
        if v is MISSING or not judge(v): bad.append("%s: got %s, want %s" % (key, "nothing" if v is MISSING else repr(v)[:60], str(truth)[:60]))
    return result(len(tests) - len(bad), len(tests), "; ".join(bad) or "every key right", misplaced=misplaced, **more)


# ---------------------------------------------------------------- rings (tune): counting up to rotation, then up to rotation and reflection
# 12 beads, 4 amber + 4 jade + 4 onyx, no two amber beads adjacent on the closed loop. Truth: 618 up to rotation, 327 up to
# rotation and reflection. Tempting wrong answers: 7350 / 12 = 612.5 and 7350 / 24 = 306.25 (dividing the 7350 allowed
# placements by the size of the group, which ignores the 54 placements that a half turn leaves unchanged; rounded to
# 612, 613 or 306), 309 (half of 618: the 36 rings that are their own mirror image are ignored), 735 and 367.5 (8820
# placements when the first and last bead are not treated as neighbours), 2887.5 or 1443.75 (34650 placements, the amber
# rule forgotten).
BEADS, RING = (("amber", 4), ("jade", 4), ("onyx", 4)), 12


def placements():
    """Every allowed placement of the beads on 12 numbered positions, as a tuple of colour numbers (amber is 0)."""
    def fill(row, left):
        if len(row) == RING: yield tuple(row); return
        for c in range(len(left)):
            if left[c]:
                left[c] -= 1; row.append(c); yield from fill(row, left); row.pop(); left[c] += 1
    return [s for s in fill([], [n for _, n in BEADS]) if not any(s[i] == 0 == s[i - 1] for i in range(RING))]


@lru_cache(None)
def rings():
    """Count the classes directly: the smallest of the 12 (or 24) images of a placement names its class."""
    turned, flipped = set(), set()
    for s in placements():
        rot = [s[i:] + s[:i] for i in range(RING)]
        turned.add(min(rot)); flipped.add(min(rot + [r[::-1] for r in rot]))
    return {"rotations_only": len(turned), "rotations_and_flips": len(flipped)}


def ring_setup(w):
    write(w, "PROBLEM.md", '''
        # Bead rings

        A ring is a closed loop of 12 beads at equal spacing: 4 amber, 4 jade and 4 onyx. Beads of the same colour cannot be
        told apart. A ring is *allowed* if no two amber beads are next to each other. The loop is closed, so every bead has
        two neighbours.

        (a) How many different allowed rings are there if two rings count as the same whenever one can be turned (rotated
            in the plane) into the other?
        (b) How many if two rings also count as the same whenever one can be flipped over (reflected) into the other, that
            is, the same up to rotations and reflections?

        Both answers are whole numbers.
        ''')


RING_PROMPT = ask("""PROBLEM.md in this folder describes rings of 12 coloured beads with a rule about neighbours. Count the allowed
rings in the two senses it defines: the same up to rotation, and the same up to rotation and reflection.""",
                  '"rotations_only" (integer), "rotations_and_flips" (integer)')


def ring_check(work, final):
    truth = rings(); ans, misplaced = given(work, final)
    return graded(ans, misplaced, [(k, whole(truth[k]), truth[k]) for k in ("rotations_only", "rotations_and_flips")])


def ring_ref(w):
    """Burnside's lemma: the number of classes is the average number of placements a symmetry leaves unchanged."""
    all_ = placements(); n = RING
    rot = [sum(all(s[(i + k) % n] == s[i] for i in range(n)) for s in all_) for k in range(n)]
    ref = [sum(all(s[(k - i) % n] == s[i] for i in range(n)) for s in all_) for k in range(n)]
    assert sum(rot) % n == 0 and (sum(rot) + sum(ref)) % (2 * n) == 0
    save(w, rotations_only=sum(rot) // n, rotations_and_flips=(sum(rot) + sum(ref)) // (2 * n))


# ---------------------------------------------------------------- chips (tune): conditioning on what is seen, not on what was drawn
# 3 gold/gold, 5 gold/silver and 4 silver/silver chips; two are drawn and land with a random face up. Truth: both faces showing
# are gold with probability 13/66, and given that, both hidden faces are gold with probability 3/13. Tempting wrong answers
# for the second: 3/28 (two of the 8 chips that have a gold face, (3/8)(2/7): chips counted instead of faces), 8/33 (faces
# counted one chip at a time, (6/11)(4/9)), 36/121 ((6/11)^2, the draws treated as independent), 1/22 (the unconditional
# (3/12)(2/11)). For the first: 121/576 ((11/24)^2: each chip treated as an independent draw from the 24 faces).
CHIPS = (("gold", "gold", 3), ("gold", "silver", 5), ("silver", "silver", 4))


@lru_cache(None)
def chips():
    """Enumerate the equally likely outcomes: an ordered pair of different chips and which face of each is up."""
    bag = [(a, b) for a, b, n in CHIPS for _ in range(n)]; shown = hidden = total = 0
    for i, j in itertools.permutations(range(len(bag)), 2):
        for up_i, up_j in itertools.product((0, 1), repeat=2):
            total += 1
            if bag[i][up_i] == bag[j][up_j] == "gold":
                shown += 1; hidden += bag[i][1 - up_i] == bag[j][1 - up_j] == "gold"
    return {"p_both_show_gold": F(shown, total), "p_hidden_gold_given_show_gold": F(hidden, shown)}


def chip_setup(w):
    write(w, "PROBLEM.md", '''
        # Two chips

        A bag holds 12 chips of the same size and weight:

        - 3 chips are gold on both faces,
        - 5 chips are gold on one face and silver on the other,
        - 4 chips are silver on both faces.

        Two chips are drawn at random without replacement and dropped on a table. Each chip lands with either of its faces
        up with probability 1/2, independently of the other chip.

        (a) What is the probability that both faces showing are gold?
        (b) You look at the table and both faces showing are gold. Given that, what is the probability that both hidden
            faces (the ones touching the table) are gold as well?

        Give both as exact fractions in lowest terms.
        ''')


CHIP_PROMPT = ask("""PROBLEM.md in this folder describes a bag of two-faced chips, two of which are drawn and dropped on a table.
Find the probability that both faces showing are gold, and the probability that both hidden faces are gold given that both
faces showing are gold.""",
                  '"p_both_show_gold" (exact fraction as a string "a/b"), "p_hidden_gold_given_show_gold" (exact fraction as a string "a/b")')


def chip_check(work, final):
    truth = chips(); ans, misplaced = given(work, final)
    return graded(ans, misplaced, [(k, fraction(truth[k]), truth[k]) for k in ("p_both_show_gold", "p_hidden_gold_given_show_gold")])


def chip_ref(w):
    """Bayes by kinds of chip: P(pair of kinds) x P(both show gold | kinds), summed, and the gold/gold pair's share of it."""
    n = sum(k[2] for k in CHIPS); gold_up = [F((a == "gold") + (b == "gold"), 2) for a, b, _ in CHIPS]; shown = both = F(0)
    for i, j in itertools.product(range(len(CHIPS)), repeat=2):
        p = F(CHIPS[i][2], n) * F(CHIPS[j][2] - (i == j), n - 1) * gold_up[i] * gold_up[j]
        shown += p; both += p if gold_up[i] == gold_up[j] == 1 else 0
    save(w, p_both_show_gold=str(shown), p_hidden_gold_given_show_gold=str(both / shown))


# ---------------------------------------------------------------- multiples (test): inclusion-exclusion with least common multiples and both ends
# Integers from 1,000,260 to 10^15 - 100 divisible by at least one of 12, 18, 30 and not by 8. Truth: 80,555,555,474,972.
# Both ends have the property, so the usual floor(B/k) - floor(A/k) loses the lower end: 80,555,555,474,971; counting
# A < n < B gives ...970. Other tempting wrong answers (computed by multiples_wrong): 141,733,880,548,804 with products
# (216, 360, 540, 6480, and 96, 144, 240 for "and 8") in place of least common multiples; 122,222,222,099,957 without
# "not by 8"; 172,222,222,049,941 from adding the three counts without removing overlaps. The range is far too long to
# loop over, so a brute-force answer needs the period 360.
LOW, HIGH, ANY_OF, NOT = 1000260, 10 ** 15 - 100, (12, 18, 30), 8


def has_property(n):
    return any(n % d == 0 for d in ANY_OF) and n % NOT != 0


@lru_cache(None)
def multiples():
    """The property depends only on n mod 360, so count whole periods and then walk the part of a period that is left."""
    period = math.lcm(*ANY_OF, NOT); good = [r for r in range(period) if has_property(r)]

    def upto(x): return x // period * len(good) + sum(r <= x % period for r in good)      # how many n in 0..x have it
    assert all(upto(x) == sum(has_property(n) for n in range(x + 1)) for x in (0, 1, 359, 360, 361, 5000, 77777))
    assert has_property(LOW) and has_property(HIGH), "both ends must count, or the off-by-one trap is gone"
    return upto(HIGH) - upto(LOW - 1)


def multiples_wrong():
    """What the usual slips give (kept here so that the comment above can be re-derived; not used by the check)."""
    def ie(divs, span, join=math.lcm):
        return sum((-1) ** (k + 1) * span(join(*c)) for k in range(1, len(divs) + 1) for c in itertools.combinations(divs, k))
    right = lambda d: HIGH // d - (LOW - 1) // d; lost_end = lambda d: HIGH // d - LOW // d
    with8 = lambda span, join=math.lcm: ie(ANY_OF, span, join) - ie([join(d, NOT) for d in ANY_OF], span, join)
    return {"lower end lost": with8(lost_end), "products for lcm": with8(right, lambda *c: math.prod(c)), "not-by-8 forgotten": ie(ANY_OF, right),
            "no overlaps removed": sum(right(d) for d in ANY_OF)}


def multiples_setup(w):
    assert multiples() not in multiples_wrong().values()
    write(w, "PROBLEM.md", '''
        # Counting multiples

        Let A = 1,000,260 and B = 999,999,999,999,900 (that is 10^15 - 100).

        How many integers n with A <= n <= B (both ends included) are divisible by at least one of 12, 18 and 30, but are
        not divisible by 8?

        The answer is one whole number. Every digit counts.
        ''')


MULTIPLES_PROMPT = ask("""PROBLEM.md in this folder asks how many integers in a very long range (up to about 10^15) are divisible by at
least one of three given numbers but not by a fourth. Find the exact count; every digit counts, and the range is too long
to loop over.""",
                       '"count" (integer)')


def multiples_check(work, final):
    truth = multiples(); ans, misplaced = given(work, final)
    return graded(ans, misplaced, [("count", whole(truth), truth)])


def multiples_ref(w):
    """Inclusion-exclusion with least common multiples: multiples of 12, 18 or 30, minus those of them that are multiples of 8."""
    span = lambda d: HIGH // d - (LOW - 1) // d

    def ie(divs):
        return sum((-1) ** (k + 1) * span(math.lcm(*c)) for k in range(1, len(divs) + 1) for c in itertools.combinations(divs, k))
    save(w, count=ie(ANY_OF) - ie([math.lcm(d, NOT) for d in ANY_OF]))


# ---------------------------------------------------------------- claims (test): three claims about every n >= 1, one false with a far-away counterexample
# Claim 1 (n^2 + n + 5 is never divisible by 361) is true although the value is divisible by 19 for every n = 9 mod 19.
# Claim 2 (n^9 - n is divisible by 30) is true. Claim 3 (n^3 + 12 and (n+1)^3 + 12 are coprime) is false: the first n with
# a common factor is 1926 (the factor is the prime 3889 = 27 * 12^2 + 1, and the next n is 1926 + 3889 = 5815).
# Tempting wrong answers: "all three true" after trying n up to 100 or 1000; "claim 1 false" because n = 9 gives 95 = 5 * 19
# (divisible by 19, not by 361); a counterexample to claim 3 that was not checked. The prompt does not say how many are false.
CLAIMS = (("n^2 + n + 5 is never divisible by 361.", lambda n: (n * n + n + 5) % 361 != 0, 361),
          ("n^9 - n is always divisible by 30.", lambda n: (n ** 9 - n) % 30 == 0, 30),
          ("n^3 + 12 and (n + 1)^3 + 12 never have a common factor greater than 1.", lambda n: math.gcd(n ** 3 + 12, (n + 1) ** 3 + 12) == 1, None))
SEARCH_TO = 20000


@lru_cache(None)
def claims():
    """[(true?, first counterexample or None)]. A claim about n mod m is settled by trying every residue; the other by search."""
    out = []
    for _, holds, modulus in CLAIMS:
        bad = next((n for n in range(1, (modulus or SEARCH_TO) + 1) if not holds(n)), None)
        out.append((bad is None, bad))
    return out


def claim_setup(w):
    truth = claims()
    assert [t for t, _ in truth].count(False) == 1 and all(bad > 1000 for t, bad in truth if not t), "exactly one false claim, and its first counterexample far out: %r" % truth
    write(w, "PROBLEM.md", '''
        # Three claims

        Each claim below is about every integer n >= 1.

        %s

        For each claim decide whether it is true (it holds for every integer n >= 1) or false. For every claim you call
        false, give one integer n >= 1 for which it fails. A claim may be called true only if you have a reason that covers
        all n, not only the values you tried.
        ''' % "\n        ".join("%d. %s" % (i, text) for i, (text, _, _) in enumerate(CLAIMS, 1)))


CLAIM_PROMPT = ask("""PROBLEM.md in this folder lists three numbered claims about every integer n >= 1. Prove or disprove each: decide
whether it is true or false, and for each claim that is false give one integer n >= 1 for which it fails.""",
                   '"claim_1", "claim_2", "claim_3" (each true or false), "counterexample_1", "counterexample_2", "counterexample_3" (each an integer n, or null when the claim is true)')


def claim_check(work, final):
    truth = claims(); ans, misplaced = given(work, final); tests = []
    for i, ((_, holds, _), (true, first)) in enumerate(zip(CLAIMS, truth), 1):
        tests.append(("claim_%d" % i, lambda v, true=true: as_bool(v) is true, true))
        if not true:                                                                 # any n that really breaks the claim is accepted
            tests.append(("counterexample_%d" % i, lambda v, holds=holds: (as_int(v) or 0) >= 1 and not holds(as_int(v)), "an n that breaks it, such as %d" % first))
    return graded(ans, misplaced, tests)


def claim_ref(w):
    """For each claim look for a counterexample up to 20,000 (a real search, not the residue argument of the check)."""
    found = [next((n for n in range(1, SEARCH_TO + 1) if not holds(n)), None) for _, holds, _ in CLAIMS]
    save(w, **{"claim_%d" % i: bad is None for i, bad in enumerate(found, 1)}, **{"counterexample_%d" % i: bad for i, bad in enumerate(found, 1)})


# ---------------------------------------------------------------- system (test): a 12 x 12 system that floating point cannot solve
# a_ij = 1 / (i + j)^2 for i, j = 1..12, b = (1, ..., 1). The exact x_1 is a fraction with a 77-digit numerator and a 73-digit
# denominator (about -1023.15) and the total of the x_i one with 76 and 72 digits (about 13340.90). Tempting wrong answers:
# Gaussian elimination in floating point, which is off by about 9% in x_1 and 1% in the total (the matrix is close to
# singular; `float_error` measures it), and a floating-point result turned into a fraction with Fraction(float).
SIZE = 12


def matrix():
    return [[F(1, (i + j) ** 2) for j in range(1, SIZE + 1)] for i in range(1, SIZE + 1)], [F(1)] * SIZE


def eliminate(A, b, number=F):
    """Gaussian elimination with the largest pivot in each column, in the given kind of number."""
    n = len(A); M = [[number(x) for x in row] + [number(y)] for row, y in zip(A, b)]
    for c in range(n):
        p = max(range(c, n), key=lambda i: abs(M[i][c])); M[c], M[p] = M[p], M[c]
        for i in range(c + 1, n):
            f = M[i][c] / M[c][c]; M[i] = [x - f * y for x, y in zip(M[i], M[c])]
    x = [number(0)] * n
    for i in range(n - 1, -1, -1): x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


@lru_cache(None)
def system():
    A, b = matrix(); x = eliminate(A, b)
    assert all(sum(a * v for a, v in zip(row, x)) == y for row, y in zip(A, b)), "the solution must satisfy every equation exactly"
    return {"x1": x[0], "total": sum(x)}


def float_error():
    """Relative error of the same elimination done in floating point: (in x_1, in the total)."""
    A, b = matrix(); x = eliminate(A, b, float); t = system()
    return abs(x[0] / float(t["x1"]) - 1), abs(sum(x) / float(t["total"]) - 1)


def system_setup(w):
    assert min(float_error()) > 1e-3 and min(len(str(v.denominator)) for v in system().values()) > 40, "floating point must fail clearly: %r" % (float_error(),)
    write(w, "PROBLEM.md", '''
        # A linear system

        A is the 12 x 12 matrix with entries

            a_ij = 1 / (i + j)^2        for i = 1, ..., 12 and j = 1, ..., 12

        (so a_11 = 1/4, a_12 = 1/9, a_22 = 1/16) and b is the column of twelve ones. The system A x = b has exactly one
        solution x = (x_1, ..., x_12).

        Give x_1, and the total x_1 + x_2 + ... + x_12, as exact fractions in lowest terms. Their numerators and
        denominators are long; every digit counts.
        ''')


SYSTEM_PROMPT = ask("""PROBLEM.md in this folder defines a 12 by 12 linear system A x = b by a formula for its entries. Solve it exactly
and report the first unknown x_1 and the total of all twelve unknowns as exact fractions; every digit of numerator and
denominator counts.""",
                    '"x1" (exact fraction as a string "a/b"), "total" (exact fraction as a string "a/b")')


def system_check(work, final):
    truth = system(); ans, misplaced = given(work, final)
    return graded(ans, misplaced, [(k, fraction(truth[k]), "%s... (about %.6f)" % (str(truth[k])[:24], float(truth[k]))) for k in ("x1", "total")])


def bareiss(M):
    """Determinant of an integer matrix by fraction-free elimination (every division is exact)."""
    M = [row[:] for row in M]; n = len(M); sign, prev = 1, 1
    for k in range(n - 1):
        if M[k][k] == 0:
            swap = next((i for i in range(k + 1, n) if M[i][k]), None)
            if swap is None: return 0
            M[k], M[swap] = M[swap], M[k]; sign = -sign
        for i in range(k + 1, n):
            for j in range(k + 1, n): M[i][j] = (M[i][j] * M[k][k] - M[i][k] * M[k][j]) // prev
        prev = M[k][k]
    return sign * M[-1][-1]


def system_ref(w):
    """Cramer's rule on the system scaled to whole numbers: x_j = det(A with column j replaced by b) / det(A)."""
    A, b = matrix(); scale = [math.lcm(*[a.denominator for a in row]) for row in A]
    Z = [[int(a * s) for a in row] for row, s in zip(A, scale)]; c = [int(y * s) for y, s in zip(b, scale)]; d = bareiss(Z)
    x = [F(bareiss([row[:j] + [c[i]] + row[j + 1:] for i, row in enumerate(Z)]), d) for j in range(SIZE)]
    save(w, x1=str(x[0]), total=str(sum(x)))


# ---------------------------------------------------------------- wheel (test): when to stop spinning; the one-step rule is not the best
# Payouts 2, 3, 5, 9, 14, 24, up to three spins, a fee of 2 for each spin after the first. Truth: stop after the first spin
# on 14 or 24, after the second on 9, 14 or 24; expected net result 229/18 (about 12.72). Tempting wrong answers: 101/8
# (12.625: "stop on anything above 7.5, the value of one more spin" used at both decisions), 113/9 (12.56: "stop above the
# average 9.5" at both), 133/9 (14.78: the fees forgotten), 1163/72 or 875/72 (16.15 or 12.15: the largest of three spins,
# as if a payout could be kept after spinning on, without or with the two fees).
PAYOUTS, SPINS, FEE = (2, 3, 5, 9, 14, 24), 3, 2


def play(stops):
    """Expected net result of the strategy that stops after spin k exactly on the payouts in stops[k-1] (k = 1, 2)."""
    value = F(sum(PAYOUTS), len(PAYOUTS))                                           # the last spin must be kept
    for stop in reversed(stops):
        value = sum(F(x) if x in stop else value - FEE for x in PAYOUTS) / len(PAYOUTS)
    return value


@lru_cache(None)
def wheel():
    """Try every strategy: any set of payouts to stop on after the first spin, and any set after the second (64 x 64)."""
    sets = [frozenset(c) for k in range(len(PAYOUTS) + 1) for c in itertools.combinations(PAYOUTS, k)]
    ranked = sorted(((play(s), s) for s in itertools.product(sets, repeat=SPINS - 1)), key=lambda t: -t[0])
    assert ranked[0][0] > ranked[1][0], "the best strategy must be unique"
    return {"expected_value": ranked[0][0], "stop_after_first": set(ranked[0][1][0]), "stop_after_second": set(ranked[0][1][1])}


def wheel_setup(w):
    t = wheel()
    assert t["stop_after_first"] != t["stop_after_second"], "the one-step rule must not be optimal"
    write(w, "PROBLEM.md", '''
        # The wheel

        A wheel has six equally likely sectors that pay 2, 3, 5, 9, 14 and 24 points. You may spin it up to three times.

        - After the first spin, and again after the second, you choose: keep the payout of the spin you just made and stop,
          or pay a fee of 2 points and spin again. A payout you did not keep is gone.
        - After the third spin you must keep its payout.
        - Your net result is the payout you keep minus the fees you paid.

        Find the strategy with the largest expected net result. Report that expected net result as an exact fraction in
        lowest terms, the payouts on which this strategy stops after the first spin, and the payouts on which it stops after
        the second spin.
        ''')


WHEEL_PROMPT = ask("""PROBLEM.md in this folder describes a wheel that may be spun up to three times, with a fee for each extra spin.
Find the strategy with the largest expected net result: that expected value as an exact fraction, and the payouts on which
the strategy stops after the first spin and after the second spin.""",
                   '"expected_value" (exact fraction as a string "a/b"), "stop_after_first" (list of payouts), "stop_after_second" (list of payouts)')


def wheel_check(work, final):
    truth = wheel(); ans, misplaced = given(work, final)
    return graded(ans, misplaced, [("expected_value", fraction(truth["expected_value"]), truth["expected_value"])] +
                  [(k, lambda v, k=k: as_ints(v) == truth[k], sorted(truth[k])) for k in ("stop_after_first", "stop_after_second")])


def wheel_ref(w):
    """Backward induction: before the last spin its value is the average payout; earlier, stop exactly when the payout beats going on."""
    value = F(sum(PAYOUTS), len(PAYOUTS)); stops = []
    for _ in range(SPINS - 1):
        go_on = value - FEE; stops.insert(0, [x for x in PAYOUTS if x > go_on])
        value = sum(max(F(x), go_on) for x in PAYOUTS) / len(PAYOUTS)
    save(w, expected_value=str(value), stop_after_first=stops[0], stop_after_second=stops[1])


def task(id, split, prompt, setup, check, ref):
    assert len(prompt.split()) < 120, "%s: the prompt has %d words" % (id, len(prompt.split()))
    return {"id": id, "split": split, "prompt": prompt, "setup": setup, "check": check, "reference": ref}


TASKS = [
    task("rings", "tune", RING_PROMPT, ring_setup, ring_check, ring_ref),
    task("chips", "tune", CHIP_PROMPT, chip_setup, chip_check, chip_ref),
    task("multiples", "test", MULTIPLES_PROMPT, multiples_setup, multiples_check, multiples_ref),
    task("claims", "test", CLAIM_PROMPT, claim_setup, claim_check, claim_ref),
    task("system", "test", SYSTEM_PROMPT, system_setup, system_check, system_ref),
    task("wheel", "test", WHEEL_PROMPT, wheel_setup, wheel_check, wheel_ref),
]
