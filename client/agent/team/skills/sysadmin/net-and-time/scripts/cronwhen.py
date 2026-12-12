#!/usr/bin/env python3
"""cronwhen - list the next run times of a cron expression, so a schedule is checked and not guessed. Standard library only.

  cronwhen.py "15 6 * * 1-5" [--from "2026-03-06 12:00"] [-n 5] [--and]

Five fields: minute hour day-of-month month day-of-week (0 or 7 = Sunday; names like mon or jan are allowed).
Each field: * or a list (1,15), a range (1-5), a step (*/15, 8-18/2). Text after the fifth field is taken as the command
and ignored. @hourly, @daily, @weekly, @monthly and @yearly are understood.
The rule cron follows when BOTH day fields are restricted: the job runs when EITHER matches. --and shows instead the
times when both match, which is what a date test in the command gives you (the test itself is not evaluated here).
Times are in whatever zone the cron daemon uses; --from defaults to now and is itself not included.
"""
import sys
from datetime import datetime, timedelta

NAMES = [{}, {}, {}, dict(zip("jan feb mar apr may jun jul aug sep oct nov dec".split(), range(1, 13))),
         dict(zip("sun mon tue wed thu fri sat".split(), range(7)))]
RANGE = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]
LABEL = ["minute", "hour", "day-of-month", "month", "day-of-week"]
MACRO = {"@hourly": "0 * * * *", "@daily": "0 0 * * *", "@midnight": "0 0 * * *", "@weekly": "0 0 * * 0",
         "@monthly": "0 0 1 * *", "@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *"}
DAYS = "Mon Tue Wed Thu Fri Sat Sun".split()


def die(msg):
    print("cronwhen: " + msg, file=sys.stderr); sys.exit(2)


def field(text, i):
    lo, hi = RANGE[i]; out = set()
    def num(s):
        s = s.lower()
        if s in NAMES[i]: return NAMES[i][s]
        if not s.isdigit(): die("%s field: %r is not a number or a name" % (LABEL[i], s))
        return int(s)
    for part in text.split(","):
        span, _, step = part.partition("/")
        if step and (not step.isdigit() or int(step) < 1): die("%s field: bad step in %r" % (LABEL[i], part))
        if span == "*": a, b = lo, hi
        elif "-" in span: a, b = (num(x) for x in span.split("-", 1))
        else: a = num(span); b = hi if step else a
        if not (lo <= a <= hi and lo <= b <= hi and a <= b): die("%s field: %r is outside %d-%d" % (LABEL[i], part, lo, hi))
        out.update(range(a, b + 1, int(step or 1)))
    if i == 4 and 7 in out: out = (out - {7}) | {0}
    return out


def parse(expr):
    words = expr.split()
    if words and words[0].lower() in MACRO: words = MACRO[words[0].lower()].split() + words[1:]
    if len(words) < 5: die("need five fields (minute hour day-of-month month day-of-week), got %d" % len(words))
    sets = [field(w, i) for i, w in enumerate(words[:5])]
    return sets, not words[2].startswith("*"), not words[4].startswith("*"), " ".join(words[5:])


def runs(expr, start, n, both=False):
    (minutes, hours, doms, months, dows), dom_set, dow_set, _ = parse(expr)
    out, day, end = [], start.replace(hour=0, minute=0, second=0, microsecond=0), start + timedelta(days=366 * 12)
    while len(out) < n and day < end:
        dom_ok, dow_ok = day.day in doms, (day.weekday() + 1) % 7 in dows
        if dom_set and dow_set and not both: day_ok = dom_ok or dow_ok
        else: day_ok = dom_ok and dow_ok
        if day_ok and day.month in months:
            for h in sorted(hours):
                for m in sorted(minutes):
                    t = day.replace(hour=h, minute=m)
                    if t > start and len(out) < n: out.append(t)
        day += timedelta(days=1)
    return out


def main(argv):
    if not argv or argv[0] in ("-h", "--help"): print(__doc__.strip(), file=sys.stderr); return 2
    expr, start, n, both, i = argv[0], datetime.now().replace(second=0, microsecond=0), 5, False, 1
    while i < len(argv):
        a = argv[i]
        if a == "--and": both = True
        elif a == "--from" and i + 1 < len(argv):
            i += 1; text = argv[i].replace("T", " ")
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try: start = datetime.strptime(text, fmt); break
                except ValueError: pass
            else: die("--from wants YYYY-MM-DD HH:MM, got %r" % argv[i])
        elif a == "-n" and i + 1 < len(argv) and argv[i + 1].isdigit(): i += 1; n = int(argv[i])
        else: die("unknown option %r" % a)
        i += 1
    _, dom_set, dow_set, command = parse(expr)
    print("after %s (%s)%s" % (start.strftime("%Y-%m-%d %H:%M"), DAYS[start.weekday()], ", command not evaluated: " + command if command else ""))
    if dom_set and dow_set:
        print("note: day-of-month and day-of-week are both restricted: " +
              ("showing the days where BOTH match (--and); plain cron would run when EITHER matches" if both
               else "cron runs when EITHER matches. For both, keep one field, test the other in the command, and see --and"))
    found = runs(expr, start, n, both)
    for t in found: print("%s %s" % (DAYS[t.weekday()], t.strftime("%Y-%m-%d %H:%M")))
    if len(found) < n: print("only %d run times in the next 12 years" % len(found))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
