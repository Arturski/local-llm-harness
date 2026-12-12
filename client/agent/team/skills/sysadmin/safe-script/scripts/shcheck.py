#!/usr/bin/env python3
"""shcheck - find the common faults in a bash script when shellcheck is not installed. Standard library only.

  shcheck.py FILE...        prints FILE:LINE: CODE message; exit status 1 if anything was found, 0 if clean

  SYNTAX  bash -n reports a syntax error
  STRICT  no `set -euo pipefail` (or one of -e, -u, pipefail is missing)
  QUOTE   $var, ${var}, $1, $@ or $(cmd) outside double quotes: it is split at spaces and expanded as a glob
  FORLS   for x in $(ls ...) / $(find ...) / $(cat ...): breaks on spaces and newlines in names
  LS      output of ls used as data (ls | ..., $(ls ...)): use a glob or find -print0
  FIND0   find piped to xargs or a read loop without -print0 / xargs -0 / read -d ''
  READ    read without -r (backslashes are eaten)
  TICK    backticks: use $(...)
  CD      cd without `|| exit` (the next command would run in the wrong folder)
  RM      rm -r on a path built from a variable that is never tested: add ${VAR:?} or a test for empty and /
It reads the text; it does not run the script. Not flagged: assignments (x=$y), [[ ... ]], (( ... )), case $x in,
and $? $# $$ $!. A finding can be wrong: say why if you leave one in.
"""
import re, subprocess, sys

ASSIGN = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=")
OPEN = ("top", "sub", "paren", "tick")           # the states in which text is outside quotes


def scan(text):
    """Walk the script once; yield (line, kind, detail) for every expansion outside double quotes and every backtick pair."""
    stack, starts, i, n, line = ["top"], [0], 0, len(text), 1     # starts: where the current word began, per open state
    heredocs, dbl = [], 0                                        # here-doc end words still to come; depth of [[ ]]
    while i < n:
        c, state = text[i], stack[-1]
        if c == "\n":
            line += 1
            if heredocs and state in OPEN:                           # skip the here-doc bodies
                for end, strip in heredocs:
                    while i + 1 < n:
                        j = text.find("\n", i + 1); j = n if j < 0 else j
                        body = text[i + 1:j]; i = j; line += 1
                        if (body.lstrip("\t") if strip else body) == end: break
                heredocs = []
                if i >= n: break
            i += 1; starts[-1] = i; continue
        if state == "sq":
            if c == "'": stack.pop()
            i += 1; continue
        if c == "\\":
            line += text[i + 1:i + 2] == "\n"; i += 2; continue
        if state == "brace":                                         # inside ${ ... }
            if c == "}": stack.pop()
            elif text.startswith("${", i): stack.append("brace"); i += 1
            i += 1; continue
        if state == "arith":                                         # inside $(( ... )) or (( ... ))
            if text.startswith("))", i): stack.pop(); i += 1
            i += 1; continue
        if state == "dq":
            if c == '"': stack.pop(); i += 1; continue
        else:
            if c == '"': stack.append("dq"); i += 1; continue
            if c == "'": stack.append("sq"); i += 1; continue
            if c == "#" and (i == 0 or text[i - 1] in " \t\n;(&|"):  # a comment
                j = text.find("\n", i); i = n if j < 0 else j; continue
            if c == ")" and state in ("sub", "paren"): stack.pop(); starts.pop(); i += 1; continue
            if c in " \t;|&": starts[-1] = i + 1
            if text.startswith("[[", i) and text[i + 2:i + 3] in " \t": dbl += 1
            elif text.startswith("]]", i) and dbl: dbl -= 1
            elif text.startswith("((", i): stack.append("arith"); i += 2; continue
            elif c == "(": stack.append("paren"); starts.append(i + 1); i += 1; continue
            m = re.match(r"<<(-?)\s*(['\"]?)([\w.-]+)\2", text[i:])
            if m and not text.startswith("<<<", i): heredocs.append((m.group(3), bool(m.group(1)))); i += m.end(); continue
        if c == "`":
            if state == "tick": stack.pop(); starts.pop()
            else: yield line, "TICK", ""; stack.append("tick"); starts.append(i + 1)
            i += 1; continue
        if c == "$" and i + 1 < n:
            before = text[text.rfind("\n", 0, i) + 1:i]
            safe = state == "dq" or dbl or ASSIGN.match(text[starts[-1]:i]) or re.search(r"(?:^|[\s;])case\s+$", before)
            if text.startswith("$((", i): stack.append("arith"); i += 3; continue
            if text[i + 1] == "(":
                if not safe: yield line, "SUB", before
                stack.append("sub"); starts.append(i + 2); i += 2; continue
            if text[i + 1] == "{":
                j = text.find("}", i); name = text[i + 2:j if j > 0 else n]
                if not safe and not name.startswith("#"): yield line, "QUOTE", "${%s}" % re.split(r"[:\[#%/]", name)[0]
                stack.append("brace"); i += 2; continue
            m = re.match(r"[A-Za-z_]\w*|[0-9@*]", text[i + 1:])
            if m:
                if not safe: yield line, "QUOTE", "$" + m.group(0)
                i += 1 + m.end(); continue
        i += 1


def logical(lines):
    """(first line number, text) with comments removed and lines that end in | \\ && or || joined to the next."""
    out, cur, first = [], "", 0
    for no, l in enumerate(lines, 1):
        l = re.sub(r"(^|\s)#.*", "", l).rstrip()
        if not cur: first = no
        cur += (" " if cur else "") + l.rstrip("\\")
        if not re.search(r"(\\|\||&&)$", l): out.append((first, cur)); cur = ""
    if cur: out.append((first, cur))
    return out


def guarded(var, text):
    v = re.escape(var)
    return re.search(r"\$\{%s:\?|-[nzd]\s+\"?\$\{?%s\b|case\s+\"?\$\{?%s\b|\$\{?%s\}?\"?\s*(?:!=|==?)\s*\"?/|\b%s=\"?\$\(\s*mktemp\b" % (v, v, v, v, v), text) is not None


def check(path):
    try: text = open(path, errors="replace").read()
    except OSError as e: return ["%s:0: cannot read: %s" % (path, e)]
    out, lines = set(), text.split("\n")
    add = lambda no, code, msg: out.add((no, "%s:%d: %-6s %s" % (path, no, code, msg)))
    try:
        r = subprocess.run(["bash", "-n", path], capture_output=True, text=True, timeout=20)
        if r.returncode: add(1, "SYNTAX", (r.stderr.strip().splitlines() or ["bash -n failed"])[0])
    except (OSError, subprocess.TimeoutExpired): pass
    code = logical(lines); flat = "\n".join(l for _, l in code)
    opts = "".join(re.findall(r"(?m)^\s*set\s+-([A-Za-z]+)", flat))
    missing = [name for name, ok in (("-e", "e" in opts or "errexit" in flat), ("-u", "u" in opts or "nounset" in flat),
                                     ("pipefail", "pipefail" in flat)) if not ok]
    if missing: add(1, "STRICT", "missing %s: start the script with `set -euo pipefail`" % ", ".join(missing))
    for no, kind, detail in scan(text):
        if kind == "TICK": add(no, "TICK", "backticks: write $(...)")
        elif kind == "QUOTE": add(no, "QUOTE", "%s outside double quotes: write \"%s\"" % (detail, detail))
        elif re.search(r"\bfor\s+\w+\s+in\b[^;]*$", detail):
            add(no, "FORLS", "loop over command output splits names at spaces: use a glob, or find ... -print0 | while IFS= read -r -d '' f")
        else: add(no, "QUOTE", "$(...) outside double quotes: write \"$(...)\"")
    for no, l in code:
        if re.search(r"(?:^|[|;&(]|\$\(|`)\s*ls\b[^|;&)]*\|", l) or re.search(r"(?:\$\(|`)\s*ls\b", l):
            add(no, "LS", "output of ls used as data: names with spaces or newlines break it; use a glob or find -print0")
        m = re.search(r"\bfind\b([^|]*)\|(.*)", l)
        if m and re.search(r"\bxargs\b|\bread\b", m.group(2)):
            head, tail = m.groups()
            if "-print0" not in head and "\\0" not in head: add(no, "FIND0", "find piped without -print0: names with spaces or newlines break")
            elif re.search(r"\bxargs\b(?![^|]*\s(?:-\w*0|--null)\b)", tail): add(no, "FIND0", "xargs without -0 after find -print0")
            elif re.search(r"\bread\b(?![^|;]*-d)", tail): add(no, "FIND0", "read loop without -d '' after find -print0")
        for m in re.finditer(r"(?:^|[;|&]\s*|\b(?:while|until|do|then|if)\s+)(?:IFS=\S*\s+)?read\b([^;|&]*)", l):
            if not any("r" in w for w in m.group(1).split() if w.startswith("-")): add(no, "READ", "read without -r")
        if re.match(r"\s*cd\b", l) and not re.search(r"\|\||&&", l): add(no, "CD", "cd without `|| exit 1`")
        if re.search(r"\brm\s+(?:-\w+\s+)*(?:-\w*[rR]|--recursive)", l):
            before = "\n".join(t for k, t in code if k <= no)
            for var in re.findall(r"\$\{?([A-Za-z_]\w*)", l):
                if not guarded(var, before):
                    add(no, "RM", "rm -r on $%s, which is never tested: an empty value deletes from /. Use \"${%s:?}\" or test it first" % (var, var)); break
    return [m for _, m in sorted(out)]


def main(argv):
    if not argv or argv[0] in ("-h", "--help"): print(__doc__.strip(), file=sys.stderr); return 2
    total = 0
    for path in argv:
        found = check(path); total += len(found)
        for f in found: print(f)
        print("%s: %d finding%s" % (path, len(found), "" if len(found) == 1 else "s"))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
