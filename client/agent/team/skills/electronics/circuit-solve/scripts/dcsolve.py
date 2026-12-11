#!/usr/bin/env python3
"""dcsolve - node voltages, branch currents and power of a DC network. Standard library only.

  dcsolve.py FILE [--json]     (FILE may be - for standard input)

Netlist: one part per line; text after # is a comment; node 0 (or gnd) is ground.
  R<name> n1 n2 ohms
  V<name> n1 n2 volts     n1 is held `volts` above n2
  I<name> n1 n2 amps      the current flows from n1 through the source to n2 (out of node n1, into node n2)
Values take SI prefixes: 4k7, 2k2, 500u, 2m, 1M. Lower-case m is milli, upper-case M is mega.
For every part it prints the voltage from n1 to n2, the current from n1 to n2 through the part, and the power
(dissipated by a resistor, delivered by a source; a negative source power means the source absorbs power).
"""
import json, re, sys

PREFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "R": 1.0, "r": 1.0}


def si(text):
    m = re.fullmatch(r"([+-]?\d*\.?\d+(?:[eE][+-]?\d+)?)([pnuµμmkKMGRr]?)(\d*)(?:ohms?|Ω|[VA])?", text.strip())
    if not m or (m.group(3) and (not m.group(2) or not m.group(1).isdigit())): raise ValueError(text)
    return float(m.group(1) + ("." + m.group(3) if m.group(3) else "")) * PREFIX.get(m.group(2), 1.0)


def parse(text):
    parts = []
    for n, line in enumerate(text.splitlines(), 1):
        f = line.split("#")[0].split()
        if not f: continue
        if len(f) != 4 or f[0][0].upper() not in "RVI": raise ValueError("line %d: expected `R|V|I<name> node node value`, got %r" % (n, line.strip()))
        try: value = si(f[3])
        except ValueError: raise ValueError("line %d: %r is not a value" % (n, f[3]))
        kind = f[0][0].upper(); a, b = ("0" if x.lower() in ("0", "gnd") else x for x in f[1:3])
        if a == b: raise ValueError("line %d: %s has both ends on node %s" % (n, f[0], a))
        if kind == "R" and value <= 0: raise ValueError("line %d: a resistance must be positive" % n)
        if f[0] in [p[1] for p in parts]: raise ValueError("line %d: the name %s is used twice" % (n, f[0]))
        parts.append((kind, f[0], a, b, value))
    if not parts: raise ValueError("the netlist is empty")
    if not any("0" in p[2:4] for p in parts): raise ValueError("no part touches ground (node 0)")
    return parts


def gauss(A, b):
    """Solve A x = b by Gaussian elimination with partial pivoting; None when there is no unique solution."""
    n = len(b); M = [row[:] + [b[i]] for i, row in enumerate(A)]
    scale = max((abs(x) for row in A for x in row), default=0.0) or 1.0
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-12 * scale: return None
        M[c], M[p] = M[p], M[c]
        for r in range(c + 1, n):
            f = M[r][c] / M[c][c]
            if f:
                for k in range(c, n + 1): M[r][k] -= f * M[c][k]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (M[r][n] - sum(M[r][k] * x[k] for k in range(r + 1, n))) / M[r][r]
    return x


def solve(parts):
    """Modified nodal analysis: unknowns are the node voltages and the current through each voltage source."""
    nodes = sorted({n for p in parts for n in p[2:4]} - {"0"}); at = {n: i for i, n in enumerate(nodes)}
    vs = [p for p in parts if p[0] == "V"]; size = len(nodes) + len(vs)
    A = [[0.0] * size for _ in range(size)]; rhs = [0.0] * size
    for kind, name, a, b, val in parts:
        i, j = at.get(a), at.get(b)
        if kind == "R":
            g = 1 / val
            if i is not None: A[i][i] += g
            if j is not None: A[j][j] += g
            if i is not None and j is not None: A[i][j] -= g; A[j][i] -= g
        elif kind == "I":
            if i is not None: rhs[i] -= val
            if j is not None: rhs[j] += val
        else:
            k = len(nodes) + vs.index((kind, name, a, b, val)); rhs[k] = val
            if i is not None: A[i][k] += 1; A[k][i] += 1
            if j is not None: A[j][k] -= 1; A[k][j] -= 1
    x = gauss(A, rhs)
    if x is None: raise ValueError("no unique solution: a node has no path to ground through resistors or voltage sources, or voltage sources fight each other")
    volt = {"0": 0.0, **{n: x[at[n]] for n in nodes}}; rows = []
    for kind, name, a, b, val in parts:
        v = volt[a] - volt[b]
        cur = v / val if kind == "R" else val if kind == "I" else x[len(nodes) + vs.index((kind, name, a, b, val))]
        rows.append({"part": name, "from": a, "to": b, "volts": v, "amps": cur, "watts": v * cur if kind == "R" else -v * cur})
    return volt, rows


def main(a):
    as_json = "--json" in a; a = [x for x in a if x != "--json"]
    if len(a) != 1: print(__doc__); return 2
    try:
        text = sys.stdin.read() if a[0] == "-" else open(a[0]).read()
        volt, rows = solve(parse(text))
    except (OSError, ValueError) as e: sys.exit("dcsolve: %s" % e)
    used = sum(r["watts"] for r in rows if r["part"][0].upper() == "R"); made = sum(r["watts"] for r in rows if r["part"][0].upper() != "R")
    if as_json: print(json.dumps({"nodes": volt, "parts": rows, "power_dissipated": used, "power_delivered": made}, indent=1)); return 0
    for n in sorted(volt, key=lambda n: (n != "0", n)): print("V(%s) = %.6g V" % (n, volt[n]))
    print("%-8s %-12s %12s %14s %14s" % ("part", "from -> to", "volts", "amps", "watts"))
    for r in rows: print("%-8s %-12s %12.6g %14.6g %14.6g" % (r["part"], "%s -> %s" % (r["from"], r["to"]), r["volts"], r["amps"], r["watts"]))
    print("power check: resistors dissipate %.6g W, sources deliver %.6g W (%s)" % (used, made, "equal" if abs(used - made) <= 1e-9 * max(abs(used), abs(made), 1e-30) + 1e-18 else "NOT EQUAL"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
