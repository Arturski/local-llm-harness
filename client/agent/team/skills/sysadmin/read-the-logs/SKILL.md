---
name: read-the-logs
description: Find out from log files what happened and when, by narrowing to a time window, counting lines by field and separating the first error from its consequences. Use for any question about an outage, errors, slow requests or who did what, answered from access logs, syslog files or JSON logs.
---

# Read the logs: window, counts, first error

1. Size it up: `wc -l FILE; head -3 FILE; tail -3 FILE`. Note the shape of a line, the first and last time, and the time zone the times are written in.
2. Run `python3 scripts/logstat.py FILE`. It names the shape (access, syslog or json), the fields, and how many lines it could not parse. If lines were not parsed, look at them (`sed -n '120p' FILE`) before trusting any count.
3. Find when it happened. Count per hour, then per minute, for the lines that matter:
   `python3 scripts/logstat.py FILE --where class=5xx --by hour`
   `python3 scripts/logstat.py FILE --where class=5xx --since 14:00 --until 14:59 --by minute`
   The window is where the count jumps. `--since` and `--until` are both included; say so when you report a window.
4. Count by key inside the window, one key at a time: `--by status`, `--by ip`, `--by path`, `--by prog`. Two keys together: `--by ip,status`.
5. Match the field, never the whole line. `grep 503` also finds a response size of 503 bytes and a URL `/products/503`. For a shape logstat does not know, use awk on the field and count the same way:
   `awk '$9 ~ /^5/ {n[$1]++} END {for (k in n) print n[k], k}' access.log | sort -rn | head`
6. Find the first error: `python3 scripts/logstat.py FILE --where class=5xx --show 3` prints the earliest matching lines with their line numbers. Read the 20 lines before the first one (`sed -n '480,500p' FILE`). The earliest error is the candidate cause; what follows it (timeouts, 502 from a proxy, retries by one client) is usually consequence.
7. Check the story against three counts: before the window, inside it, after it. If the "cause" also appears at the same rate outside the window, it is not the cause.
8. Check the edges of every count you report: is a line at exactly the start time in, and one at exactly the end time? Run the count once more with the edge moved by one second and see that it changes as expected.
9. Write the answer with its evidence: the command, the count it printed, and one to three log lines quoted with their line numbers. Copy timestamps and addresses from the log; do not retype them from memory.

The busiest client is not the client with the most errors; count each separately. If the log cannot show the cause (it records what failed, not why), say which other log would.
