#!/usr/bin/env python3
"""ecalc - named electronics formulas with SI prefixes and standard component values. Standard library only.

  ecalc.py list                       every formula with its definition and inputs
  ecalc.py show NAME                  one formula
  ecalc.py calc NAME k=v k=v ...      compute; prints the definition, the inputs as understood and the results
  ecalc.py nearest VALUE [SERIES]     standard value: nearest, next lower, next higher (E6, E12, E24 default, E96)
  ecalc.py si VALUE...                show how values are read

Values are in base units (ohm, V, A, W, F, H, Hz, s, Ah, degrees C) with an optional SI prefix and unit:
4k7 = 4700, 100n = 1e-7, 2.2u, 10m = 0.01, 1M = 1e6, 4R7 = 4.7, 3.3V, 20mA, 100nF, 2600mAh, 5% = 0.05.
Lower-case m is milli, upper-case M is mega.
"""
import math, re, sys

PREFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "R": 1.0, "r": 1.0}
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]
SERIES = {"E6": E24[::4], "E12": E24[::2], "E24": E24, "E96": [round(10 ** (i / 96), 2) for i in range(96)]}
INF = float("inf")


def si(text):
    """A number with an optional SI prefix (also in place of the decimal point) and an optional unit."""
    t = text.strip().replace(",", "").replace(" ", "")
    if t.lower() in ("inf", "none", "open"): return INF
    if t.endswith("%"): return float(t[:-1]) / 100
    m = re.fullmatch(r"([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?)([pnuµμmkKMGRr]?)(\d*)(?:ohms?|Ω|Hz|Ah|°?C/W|K/W|°C|[VAWFHsC])?", t)
    if not m or (m.group(3) and (not m.group(2) or not m.group(1).isdigit())): raise ValueError(text)
    return float(m.group(1) + ("." + m.group(3) if m.group(3) else "")) * PREFIX.get(m.group(2), 1.0)


def eng(x, unit):
    """1.5e-05, 'A' -> '15 uA'. Units that take no prefix (dB, days, counts, ...) are printed as they are."""
    if unit not in ("ohm", "V", "A", "W", "F", "H", "Hz", "s") or x == 0 or not math.isfinite(x): return "%.6g %s" % (x, unit)
    for size, p in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")):
        if abs(x) >= size * 0.9999995: return "%.6g %s%s" % (x / size, p, unit)
    return "%.6g %s" % (x, unit)


def par(*r):
    r = [x for x in r if x != INF]
    return 0.0 if any(x == 0 for x in r) else 1 / sum(1 / x for x in r)


def ohm(a):
    if len(a) != 2: raise KeyError("give exactly two of v, i, r")
    v, i, r = a.get("v"), a.get("i"), a.get("r")
    if v is None: v = i * r
    elif i is None: i = v / r
    else: r = v / i
    return [("v", v, "V"), ("i", i, "A"), ("r", r, "ohm"), ("p", v * i, "W")]


def divider(a):
    low = par(a["r2"], a["rload"])
    out = [("vout", a["vin"] * low / (a["r1"] + low), "V"), ("ratio", low / (a["r1"] + low), ""), ("r_source", par(a["r1"], a["r2"]), "ohm"),
           ("i_in", a["vin"] / (a["r1"] + low), "A")]
    return out + ([("ratio_without_load", a["r2"] / (a["r1"] + a["r2"]), "")] if a["rload"] != INF else [])


def rc_gain(a):
    x = a["f"] * 2 * math.pi * a["r"] * a["c"]; g = 1 / math.sqrt(1 + x * x)
    return [("gain", g, ""), ("gain_db", 20 * math.log10(g), "dB"), ("phase", -math.degrees(math.atan(x)), "degrees")]


def battery(a):
    h = a["capacity"] * a["usable"] / (a["i_avg"] + a["i_self"])
    return [("hours", h, "hours"), ("days", h / 24, "days"), ("years", h / 24 / 365, "years of 365 days")]


def average(a):
    if len(a["currents"]) != len(a["times"]): raise KeyError("currents and times need the same number of entries")
    q = sum(i * t for i, t in zip(a["currents"], a["times"])); period = sum(a["times"])
    return [("i_avg", q / period, "A"), ("period", period, "s"), ("charge_per_period", q, "As")]


def adc(a):
    lsb = a["vref"] / 2 ** a["bits"]; top = 2 ** int(a["bits"]) - 1
    return [("step", lsb, "V"), ("counts", min(top, max(0, math.floor(a["vin"] / lsb + 1e-9))), "counts"), ("highest_count", top, "counts")]


# name: (definition, required inputs, optional inputs with defaults, function returning [(name, value, unit)])
F = {
    "ohm": ("Ohm's law from any two of v, i, r: V = I*R; also P = V*I", ["two of: v, i, r"], {}, ohm),
    "power": ("power from any two of v, i, r: P = V*I = I^2*R = V^2/R", ["two of: v, i, r"], {}, ohm),
    "series": ("resistors in series (or capacitors in parallel): sum", ["values"], {}, lambda a: [("total", sum(a["values"]), "")]),
    "parallel": ("resistors in parallel (or capacitors in series): 1 / sum(1/x)", ["values"], {}, lambda a: [("total", par(*a["values"]), "")]),
    "divider": ("Vout = Vin * R2' / (R1 + R2'), R2' = R2 in parallel with rload; r_source = R1 || R2", ["vin", "r1", "r2"], {"rload": INF}, divider),
    "led_resistor": ("R = (Vs - Vf - vdrop) / I; vdrop = drop of a switch or driver in series", ["vs", "vf", "i"], {"vdrop": 0.0},
                     lambda a: [("r_exact", (a["vs"] - a["vf"] - a["vdrop"]) / a["i"], "ohm")]),
    "led_current": ("I = (Vs - Vf - vdrop) / R; P_resistor = I^2 * R; P_led = Vf * I", ["vs", "vf", "r"], {"vdrop": 0.0},
                    lambda a: (lambda i: [("i", i, "A"), ("p_resistor", i * i * a["r"], "W"), ("p_led", a["vf"] * i, "W")])((a["vs"] - a["vf"] - a["vdrop"]) / a["r"])),
    "rc": ("RC low-pass or high-pass: tau = R*C; cutoff = 1 / (2*pi*R*C); rise time 10-90% = 2.197*R*C", ["r", "c"], {},
           lambda a: [("tau", a["r"] * a["c"], "s"), ("cutoff", 1 / (2 * math.pi * a["r"] * a["c"]), "Hz"), ("rise_10_90", math.log(9) * a["r"] * a["c"], "s")]),
    "rc_gain": ("RC low-pass at frequency f: gain = 1 / sqrt(1 + (2*pi*f*R*C)^2); dB = 20*log10(gain)", ["r", "c", "f"], {}, rc_gain),
    "rc_time": ("time for an RC step response to reach a fraction of the final value: t = -R*C*ln(1 - fraction)", ["r", "c", "fraction"], {},
                lambda a: [("t", -a["r"] * a["c"] * math.log(1 - a["fraction"]), "s")]),
    "lc": ("LC resonance or second-order cutoff: f0 = 1 / (2*pi*sqrt(L*C)); Z0 = sqrt(L/C)", ["l", "c"], {},
           lambda a: [("f0", 1 / (2 * math.pi * math.sqrt(a["l"] * a["c"])), "Hz"), ("z0", math.sqrt(a["l"] / a["c"]), "ohm")]),
    "t555_astable": ("555 astable: t_high = 0.693*(Ra+Rb)*C; t_low = 0.693*Rb*C; f = 1.443 / ((Ra + 2*Rb)*C); duty = t_high / period", ["ra", "rb", "c"], {},
                     lambda a: [("f", 1 / (math.log(2) * (a["ra"] + 2 * a["rb"]) * a["c"]), "Hz"), ("t_high", math.log(2) * (a["ra"] + a["rb"]) * a["c"], "s"),
                                ("t_low", math.log(2) * a["rb"] * a["c"], "s"), ("duty", (a["ra"] + a["rb"]) / (a["ra"] + 2 * a["rb"]), "")]),
    "t555_monostable": ("555 monostable pulse: t = 1.1 * R * C", ["r", "c"], {}, lambda a: [("t", math.log(3) * a["r"] * a["c"], "s")]),
    "opamp_inverting": ("inverting amplifier: gain = -Rf / Rin; input resistance = Rin", ["rf", "rin"], {}, lambda a: [("gain", -a["rf"] / a["rin"], "")]),
    "opamp_noninverting": ("non-inverting amplifier: gain = 1 + Rf / Rg", ["rf", "rg"], {}, lambda a: [("gain", 1 + a["rf"] / a["rg"], "")]),
    "regulator": ("linear regulator: P = (Vin - Vout)*Iout + Vin*Iq; efficiency = Vout*Iout / (Vin*(Iout+Iq)); headroom = Vin - Vout must exceed the dropout voltage",
                  ["vin", "vout", "iout"], {"iq": 0.0},
                  lambda a: [("p", (a["vin"] - a["vout"]) * a["iout"] + a["vin"] * a["iq"], "W"), ("headroom", a["vin"] - a["vout"], "V"),
                             ("efficiency", a["vout"] * a["iout"] / (a["vin"] * (a["iout"] + a["iq"])), "")]),
    "junction_temp": ("Tj = Ta + P * theta (theta = junction to ambient, or the sum junction-case + case-sink + sink-ambient), degrees C", ["p", "theta", "ta"], {},
                      lambda a: [("tj", a["ta"] + a["p"] * a["theta"], "C")]),
    "heatsink": ("largest heat-sink resistance: theta_sa = (Tj_max - Ta) / P - theta_jc - theta_cs, C/W; zero or less means no heat sink is enough",
                 ["p", "ta", "tj_max", "theta_jc"], {"theta_cs": 0.0},
                 lambda a: [("theta_total_max", (a["tj_max"] - a["ta"]) / a["p"], "C/W"), ("theta_sa_max", (a["tj_max"] - a["ta"]) / a["p"] - a["theta_jc"] - a["theta_cs"], "C/W")]),
    "duty_average": ("average current over one cycle: sum(current * time) / sum(time); list every state, sleep included, times in seconds", ["currents", "times"], {}, average),
    "battery_life": ("hours = capacity (Ah) * usable fraction / (average current + self-discharge current)", ["capacity", "i_avg"], {"usable": 1.0, "i_self": 0.0}, battery),
    "adc": ("ADC: step = Vref / 2^bits; counts = floor(Vin / step), at most 2^bits - 1", ["vref", "bits", "vin"], {}, adc),
    "i2c_pullup": ("I2C pull-up range: Rmin = (Vdd - Vol) / Iol; Rmax = t_rise / (0.8473 * C_bus); t_rise 1000 ns standard mode, 300 ns fast mode",
                   ["vdd", "cbus"], {"trise": 1e-6, "vol": 0.4, "iol": 3e-3},
                   lambda a: [("r_min", (a["vdd"] - a["vol"]) / a["iol"], "ohm"), ("r_max", a["trise"] / (0.8473 * a["cbus"]), "ohm")]),
}
LISTS = ("values", "currents", "times")


def nearest(x, name):
    """(nearest, next lower or equal, next higher or equal) standard values around x."""
    d = math.floor(math.log10(x))
    cand = sorted(float("%.3ge%d" % (b, k)) for k in (d - 1, d, d + 1) for b in SERIES[name])
    low = max(c for c in cand if c <= x * (1 + 1e-9)); high = min(c for c in cand if c >= x * (1 - 1e-9))
    return (low if x - low <= high - x else high), low, high


def main(a):
    if a[:1] == ["list"]:
        for k, (d, need, opt, _) in F.items():
            print("%-18s %s\n%18s inputs: %s" % (k, d, "", ", ".join(need + ["%s=%g (optional)" % kv for kv in opt.items()])))
    elif len(a) == 2 and a[0] == "show" and a[1] in F:
        d, need, opt, _ = F[a[1]]
        print("%s = %s\ninputs: %s" % (a[1], d, ", ".join(need + ["%s=%g (optional)" % kv for kv in opt.items()])))
    elif len(a) >= 2 and a[0] == "si":
        for t in a[1:]:
            try: print("%s = %.10g" % (t, si(t)))
            except ValueError: sys.exit("not a value: %r" % t)
    elif len(a) in (2, 3) and a[0] == "nearest":
        name = (a[2] if len(a) == 3 else "E24").upper()
        if name not in SERIES: sys.exit("series must be one of: " + ", ".join(SERIES))
        try: x = si(a[1])
        except ValueError: sys.exit("not a value: %r" % a[1])
        if not 0 < x < INF: sys.exit("the value must be positive")
        for label, v in zip(("nearest", "next lower", "next higher"), nearest(x, name)):
            print("%-11s %-10.10g (%+.2f%% from %.6g)" % (label, v, 100 * (v - x) / x, x))
    elif len(a) >= 2 and a[0] == "calc":
        if a[1] not in F: sys.exit("no formula %r; run: ecalc.py list" % a[1])
        d, need, opt, fn = F[a[1]]; got = {}
        for kv in a[2:]:
            k, _, v = kv.partition("=")
            try: got[k] = [si(x) for x in v.split(",")] if k in LISTS else si(v)
            except ValueError: sys.exit("%s is not a value: %r" % (k, v))
        if fn is ohm: missing, extra = [], [k for k in got if k not in ("v", "i", "r")]
        else: missing = [k for k in need if k not in got]; extra = [k for k in got if k not in need and k not in opt]
        if missing or extra: sys.exit("%s needs: %s%s%s" % (a[1], ", ".join(need + ["%s (optional)" % k for k in opt]), ("; missing " + ", ".join(missing)) if missing else "", ("; not used " + ", ".join(extra)) if extra else ""))
        try: out = fn({**opt, **got})
        except (ZeroDivisionError, ValueError): sys.exit("cannot compute: division by zero or a value out of range; check the inputs")
        except KeyError as e: sys.exit("%s: %s" % (a[1], e.args[0]))
        print("%s = %s" % (a[1], d))
        print("inputs: " + ", ".join("%s=%s" % (k, ",".join("%.6g" % x for x in v) if isinstance(v, list) else "%.6g" % v) for k, v in got.items()))
        for name, v, unit in out:
            plain = "%.6g %s" % (v, unit); pretty = eng(v, unit)
            print("result: %s = %s" % (name, plain.strip() if pretty == plain else "%s (%s)" % (plain, pretty)))
    else:
        print(__doc__); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
