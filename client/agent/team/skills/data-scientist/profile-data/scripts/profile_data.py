#!/usr/bin/env python3
"""profile_data - a short description of each CSV/TSV file, standard library only.   usage: profile_data.py FILE..."""
import csv, re, statistics, sys
from collections import Counter

MISSING = {"", "na", "n/a", "nan", "null", "none", "-", "?", "missing"}
DATE = [r"\d{4}-\d{2}-\d{2}", r"\d{1,2}/\d{1,2}/\d{2,4}", r"\d{1,2}\.\d{1,2}\.\d{2,4}", r"\d{4}/\d{2}/\d{2}"]


def num(v):
    try: return float(v.replace(",", "")) if re.fullmatch(r"\s*-?[\d,]*\.?\d+(e-?\d+)?\s*", v, re.I) else None
    except ValueError: return None


def profile(path):
    with open(path, newline="", errors="replace") as f:
        sample = f.read(4096); f.seek(0)
        delim = "\t" if sample.count("\t") > sample.count(",") else ";" if sample.count(";") > sample.count(",") else ","
        rows = list(csv.reader(f, delimiter=delim))
    if not rows: print("%s: empty" % path); return
    head, body = rows[0], rows[1:]
    print("== %s: %d rows, %d columns" % (path, len(body), len(head)))
    dup = len(body) - len({tuple(r) for r in body})
    if dup: print("   WARNING: %d exact duplicate rows" % dup)
    ragged = sum(1 for r in body if len(r) != len(head))
    if ragged: print("   WARNING: %d rows have a different number of fields than the header" % ragged)
    for i, name in enumerate(head):
        col = [r[i] if i < len(r) else "" for r in body]
        miss = sum(1 for v in col if v.strip().lower() in MISSING)
        vals = [v for v in col if v.strip().lower() not in MISSING]
        nums = [n for n in map(num, vals) if n is not None]
        distinct = len(set(vals)); notes = []
        if vals and len(nums) >= 0.9 * len(vals):
            q = sorted(nums); med = statistics.median(q)
            kind = "number"; desc = "min %g, median %g, max %g, mean %.4g" % (q[0], med, q[-1], statistics.fmean(q))
            if len(nums) < len(vals): notes.append("%d non-numeric values, e.g. %r" % (len(vals) - len(nums), [v for v in vals if num(v) is None][:3]))
            spread = statistics.pstdev(q) or 1
            far = [n for n in q if abs(n - med) > 6 * spread or n in (-1, -9, -99, -999, 999, 9999, 99999)]
            if far: notes.append("possible placeholder or extreme values: %s" % sorted(set(far))[:6])
            if q[0] < 0 and sum(1 for n in q if n < 0) < 0.02 * len(q): notes.append("%d negative values" % sum(1 for n in q if n < 0))
        else:
            kind = "text"; common = Counter(vals).most_common(5)
            desc = "%d distinct; most common: %s" % (distinct, ", ".join("%r x%d" % c for c in common))
            fmts = [p for p in DATE if any(re.fullmatch(p, v.strip()) for v in vals)]
            if fmts: kind = "date"
            if len(fmts) > 1: notes.append("%d different date formats" % len(fmts))
            folded = {v.strip().lower() for v in vals}
            if len(folded) < distinct:
                seen = {}
                for v in vals: seen.setdefault(v.strip().lower(), set()).add(v)
                notes.append("%d values differ only by case or spaces (e.g. %s)" % (distinct - len(folded), sorted(next(g for g in seen.values() if len(g) > 1))[:3]))
            units = Counter(re.sub(r"[-\d.,\s]+", "", v) for v in vals if re.match(r"\s*-?[\d.,]+\s*[a-zA-Z%]+\s*$", v))
            if len(units) > 1: notes.append("numbers with different units: %s" % dict(units.most_common(4)))
            elif len(units) == 1 and sum(units.values()) < len(vals): notes.append("some values carry a unit (%s), others do not" % list(units)[0])
        if distinct == len(col) and len(col) > 1: notes.append("unique per row (an identifier?)")
        elif "id" in name.lower() and distinct < len(vals): notes.append("%d repeated values in an id-like column" % (len(vals) - distinct))
        print("   %-22s %-6s missing %-5d %s" % (name[:22], kind, miss, desc))
        for n in notes: print("   %22s ! %s" % ("", n))


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    for p in sys.argv[1:]: profile(p)
