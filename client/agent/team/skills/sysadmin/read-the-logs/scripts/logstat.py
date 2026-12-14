#!/usr/bin/env python3
"""logstat - count log lines by a field inside a time window, and show the first lines that match. Standard library only.

  logstat.py FILE                                    shape found, lines parsed and not parsed, first and last time, the fields
  logstat.py FILE --by status                        lines per value of a field, most frequent first
  logstat.py FILE --by minute --where 'status~^5'    --where FIELD=VALUE (equal) or FIELD~REGEX (regex found in the value)
  logstat.py FILE --since 14:10 --until 14:19:59 --where class=5xx --by ip,path
  logstat.py FILE --where class=5xx --show 3         the first 3 matching lines, with their line numbers

Shapes, recognised from the first lines:
  access  nginx/apache combined: fields ip time method path status class (2xx..5xx) bytes referer agent
  syslog  "Mar 14 02:11:09 host prog[pid]: text" or an ISO time first: fields time host prog pid level text
  json    one JSON object per line: every key is a field; the time is read from time, timestamp, ts or @timestamp
Every shape also has minute (HH:MM), hour (HH) and day (YYYY-MM-DD). --where can be repeated; all must hold.
--since and --until are both INCLUDED and are compared with the time as written in the log (no time zone conversion):
give HH:MM[:SS] for a time of day, or "YYYY-MM-DD HH:MM[:SS]"; without seconds, --since means :00 and --until :59.
--top N sets how many values are listed (default 20). A line that fits no shape is counted as "not parsed", never dropped silently.
"""
import json, re, sys
from collections import Counter
from datetime import datetime, timezone

ACCESS = re.compile(r'(\S+) \S+ \S+ \[([^\]]+)\] "(?:(\S+) (\S+)[^"]*|[^"]*)" (\d{3}) (\S+)(?: "([^"]*)" "([^"]*)")?')
SYSLOG = re.compile(r'([A-Z][a-z]{2} [ \d]\d \d\d:\d\d:\d\d|\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d\S*) (\S+) ([^\s:\[]+)(?:\[(\d+)\])?: ?(.*)')
LEVEL = re.compile(r"\b(emerg|alert|crit(?:ical)?|err(?:or)?|warn(?:ing)?|notice|info|debug|fail(?:ed|ure)?)\b", re.I)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def when(text):
    """A datetime from the usual ways logs write the time, without its zone; None if it is none of them."""
    text = str(text).strip()
    m = re.match(r"(\d\d)/([A-Z][a-z]{2})/(\d{4}):(\d\d):(\d\d):(\d\d)", text)
    if m and m.group(2) in MONTHS: return datetime(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)), *map(int, m.groups()[3:]))
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d)(?::(\d\d))?", text)
    if m: return datetime(*(int(x or 0) for x in m.groups()))
    m = re.match(r"([A-Z][a-z]{2}) ([ \d]\d) (\d\d):(\d\d):(\d\d)", text)
    if m and m.group(1) in MONTHS: return datetime(1900, MONTHS.index(m.group(1)) + 1, int(m.group(2)), *map(int, m.groups()[2:]))
    if re.fullmatch(r"\d{10}(\.\d+)?", text): return datetime.fromtimestamp(float(text), timezone.utc).replace(tzinfo=None)
    return None


def parse(line, shape):
    if shape == "access":
        m = ACCESS.match(line)
        if not m: return None
        ip, t, method, path, status, size, ref, agent = m.groups()
        return {"ip": ip, "time": t, "method": method or "-", "path": path or "-", "status": status, "class": status[0] + "xx",
                "bytes": size, "referer": ref or "-", "agent": agent or "-"}
    if shape == "syslog":
        m = SYSLOG.match(line)
        if not m: return None
        t, host, prog, pid, text = m.groups(); lv = LEVEL.search(text)
        return {"time": t, "host": host, "prog": prog, "pid": pid or "-", "level": lv.group(1).lower() if lv else "-", "text": text}
    try: d = json.loads(line)
    except ValueError: return None
    if not isinstance(d, dict): return None
    d = {str(k): (v if isinstance(v, str) else json.dumps(v)) for k, v in d.items()}
    for k in ("time", "timestamp", "ts", "@timestamp"):
        if k in d: d.setdefault("time", d[k]); break
    return d


def limit(text, name):
    """--since / --until value -> ("tod", "HH:MM:SS") or ("full", datetime)."""
    m = re.fullmatch(r"(\d\d?):(\d\d)(?::(\d\d))?", text.strip())
    if m: return "tod", "%02d:%s:%s" % (int(m.group(1)), m.group(2), m.group(3) or ("00" if name == "since" else "59"))
    t = when(text)
    if t is None: sys.exit("logstat: --%s wants HH:MM[:SS] or YYYY-MM-DD HH:MM[:SS], got %r" % (name, text))
    if name == "until" and re.fullmatch(r".*\d\d:\d\d", text.strip()) and not re.search(r"\d\d:\d\d:\d\d", text): t = t.replace(second=59)
    return "full", t


def main(argv):
    if not argv or argv[0] in ("-h", "--help"): print(__doc__.strip(), file=sys.stderr); return 2
    path, by, where, since, until, show, top, i = argv[0], [], [], None, None, 0, 20, 1
    while i < len(argv):
        a = argv[i]; val = argv[i + 1] if i + 1 < len(argv) else None
        if a in ("--by", "--where", "--since", "--until", "--show", "--top") and val is None: sys.exit("logstat: %s needs a value" % a)
        if a == "--by": by = [f.strip() for f in val.split(",") if f.strip()]
        elif a == "--where":
            m = re.fullmatch(r"(\w[\w.@-]*)(=|~)(.*)", val)
            if not m: sys.exit("logstat: --where wants FIELD=VALUE or FIELD~REGEX, got %r" % val)
            where.append((m.group(1), m.group(2), re.compile(m.group(3)) if m.group(2) == "~" else m.group(3)))
        elif a == "--since": since = limit(val, "since")
        elif a == "--until": until = limit(val, "until")
        elif a in ("--show", "--top") and val.isdigit(): show, top = (int(val), top) if a == "--show" else (show, int(val))
        else: sys.exit("logstat: unknown option %r (see --help)" % a)
        i += 2
    try: lines = open(path, errors="replace").read().splitlines()
    except OSError as e: sys.exit("logstat: %s" % e)
    sample = [l for l in lines if l.strip()][:20]
    score = {s: sum(parse(l, s) is not None for l in sample) for s in ("access", "syslog", "json")}
    shape = max(score, key=score.get)
    if not sample or not score[shape]: sys.exit("logstat: %s is not an access log, a syslog file or JSON lines; use awk on its fields" % path)
    read = bad = 0; bad_first, hits, counts, fields = [], [], Counter(), Counter()
    for no, l in enumerate(lines, 1):
        if not l.strip(): continue
        read += 1; rec = parse(l, shape)
        if rec is None:
            bad += 1; bad_first += [no] if len(bad_first) < 5 else []; continue
        t = when(rec.get("time", ""))
        if t: rec.update(minute=t.strftime("%H:%M"), hour=t.strftime("%H"), day=t.strftime("%Y-%m-%d"))
        fields.update(rec.keys())
        inside = True
        for kind_t, edge in ((since, 1), (until, -1)):
            if kind_t is None: continue
            if t is None: inside = False; break
            kind, lim = kind_t
            mine = t.strftime("%H:%M:%S") if kind == "tod" else (t.replace(year=lim.year) if t.year == 1900 else t)
            if (mine < lim) if edge == 1 else (mine > lim): inside = False
        if not inside: continue
        if all((rec.get(f, "") == v) if op == "=" else bool(v.search(rec.get(f, ""))) for f, op, v in where):
            hits.append((no, l, rec.get("time", "-")))
            if by: counts[" | ".join(rec.get(f, "-") for f in by)] += 1
    unknown = [f for f in by + [w[0] for w in where] if f not in fields]
    print("%s: %s log, %d lines read, %d not parsed%s" % (path, shape, read, bad, " (first at lines %s)" % ", ".join(map(str, bad_first)) if bad else ""))
    if unknown: print("unknown field: %s. Fields here: %s" % (", ".join(unknown), ", ".join(sorted(fields)))); return 2
    span = lambda v: "-" if v is None else v[1] if v[0] == "tod" else v[1].strftime("%Y-%m-%d %H:%M:%S")
    if since or until: print("window: %s to %s, both included" % (span(since), span(until)))
    if not hits: print("matched: 0 lines"); return 0
    print("matched: %d lines, first at line %d (%s), last at line %d (%s)" % (len(hits), hits[0][0], hits[0][2], hits[-1][0], hits[-1][2]))
    if not by and not show and not where and not since and not until: print("fields: " + ", ".join(sorted(fields)))
    for no, l, _ in hits[:show]: print("%6d: %s" % (no, l[:300]))
    if by:
        print("%7s  %s" % ("count", " | ".join(by)))
        order = sorted(counts.items()) if by[0] in ("minute", "hour", "day") else counts.most_common()
        for key, c in order[:top]: print("%7d  %s" % (c, key))
        if len(order) > top: print("        ... %d more values (--top N)" % (len(order) - top))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
