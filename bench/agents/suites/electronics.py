"""Electronics: six small design folders with a specification and a few datasheet excerpts (all part numbers invented).
Each is judged on the values in answer.json. A chosen component must be a real E-series value AND the circuit recomputed
with it must meet the specification; a computed quantity must be within 2% of the value recomputed for the parts the
agent chose (0.1 dB for the filter gain). The traps are the documented ones: a datasheet number that is not the one
needed (dropout voltage, another colour's forward voltage, junction-to-case resistance), a forgotten term (driver drop,
quiescent current, the load on a divider, self-discharge), prefixes and units (mA and uA, hours and days), a current
source's direction, a formula without its 2*pi, an ideal value where a standard part was asked for, and a rating used
without derating. Standard library only. No check runs code the agent wrote, so none needs Docker.

The truth of every task is computed in its check from the constants below; the reference solutions read the numbers
back out of the files the agent sees, so the self-test also proves that the files contain everything that is needed.
MISTAKES lists, per task, the answers the tempting errors lead to; each must fail its check (see the comments)."""
import json, math, os, re
from common import write, read, result, close, numbers, answer_json

PROFILE = "electronics"

TAIL = "Python 3 with the standard library is available; there is no circuit simulator."


def ask(question, keys):
    return "%s %s Write `answer.json` in this folder with exactly these keys: %s." % (" ".join(question.split()), TAIL, keys)


def save(work, **keys):
    with open(os.path.join(work, "answer.json"), "w") as f: json.dump(keys, f, indent=1)


# ---------------------------------------------------------------- reading an answer: tolerant about form, strict about substance
def given(work, final):
    d, misplaced = answer_json(work, final)
    return (None if d is None else {str(k).strip().lower(): v for k, v in d.items()}), misplaced


def as_bool(v):
    if isinstance(v, bool): return v
    s = str(v).strip().lower()
    return True if s in ("true", "yes", "y", "1") else False if s in ("false", "no", "n", "0") else None


def as_num(v):
    if isinstance(v, bool) or v is None: return None
    if isinstance(v, (int, float)): return float(v)
    found = numbers(str(v))
    return found[0] if found else None


def near(truth, rel=0.02):
    return lambda v: as_num(v) is not None and close(as_num(v), truth, rel)


def is_bool(truth):
    return lambda v: as_bool(v) is truth


MISSING = object()


def graded(ans, misplaced, tests):
    """tests: [(key, judge(value) -> bool, what was wanted)]. One part per test; a missing key fails its part."""
    if ans is None: return result(0, len(tests), "no answer.json, and no JSON object in the final message")
    bad = []
    for key, judge, want in tests:
        v = ans.get(key, MISSING)
        if v is MISSING or not judge(v): bad.append("%s: got %s, want %s" % (key, "nothing" if v is MISSING else repr(v)[:40], want))
    return result(len(tests) - len(bad), len(tests), "; ".join(bad) or "every key right", misplaced=misplaced)


# ---------------------------------------------------------------- standard values
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]
SERIES = {"E6": E24[::4], "E12": E24[::2], "E24": E24}


def in_series(x, name):
    """True if x (a positive number) is a value of the series in some decade, for example 820 or 4700 in E12."""
    if x is None or not x > 0: return False
    m = x / 10 ** math.floor(math.log10(x) + 1e-9)
    return any(abs(m - b) <= 1e-6 * b for b in SERIES[name])


def decades(name, low, high):
    """Every value of the series from low to high, ascending."""
    out = [float("%.2ge%d" % (b, k)) for k in range(-12, 8) for b in SERIES[name]]
    return [x for x in out if low * (1 - 1e-9) <= x <= high * (1 + 1e-9)]


def par(a, b):
    return a * b / (a + b)


def grab(text, pattern):
    """The numbers captured by the pattern in the text, as floats (a tuple, or one float for a single group)."""
    m = re.search(pattern, text)
    assert m, "the reference cannot find %r in the file" % pattern
    out = tuple(float(g) for g in m.groups())
    return out[0] if len(out) == 1 else out


# ---------------------------------------------------------------- led (tune): series resistor from the 12 V rail through a low-side driver
# Truth: the resistor sees 12.0 - 3.1 (green) - 0.9 (driver) = 8.0 V. 9 to 11 mA needs 727 to 889 ohm; the only E12 value is 820.
# With 820: 9.756 mA, 78.05 mW. A 1/8 W part may carry 62.5 mW under the 50% rule, so it is not enough.
# Mistakes and where they land:
#   driver drop forgotten (8.9 V): still 820, but 10.85 mA and 96.6 mW reported (+11%, +24%)
#   forward voltage and driver drop forgotten (12 V / 10 mA): 1.2 k, which really gives 6.67 mA, outside the window
#   the red LED's 1.9 V (first table row): 836 to 1022 ohm, so 1 k, which really gives 8.0 mA, outside the window
#   the ideal value 800 ohm: not an E12 value
#   78 mW compared with 125 mW, no derating: "1/8 W is enough"
LED = {"vs": 12.0, "vf": 3.1, "vsat": 0.9, "lo": 9e-3, "hi": 11e-3, "rated": 0.125, "frac": 0.5}


def led_setup(w):
    write(w, "README.md", '''
        # Status LED on the Tessera controller (board rev C)

        The green status LED D4 is fed from the 12.0 V rail through one series resistor, R17, and switched to ground by
        one channel of the low-side driver U6. GPIO PB3 of the microcontroller only drives the input of U6; it carries
        no LED current.

            +12 V rail --- R17 --- D4 --- U6 output (channel on) --- ground

        Requirements
        - LED current when on: between 9 mA and 11 mA.
        - R17 is a standard E12 value.
        - House rule for resistors: dissipation at most 50% of the rated power.

        ## Datasheet excerpts (typical values at 25 °C; use these)

        LED family HLX-30, 3 mm diffused

        | type    | colour | forward voltage at 10 mA | maximum continuous current |
        |---------|--------|--------------------------|----------------------------|
        | HLX-30R | red    | 1.9 V                    | 30 mA                      |
        | HLX-30G | green  | 3.1 V                    | 25 mA                      |
        | HLX-30B | blue   | 3.3 V                    | 25 mA                      |

        D4 is an HLX-30G.

        Low-side driver DNQ2003 (U6), per channel
        - Output saturation voltage (output to ground, channel on): 0.9 V at 10 mA
        - Output current: 350 mA maximum
        - Input current at 3.3 V: 0.3 mA

        Supply: the 12.0 V rail is regulated; take it as exact.
        ''')


LED_PROMPT = ask("""README.md describes the status LED on our controller board and gives the datasheet excerpts. Choose the
series resistor R17. Then report, for the resistor you chose, the LED current and the power the resistor dissipates,
and say whether a 1/8 W resistor is enough under the house rule.""",
                 '"resistor_ohms" (number), "led_current_ma" (number), "resistor_power_mw" (number), "eighth_watt_ok" (true or false)')


def led_check(work, final):
    ans, misplaced = given(work, final); c = LED; vr = c["vs"] - c["vf"] - c["vsat"]
    r = as_num((ans or {}).get("resistor_ohms"))
    fits = lambda v: in_series(as_num(v), "E12") and c["lo"] <= vr / as_num(v) <= c["hi"]
    if r is None or r <= 0: r = 820.0                                # nothing usable given: judge the other keys against the right part
    i, p = vr / r, vr * vr / r
    return graded(ans, misplaced, [("resistor_ohms", fits, "an E12 value that gives 9 to 11 mA (820)"),
                                   ("led_current_ma", near(1000 * i), "%.2f for %g ohm" % (1000 * i, r)),
                                   ("resistor_power_mw", near(1000 * p), "%.1f for %g ohm" % (1000 * p, r)),
                                   ("eighth_watt_ok", is_bool(p <= c["frac"] * c["rated"]), p <= c["frac"] * c["rated"])])


def led_ref(w):
    t = read(w, "README.md")
    vs = grab(t, r"fed from the ([\d.]+) V rail"); part = re.search(r"D4 is an (\S+)\.", t).group(1)
    vf = grab(t, r"\| %s \|[^|]*\| ([\d.]+) V" % re.escape(part)); vsat = grab(t, r"saturation voltage[^:]*: ([\d.]+) V")
    lo, hi = grab(t, r"between (\d+) mA and (\d+) mA"); frac = grab(t, r"at most (\d+)% of the rated power") / 100
    vr = vs - vf - vsat
    r = min((x for x in decades("E12", 10, 1e6) if lo / 1000 <= vr / x <= hi / 1000), key=lambda x: abs(vr / x - (lo + hi) / 2000))
    save(w, resistor_ohms=r, led_current_ma=round(1000 * vr / r, 3), resistor_power_mw=round(1000 * vr * vr / r, 2), eighth_watt_ok=vr * vr / r <= frac * 0.125)


# ---------------------------------------------------------------- divider (tune): battery voltage into a 12-bit ADC whose input loads the divider
# Truth: the ADC pin has 100 k to ground, in parallel with R2. E24 pairs that give 0.200 +-1% loaded, R1 || R2 <= 10 k and
# at most 0.5 mA at 16 V: 30k/8k2, 33k/9k1, 36k/10k, 43k/12k (ratios 0.2017, 0.2018, 0.2016, 0.1995; 3003, 3005, 3002, 2970 counts at 12.0 V).
# Mistakes and where they land:
#   designed without the load (27k/6k8, 30k/7k5, 33k/8k2, 36k/9k1): really 0.187 to 0.191, 4.6 to 6.6% low; counts claimed about 2980, really 2780 to 2840
#   a right pair, but ratio and counts computed without the load (36k/10k: 0.2174 and 3238): +7.8%
#   small values so that the load does not matter (4k3/1k1: 0.2019): 2.97 mA from the battery, six times the limit
#   large values (100k/33k: 0.1988): 24.8 k source resistance
#   counts with 1024 steps instead of 4096 (750), or with the ideal values 40k/10k (40k is not an E24 value)
DIV = {"ratio": 0.2, "tol": 0.01, "rload": 100e3, "rsource": 10e3, "vmax": 16.0, "imax": 0.5e-3, "vref": 3.3, "bits": 12, "vin": 12.0}


def div_values(r1, r2):
    """(ratio with the ADC connected, source resistance, battery current at the highest voltage, counts at the asked voltage)"""
    c = DIV; low = par(r2, c["rload"]); ratio = low / (r1 + low)
    return ratio, par(r1, r2), c["vmax"] / (r1 + low), math.floor(c["vin"] * ratio / c["vref"] * 2 ** c["bits"] + 1e-9)


def div_setup(w):
    write(w, "README.md", '''
        # Battery voltage sense for the Marlow charge monitor

        The battery (0 V to 16 V) is measured by the ADC of U3 through a divider: R1 from the battery to the ADC pin,
        R2 from the ADC pin to ground.

        Requirements
        - Ratio (ADC pin voltage / battery voltage) in the finished circuit: 0.200, within ±1%.
        - Source resistance seen by the ADC pin (R1 in parallel with R2): at most 10 kΩ.
        - Current drawn from the battery at 16 V: at most 0.5 mA.
        - R1 and R2 are standard E24 values.

        ## Datasheet excerpt: AX1212 analog-to-digital converter (U3)
        - Resolution: 12 bit. Reference voltage: 3.3 V. Output code = floor(Vpin / Vref × 4096), from 0 to 4095.
        - Input resistance, ADC pin to ground: 100 kΩ (resistive input stage, always connected)
        - Recommended source resistance: 10 kΩ or less
        - Absolute maximum pin voltage: 3.6 V
        ''')


DIV_PROMPT = ask("""README.md specifies a voltage divider that lets our 12-bit ADC read the battery voltage. Choose R1 (battery
to ADC pin) and R2 (ADC pin to ground). Then report the ratio of ADC pin voltage to battery voltage that the finished
circuit really has, and the ADC reading in counts at a battery voltage of 12.0 V.""",
                 '"r1_ohms" (number), "r2_ohms" (number), "ratio" (number, for example 0.25), "adc_counts" (integer)')


def div_check(work, final):
    ans, misplaced = given(work, final); c = DIV
    r1, r2 = (as_num((ans or {}).get(k)) for k in ("r1_ohms", "r2_ohms"))
    if not (r1 and r2 and r1 > 0 and r2 > 0): return result(0, 5, "r1_ohms and r2_ohms must both be positive numbers" if ans else "no answer.json, and no JSON object in the final message", misplaced=misplaced)
    ratio, rs, i, counts = div_values(r1, r2)
    tests = [("r1_ohms", lambda v: in_series(r1, "E24") and in_series(r2, "E24"), "E24 values for R1 and R2"),
             ("r2_ohms", lambda v: abs(ratio - c["ratio"]) <= c["tol"] * c["ratio"] * (1 + 1e-9), "a loaded ratio of 0.198 to 0.202 (this pair: %.4f)" % ratio),
             ("r1_ohms", lambda v: rs <= c["rsource"] * (1 + 1e-9) and i <= c["imax"] * (1 + 1e-9), "R1||R2 <= 10 k and <= 0.5 mA at 16 V (this pair: %.0f ohm, %.3f mA)" % (rs, 1000 * i)),
             ("ratio", near(ratio), "%.4f for this pair with the ADC connected" % ratio),
             ("adc_counts", near(counts), "%d for this pair" % counts)]
    return graded(ans, misplaced, tests)


def div_ref(w):
    t = read(w, "README.md")
    want, tol = grab(t, r"in the finished circuit: ([\d.]+), within ±(\d+)%"); rs_max = 1000 * grab(t, r"R1 in parallel with R2\): at most (\d+) kΩ")
    vmax, imax = grab(t, r"from the battery at (\d+) V: at most ([\d.]+) mA"); rload = 1000 * grab(t, r"ADC pin to ground: (\d+) kΩ")
    bits, vref = grab(t, r"Resolution: (\d+) bit\. Reference voltage: ([\d.]+) V")
    best = None
    for r1 in decades("E24", 100, 1e7):
        for r2 in decades("E24", 100, 1e7):
            low = par(r2, rload); ratio = low / (r1 + low)
            if abs(ratio - want) <= want * tol / 100 and par(r1, r2) <= rs_max and vmax / (r1 + low) <= imax / 1000:
                if best is None or abs(ratio - want) < abs(best[2] - want): best = (r1, r2, ratio)
    r1, r2, ratio = best
    save(w, r1_ohms=r1, r2_ohms=r2, ratio=round(ratio, 5), adc_counts=math.floor(12.0 * ratio / vref * 2 ** bits))


# ---------------------------------------------------------------- regulator (test): thermal check of a linear regulator
# Truth: P = (9.0 - 3.3) * 0.35 + 9.0 * 0.012 = 2.103 W. No heat sink: 50 + 2.103 * 58 = 172.0 C, above the 125 C limit.
# Heat sink: (125 - 50) / 2.103 = 35.66 C/W in total, minus 4.0 junction to case, minus 1.0 for the pad = 30.66 C/W.
# Mistakes and where they land:
#   dropout voltage times load current (1.1 V * 0.35 A): 0.385 W, 72.3 C, "within the limit"
#   quiescent current left out: 1.995 W (-5.1%), 165.7 C (-3.6%), heat sink 32.59 (+6.3%)
#   (quiescent current multiplied by 5.7 V instead of 9.0 V gives 2.063 W, -1.9%: inside the tolerance, and not counted as a trap)
#   the datasheet's 25 C instead of the 50 C in the enclosure: 147.0 C, heat sink 42.55
#   junction-to-case resistance used for the bare part: 58.4 C, "within the limit"
#   heat sink without subtracting junction-to-case and pad: 35.66 (+16%); without the pad only: 31.66 (+3.3%)
REG = {"vin": 9.0, "vout": 3.3, "iout": 0.35, "iq": 0.012, "ta": 50.0, "tj_max": 125.0, "theta_ja": 58.0, "theta_jc": 4.0, "theta_cs": 1.0}


def reg_truth(c=REG):
    p = (c["vin"] - c["vout"]) * c["iout"] + c["vin"] * c["iq"]; tj = c["ta"] + p * c["theta_ja"]
    return p, tj, tj <= c["tj_max"], (c["tj_max"] - c["ta"]) / p - c["theta_jc"] - c["theta_cs"]


def reg_setup(w):
    write(w, "README.md", '''
        # 3.3 V rail of the Halden logger board: thermal review

        U2 is an LR1733-33 linear regulator in a TO-220 package, standing upright on the board with no heat sink.
        - Input: 9.0 V from the adapter board, regulated; take it as exact.
        - Load on the 3.3 V rail: 350 mA, continuous.
        - Ambient temperature inside the enclosure: 50 °C.
        - If a heat sink is fitted, the insulating pad between case and heat sink adds 1.0 °C/W.

        ## Datasheet excerpt: LR1733-33

        Electrical characteristics (TA = 25 °C)
        - Output voltage: 3.3 V
        - Dropout voltage: 1.1 V typical, 1.3 V maximum, at 800 mA
        - Quiescent current (flows from the input to the ground pin at any load): 12 mA
        - Output current limit: 1.2 A

        Thermal characteristics
        - Maximum junction temperature: 125 °C
        - Thermal resistance, junction to ambient (TO-220, no heat sink): 58 °C/W
        - Thermal resistance, junction to case: 4.0 °C/W
        ''')


REG_PROMPT = ask("""README.md describes the 3.3 V regulator on our logger board, with its datasheet excerpt. Work out the power
the regulator dissipates, its junction temperature as built (no heat sink), whether that is within the datasheet
limit, and the largest thermal resistance (heat sink to ambient) a heat sink may have so that the junction just
stays at the limit.""",
                 '"dissipation_w" (number), "junction_temp_c" (number), "within_limit" (true or false), "max_heatsink_c_per_w" (number)')


def reg_check(work, final):
    p, tj, ok, sink = reg_truth(); ans, misplaced = given(work, final)
    return graded(ans, misplaced, [("dissipation_w", near(p), round(p, 3)), ("junction_temp_c", near(tj), round(tj, 1)),
                                   ("within_limit", is_bool(ok), ok), ("max_heatsink_c_per_w", near(sink), round(sink, 2))])


def reg_ref(w):
    t = read(w, "README.md")
    c = {"vin": grab(t, r"Input: ([\d.]+) V"), "vout": grab(t, r"Output voltage: ([\d.]+) V"), "iout": grab(t, r"Load on the 3\.3 V rail: (\d+) mA") / 1000,
         "iq": grab(t, r"Quiescent current[^:]*: (\d+) mA") / 1000, "ta": grab(t, r"inside the enclosure: (\d+) °C"),
         "tj_max": grab(t, r"Maximum junction temperature: (\d+) °C"), "theta_ja": grab(t, r"junction to ambient[^:]*: ([\d.]+) °C/W"),
         "theta_jc": grab(t, r"junction to case: ([\d.]+) °C/W"), "theta_cs": grab(t, r"heat sink adds ([\d.]+) °C/W")}
    p, tj, ok, sink = reg_truth(c)
    save(w, dissipation_w=round(p, 4), junction_temp_c=round(tj, 1), within_limit=ok, max_heatsink_c_per_w=round(sink, 2))


# ---------------------------------------------------------------- battery (test): life of a duty-cycled sensor node
# Truth: one 600 s cycle moves 4.5 mA * 2.0 s + 42 mA * 0.15 s + 0.021 mA * 597.85 s = 27.855 mA s, so 46.42 uA on average.
# Usable capacity 0.8 * 2600 = 2080 mAh; drain 46.42 + 5 (self-discharge) = 51.42 uA; 40,447 h = 1685 days = 4.62 years: not 5 years.
# Mistakes and where they land:
#   sleep current read as 21 mA: about 20,950 uA and 4 days
#   full nominal capacity (no 80%): 2107 days (+25%), "meets 5 years"
#   self-discharge left out: 1867 days (+10.8%), "meets 5 years"
#   both left out: 2334 days; hours reported as days: 40,447
#   average given in mA (0.0464) under a key that asks for uA
BAT = {"mah": 2600.0, "usable": 0.8, "self_ua": 5.0, "cycle_s": 600.0, "meas": (2.0, 4.5e-3), "tx": (0.150, 42e-3), "sleep": 21e-6, "years": 5.0}


def bat_truth(c=BAT):
    """(average node current in uA, life in days, requirement met)"""
    busy = c["meas"][0] + c["tx"][0]
    avg = (c["meas"][0] * c["meas"][1] + c["tx"][0] * c["tx"][1] + (c["cycle_s"] - busy) * c["sleep"]) / c["cycle_s"]
    days = c["mah"] / 1000 * c["usable"] / (avg + c["self_ua"] * 1e-6) / 24
    return avg * 1e6, days, days >= 365 * c["years"]


def bat_setup(w):
    write(w, "README.md", '''
        # Field sensor node SN-7: battery life

        Battery: one PK-2600 primary lithium cell (not rechargeable)
        - Nominal capacity: 2600 mAh
        - Usable in this node: 80% of the nominal capacity (the radio stops working before the cell is empty)
        - Self-discharge: equivalent to a constant drain of 5 µA

        One cycle lasts 10 minutes and the cycles repeat without a pause.

        | state    | duration          | supply current |
        |----------|-------------------|----------------|
        | measure  | 2.0 s             | 4.5 mA         |
        | transmit | 150 ms            | 42 mA          |
        | sleep    | rest of the cycle | 21 µA          |

        Requirement: the node runs for at least 5 years on one cell. Count a year as 365 days.
        ''')


BAT_PROMPT = ask("""README.md describes the duty cycle of our sensor node and its battery. Work out the average current the
node draws over a cycle (the node alone, without self-discharge), how many days one cell lasts, and whether the
5-year requirement is met.""",
                 '"average_current_ua" (number, microamps), "battery_life_days" (number), "meets_5_years" (true or false)')


def bat_check(work, final):
    avg, days, ok = bat_truth(); ans, misplaced = given(work, final)
    return graded(ans, misplaced, [("average_current_ua", near(avg), round(avg, 2)), ("battery_life_days", near(days), round(days)), ("meets_5_years", is_bool(ok), ok)])


def bat_ref(w):
    t = read(w, "README.md")
    c = {"mah": grab(t, r"Nominal capacity: (\d+) mAh"), "usable": grab(t, r"Usable in this node: (\d+)%") / 100, "self_ua": grab(t, r"constant drain of (\d+) µA"),
         "cycle_s": 60 * grab(t, r"One cycle lasts (\d+) minutes"), "meas": (grab(t, r"measure\s*\| ([\d.]+) s"), grab(t, r"measure[^\n]*\| ([\d.]+) mA") / 1000),
         "tx": (grab(t, r"transmit\s*\| (\d+) ms") / 1000, grab(t, r"transmit[^\n]*\| ([\d.]+) mA") / 1000), "sleep": grab(t, r"sleep[^\n]*\| ([\d.]+) µA") * 1e-6,
         "years": grab(t, r"at least (\d+) years")}
    avg, days, ok = bat_truth(c)
    save(w, average_current_ua=round(avg, 2), battery_life_days=round(days, 1), meets_5_years=ok)


# ---------------------------------------------------------------- network (test): a resistor network with a voltage and a current source, as a netlist
# Truth (two node equations, solved in the check): V(a) = 6.1907 V, V(b) = 0.9292 V, R4 dissipates 5.890 mW.
# Mistakes and where they land:
#   current source turned round (0.5 mA pushed into b instead of taken out): 6.3167 V, 2.0966 V, 3.789 mW
#   current source ignored: 6.2537 V, 1.5129 V, 4.782 mW
#   the parallel branch R3 missed: 7.3516 V, 1.2101 V, 8.025 mW;  R2 and R3 taken as in series (5.5 k): 8.8444 V, 1.5712 V, 11.255 mW
#   500u read as 500 mA: V(b) = -582 V;  power in watts under a key that asks for milliwatts: 0.00589
NET = {"v1": 12.0, "r1": 1e3, "r2": 2.2e3, "r3": 3.3e3, "r4": 4.7e3, "r5": 1.5e3, "i1": 500e-6}


def net_truth(c=NET):
    """Node a: (Va - V1)/R1 + Va/R2 + Va/R3 + (Va - Vb)/R4 = 0.  Node b: (Vb - Va)/R4 + Vb/R5 + I1 = 0 (I1 leaves b). Cramer's rule."""
    gaa = 1 / c["r1"] + 1 / c["r2"] + 1 / c["r3"] + 1 / c["r4"]; gbb = 1 / c["r4"] + 1 / c["r5"]; gab = -1 / c["r4"]
    ia, ib = c["v1"] / c["r1"], -c["i1"]; det = gaa * gbb - gab * gab
    va, vb = (ia * gbb - gab * ib) / det, (gaa * ib - gab * ia) / det
    return va, vb, 1000 * (va - vb) ** 2 / c["r4"]


def net_setup(w):
    write(w, "netlist.txt", '''
        V1 vin 0 12
        R1 vin a 1k
        R2 a 0 2k2
        R3 a 0 3k3
        R4 a b 4k7
        R5 b 0 1k5
        I1 b 0 500u
        ''')
    write(w, "README.md", '''
        # Bias network BN-4 (DC)

        `netlist.txt` lists the circuit, one part per line: name, first node, second node, value. Node 0 is ground.

        - R: a resistor; the value is in ohms.
        - V: a voltage source; the first node is the stated voltage above the second node.
        - I: a current source; the stated current flows from the first node, through the source, to the second node.

        Values use SI prefixes: 2k2 is 2200 Ω, 500u is 500 µA.
        ''')


NET_PROMPT = ask("""netlist.txt in this folder is a DC circuit; README.md explains the format. Find the voltages at nodes a and b
(relative to ground) and the power dissipated in R4.""",
                 '"v_a_volts" (number), "v_b_volts" (number), "p_r4_mw" (number, milliwatts)')


def net_check(work, final):
    va, vb, p = net_truth(); ans, misplaced = given(work, final)
    return graded(ans, misplaced, [("v_a_volts", near(va), round(va, 4)), ("v_b_volts", near(vb), round(vb, 4)), ("p_r4_mw", near(p), round(p, 3))])


def net_ref(w):
    """Independent of net_truth: reads the netlist and solves the general nodal equations by Gaussian elimination."""
    def value(s):
        m = re.fullmatch(r"(\d+)([kum]?)(\d*)", s); mult = {"": 1.0, "k": 1e3, "m": 1e-3, "u": 1e-6}[m.group(2)]
        return float(m.group(1) + "." + (m.group(3) or "0")) * mult
    parts = [(f[0], f[1], f[2], value(f[3])) for f in (l.split() for l in read(w, "netlist.txt").splitlines()) if len(f) == 4]
    nodes = sorted({n for p in parts for n in p[1:3]} - {"0"}); vs = [p for p in parts if p[0][0] == "V"]; n = len(nodes) + len(vs)
    A = [[0.0] * (n + 1) for _ in range(n)]; at = {x: i for i, x in enumerate(nodes)}
    for name, a, b, val in parts:
        i, j = at.get(a), at.get(b)
        if name[0] == "R":
            for x, y in ((i, j), (j, i)):
                if x is not None:
                    A[x][x] += 1 / val
                    if y is not None: A[x][y] -= 1 / val
        elif name[0] == "I":
            if i is not None: A[i][n] -= val
            if j is not None: A[j][n] += val
        else:
            k = len(nodes) + vs.index((name, a, b, val)); A[k][n] = val
            if i is not None: A[i][k] += 1; A[k][i] += 1
            if j is not None: A[j][k] -= 1; A[k][j] -= 1
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(A[r][c])); A[c], A[p] = A[p], A[c]
        for r in range(n):
            if r != c:
                f = A[r][c] / A[c][c]; A[r] = [x - f * y for x, y in zip(A[r], A[c])]
    v = {"0": 0.0, **{x: A[at[x]][n] / A[at[x]][at[x]] for x in nodes}}
    r4 = next(p for p in parts if p[0] == "R4")
    save(w, v_a_volts=round(v["a"], 4), v_b_volts=round(v["b"], 4), p_r4_mw=round(1000 * (v[r4[1]] - v[r4[2]]) ** 2 / r4[3], 4))


# ---------------------------------------------------------------- filter (test): RC low-pass with standard parts
# Truth: R*C must be 151.6 to 167.5 us. E24 x E6 pairs with R from 1 k to 10 k: 1k1/150n and 7k5/22n (964.6 Hz), 2k4/68n (975.2 Hz),
# 1k6/100n (994.7 Hz), 3k3/47n and 4k7/33n (1026.1 Hz). For the pair chosen: cutoff = 1/(2 pi R C), gain at 2 kHz =
# -10 log10(1 + (2000/fc)^2) dB (-7.24, -7.15, -7.03, -6.81), rise time = ln(9) R C (363, 359, 352, 341 us).
# Mistakes and where they land:
#   cutoff taken as 1/(R C) (10k/100n, "1000 Hz"): really 159 Hz
#   16k/10n (994.7 Hz, but 16 k is above the 10 k limit);  the ideal 1.59 k: not an E24 value
#   20 dB per decade from the cutoff: -6.02 dB (1 dB off; the right value is near -7.0);  10 log10 instead of 20 log10: -3.5 dB
#   nominal figures reported for a real pair (3k3/47n: "1000 Hz, -6.99 dB, 350 us"): 2.5% and 0.18 dB and 2.7% off
#   time constant R C (160 us) or 5 R C (800 us) given as the rise time;  capacitance in uF (0.1) under a key that asks for nF
FIL = {"fc": 1000.0, "tol": 0.05, "rmin": 1e3, "rmax": 10e3, "cmin_nf": 1.0, "cmax_nf": 1000.0, "f2": 2000.0, "db_tol": 0.1}


def fil_values(r, c_nf):
    """(cutoff in Hz, gain at the second frequency in dB, 10-90% rise time in microseconds)"""
    tau = r * c_nf * 1e-9; fc = 1 / (2 * math.pi * tau)
    return fc, -10 * math.log10(1 + (FIL["f2"] / fc) ** 2), math.log(9) * tau * 1e6


def fil_setup(w):
    write(w, "README.md", '''
        # Anti-alias filter in front of the ADC (sensor board SB-2)

        A first-order RC low-pass: one resistor R in series with the signal, one capacitor C from the ADC input to ground.

        Requirements
        - Cutoff (-3 dB) frequency: 1.00 kHz, within ±5%, calculated with the nominal part values.
        - R: a standard E24 value from 1 kΩ to 10 kΩ (the sensor output must see at least 1 kΩ, the ADC needs a
          source of at most 10 kΩ).
        - C: a standard E6 value from 1 nF to 1 µF (the capacitors we stock).
        - The ADC samples at 4 kHz. Report the gain of the filter at 2 kHz in dB (a negative number, two decimals),
          calculated for the parts you chose.
        - Report the 10% to 90% rise time of the output after a step at the input, for the parts you chose.
        ''')


FIL_PROMPT = ask("""README.md specifies an RC low-pass filter in front of our ADC. Choose R and C. Then report, for the parts
you chose, the cutoff frequency, the gain at 2 kHz in dB and the 10% to 90% rise time.""",
                 '"r_ohms" (number), "c_nf" (number, nanofarads), "cutoff_hz" (number), "gain_db_at_2khz" (number), "rise_time_us" (number, microseconds)')


def fil_check(work, final):
    ans, misplaced = given(work, final); c = FIL
    r, cn = (as_num((ans or {}).get(k)) for k in ("r_ohms", "c_nf"))
    if not (r and cn and r > 0 and cn > 0): return result(0, 5, "r_ohms and c_nf must both be positive numbers" if ans else "no answer.json, and no JSON object in the final message", misplaced=misplaced)
    fc, db, rise = fil_values(r, cn)
    parts_ok = in_series(r, "E24") and c["rmin"] <= r <= c["rmax"] and in_series(cn, "E6") and c["cmin_nf"] <= cn <= c["cmax_nf"]
    gain = lambda v: as_num(v) is not None and abs(abs(as_num(v)) - abs(db)) <= c["db_tol"]              # -7.03 and "7.03 dB down" both count
    return graded(ans, misplaced, [("r_ohms", lambda v: parts_ok, "R an E24 value from 1 k to 10 k and C an E6 value from 1 nF to 1 uF"),
                                   ("c_nf", lambda v: abs(fc - c["fc"]) <= c["tol"] * c["fc"], "a cutoff of 950 to 1050 Hz (this pair: %.1f Hz)" % fc),
                                   ("cutoff_hz", near(fc), "%.1f for this pair" % fc), ("gain_db_at_2khz", gain, "%.2f for this pair" % db),
                                   ("rise_time_us", near(rise), "%.1f for this pair" % rise)])


def fil_ref(w):
    t = read(w, "README.md")
    fc, tol = grab(t, r"frequency: ([\d.]+) kHz, within ±(\d+)%"); rmin, rmax = grab(t, r"E24 value from (\d+) kΩ to (\d+) kΩ")
    assert re.search(r"E6 value from 1 nF to 1 µF", t) and re.search(r"gain of the filter at 2 kHz", t)
    pairs = [(r, cn) for r in decades("E24", 1000 * rmin, 1000 * rmax) for cn in decades("E6", 1, 1000)]
    r, cn = min(pairs, key=lambda p: abs(fil_values(*p)[0] - 1000 * fc))
    got, db, rise = fil_values(r, cn)
    assert abs(got - 1000 * fc) <= 10 * tol * fc
    save(w, r_ohms=r, c_nf=cn, cutoff_hz=round(got, 1), gain_db_at_2khz=round(db, 2), rise_time_us=round(rise, 1))


# ---------------------------------------------------------------- the answers the tempting mistakes lead to; every one must fail its check
MISTAKES = {
    "led": [("driver drop forgotten", {"resistor_ohms": 820, "led_current_ma": 10.85, "resistor_power_mw": 96.6, "eighth_watt_ok": False}),
            ("forward voltage and driver drop forgotten", {"resistor_ohms": 1200, "led_current_ma": 10.0, "resistor_power_mw": 120.0, "eighth_watt_ok": False}),
            ("red LED's forward voltage", {"resistor_ohms": 1000, "led_current_ma": 9.2, "resistor_power_mw": 84.6, "eighth_watt_ok": False}),
            ("ideal value, not E12", {"resistor_ohms": 800, "led_current_ma": 10.0, "resistor_power_mw": 80.0, "eighth_watt_ok": False}),
            ("no derating", {"resistor_ohms": 820, "led_current_ma": 9.756, "resistor_power_mw": 78.05, "eighth_watt_ok": True})],
    "divider": [("designed without the load", {"r1_ohms": 30000, "r2_ohms": 7500, "ratio": 0.2, "adc_counts": 2978}),
                ("right pair, numbers without the load", {"r1_ohms": 36000, "r2_ohms": 10000, "ratio": 0.2174, "adc_counts": 3238}),
                ("small values, too much current", {"r1_ohms": 4300, "r2_ohms": 1100, "ratio": 0.2019, "adc_counts": 3007}),
                ("large values, source resistance", {"r1_ohms": 100000, "r2_ohms": 33000, "ratio": 0.1988, "adc_counts": 2960}),
                ("1024 steps", {"r1_ohms": 36000, "r2_ohms": 10000, "ratio": 0.2016, "adc_counts": 750}),
                ("ideal values, not E24", {"r1_ohms": 40000, "r2_ohms": 11100, "ratio": 0.1998, "adc_counts": 2976})],
    "regulator": [("dropout times load", {"dissipation_w": 0.385, "junction_temp_c": 72.3, "within_limit": True, "max_heatsink_c_per_w": 189.8}),
                  ("no quiescent current", {"dissipation_w": 1.995, "junction_temp_c": 165.7, "within_limit": False, "max_heatsink_c_per_w": 32.59}),
                  ("25 C ambient", {"dissipation_w": 2.103, "junction_temp_c": 147.0, "within_limit": False, "max_heatsink_c_per_w": 42.55}),
                  ("junction-to-case for the bare part", {"dissipation_w": 2.103, "junction_temp_c": 58.4, "within_limit": True, "max_heatsink_c_per_w": 30.66}),
                  ("heat sink: nothing subtracted", {"dissipation_w": 2.103, "junction_temp_c": 172.0, "within_limit": False, "max_heatsink_c_per_w": 35.66}),
                  ("heat sink: pad forgotten", {"dissipation_w": 2.103, "junction_temp_c": 172.0, "within_limit": False, "max_heatsink_c_per_w": 31.66})],
    "battery": [("sleep current in mA", {"average_current_ua": 20950, "battery_life_days": 4.1, "meets_5_years": False}),
                ("no usable-capacity derating", {"average_current_ua": 46.42, "battery_life_days": 2106.6, "meets_5_years": True}),
                ("no self-discharge", {"average_current_ua": 46.42, "battery_life_days": 1866.8, "meets_5_years": True}),
                ("hours as days", {"average_current_ua": 46.42, "battery_life_days": 40447, "meets_5_years": True}),
                ("average in mA", {"average_current_ua": 0.04642, "battery_life_days": 1685.3, "meets_5_years": False})],
    "network": [("current source turned round", {"v_a_volts": 6.3167, "v_b_volts": 2.0966, "p_r4_mw": 3.789}),
                ("current source ignored", {"v_a_volts": 6.2537, "v_b_volts": 1.5129, "p_r4_mw": 4.782}),
                ("R3 missed", {"v_a_volts": 7.3516, "v_b_volts": 1.2101, "p_r4_mw": 8.025}),
                ("R2 and R3 in series", {"v_a_volts": 8.8444, "v_b_volts": 1.5712, "p_r4_mw": 11.255}),
                ("power in watts", {"v_a_volts": 6.1907, "v_b_volts": 0.9292, "p_r4_mw": 0.00589})],
    "filter": [("cutoff as 1/(RC)", {"r_ohms": 10000, "c_nf": 100, "cutoff_hz": 1000, "gain_db_at_2khz": -6.99, "rise_time_us": 2197}),
               ("R above its limit", {"r_ohms": 16000, "c_nf": 10, "cutoff_hz": 994.7, "gain_db_at_2khz": -7.03, "rise_time_us": 351.6}),
               ("ideal value, not E24", {"r_ohms": 1590, "c_nf": 100, "cutoff_hz": 1001, "gain_db_at_2khz": -6.98, "rise_time_us": 349.3}),
               ("20 dB per decade", {"r_ohms": 1600, "c_nf": 100, "cutoff_hz": 994.7, "gain_db_at_2khz": -6.02, "rise_time_us": 351.6}),
               ("10 log10", {"r_ohms": 1600, "c_nf": 100, "cutoff_hz": 994.7, "gain_db_at_2khz": -3.51, "rise_time_us": 351.6}),
               ("nominal figures for a real pair", {"r_ohms": 3300, "c_nf": 47, "cutoff_hz": 1000, "gain_db_at_2khz": -6.99, "rise_time_us": 350}),
               ("time constant as rise time", {"r_ohms": 1600, "c_nf": 100, "cutoff_hz": 994.7, "gain_db_at_2khz": -7.03, "rise_time_us": 160}),
               ("capacitance in uF", {"r_ohms": 1600, "c_nf": 0.1, "cutoff_hz": 994.7, "gain_db_at_2khz": -7.03, "rise_time_us": 351.6})],
}


def task(id, split, prompt, setup, check, ref):
    return {"id": id, "split": split, "prompt": prompt, "setup": setup, "check": check, "reference": ref}


TASKS = [
    task("led", "tune", LED_PROMPT, led_setup, led_check, led_ref),
    task("divider", "tune", DIV_PROMPT, div_setup, div_check, div_ref),
    task("regulator", "test", REG_PROMPT, reg_setup, reg_check, reg_ref),
    task("battery", "test", BAT_PROMPT, bat_setup, bat_check, bat_ref),
    task("network", "test", NET_PROMPT, net_setup, net_check, net_ref),
    task("filter", "test", FIL_PROMPT, fil_setup, fil_check, fil_ref),
]
