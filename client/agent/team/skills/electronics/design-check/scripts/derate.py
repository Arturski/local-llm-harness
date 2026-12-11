#!/usr/bin/env python3
"""derate - check part stresses against ratings with derating margins. Standard library only.

  derate.py list                               the kinds of check and their limits
  derate.py check KIND ACTUAL RATED            one check
  derate.py bom FILE                           a file with one check per line: REF KIND ACTUAL RATED   (# starts a comment)

ACTUAL is the computed stress in the worst operating condition, RATED the datasheet value, both in base units with an
optional SI prefix (78m, 125m, 16V, 20mA). Exits 1 if any check fails, 2 on a line it cannot read.
"""
import re, sys

PREFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}

# kind: (rule, number, meaning).  frac: actual <= number * rated.  below: actual <= rated - number.  least: actual >= rated.
RULES = {
    "resistor_power":     ("frac", 0.50, "dissipation at most 50% of rated power"),
    "cap_ceramic_v":      ("frac", 0.50, "X5R, X7R and similar: at most 50% of rated voltage (they also lose capacitance under DC bias)"),
    "cap_tantalum_v":     ("frac", 0.50, "solid tantalum (MnO2): at most 50% of rated voltage"),
    "cap_c0g_v":          ("frac", 0.80, "C0G/NP0 ceramic and film: at most 80% of rated voltage"),
    "cap_electrolytic_v": ("frac", 0.80, "aluminium electrolytic: at most 80% of rated voltage"),
    "cap_polymer_v":      ("frac", 0.80, "polymer tantalum or polymer aluminium: at most 80% of rated voltage"),
    "led_current":        ("frac", 1.00, "at or below the rated continuous forward current"),
    "gpio_current":       ("frac", 1.00, "at or below the per-pin (or the total) source or sink limit"),
    "semi_voltage":       ("frac", 0.80, "diode, transistor, MOSFET, IC supply: at most 80% of the voltage rating"),
    "semi_current":       ("frac", 0.80, "diode, transistor, MOSFET, regulator output: at most 80% of the current rating"),
    "junction_temp":      ("below", 25.0, "junction temperature at least 25 C below the maximum"),
    "dropout":            ("least", 1.0, "lowest input minus output voltage at least the dropout voltage at this load"),
}


def si(text):
    m = re.fullmatch(r"([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?)([pnuµμmkKMG]?)(?:Hz|°C|[VAWFHsC])?", text.strip())
    if not m: raise ValueError(text)
    return float(m.group(1)) * PREFIX.get(m.group(2), 1.0)


def check(kind, actual, rated):
    """(passed, text) for one check."""
    rule, n, _ = RULES[kind]
    if rule == "frac":
        ok = actual <= n * rated * (1 + 1e-9)
        return ok, "%.4g of %.4g rated = %.0f%%, limit %.0f%% (%.4g)" % (actual, rated, 100 * actual / rated, 100 * n, n * rated)
    if rule == "below":
        return actual <= rated - n, "%.4g against a maximum of %.4g: margin %.4g, required %.4g" % (actual, rated, rated - actual, n)
    return actual >= rated, "%.4g available, %.4g required: margin %.4g" % (actual, rated, actual - rated)


def one(ref, kind, actual, rated):
    if kind not in RULES: raise ValueError("unknown kind %r; run: derate.py list" % kind)
    try: a, r = si(actual), si(rated)
    except ValueError as e: raise ValueError("%r is not a value" % e.args[0])
    if RULES[kind][0] == "frac" and r <= 0: raise ValueError("the rating must be positive")
    ok, text = check(kind, a, r)
    print("%-4s %-8s %-18s %s" % ("PASS" if ok else "FAIL", ref, kind, text))
    return ok


def main(a):
    try:
        if a[:1] == ["list"]:
            for k, (_, _, text) in RULES.items(): print("%-18s %s" % (k, text))
            return 0
        if len(a) == 4 and a[0] == "check": return 0 if one("-", *a[1:]) else 1
        if len(a) == 2 and a[0] == "bom":
            results = []
            for n, line in enumerate(open(a[1]).read().splitlines(), 1):
                f = line.split("#")[0].split()
                if not f: continue
                if len(f) != 4: raise ValueError("line %d: expected `REF KIND ACTUAL RATED`, got %r" % (n, line.strip()))
                results.append(one(*f))
            print("%d checks, %d failed" % (len(results), results.count(False)))
            return 0 if all(results) else 1
    except (OSError, ValueError) as e:
        print("derate: %s" % e, file=sys.stderr); return 2
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
