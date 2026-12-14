---
name: net-and-time
description: Work out subnets and cron schedules by computing them - network and broadcast address, host counts, whether an address is inside, a subnet plan without overlaps, and the next run times of a crontab line. Use for any CIDR or IP addressing question and whenever a crontab line is written or read.
---

# Subnets and schedules: compute, then compare with the words

Addresses

1. Facts about one network: `python3 scripts/netcalc.py info 10.8.4.0/22` prints the network, mask, first and last host, broadcast address and the number of usable hosts.
2. Size: a subnet for N hosts needs N + 2 addresses (network and broadcast). `python3 scripts/netcalc.py fit 200` prints the prefix that is large enough.
3. Membership: `python3 scripts/netcalc.py contains 192.0.2.32/27 192.0.2.70` prints yes or no with the range.
4. A plan: `python3 scripts/netcalc.py plan 10.8.4.0/22 office=200 lab=90 wifi=50` places the largest subnet first, each on its own boundary, and exits 1 if they do not fit. Equal parts: `netcalc.py split 10.8.4.0/22 24`.
5. Check every plan before you hand it over, also one the script made: `python3 scripts/netcalc.py check 10.8.4.0/22 SUBNET SUBNET ...`. Required: `0 problems` (each is a proper network inside the parent, none overlap), and the usable count of each is at least the hosts asked for.

Schedules

6. A crontab line is `minute hour day-of-month month day-of-week command`. Write it, then list its run times from a moment you choose:
   `python3 scripts/cronwhen.py "0,30 9-16 * * 1-5" --from "2026-03-06 16:10" -n 6`
   Each time is printed with its weekday. Compare with the requirement in words at the edges: the first and last run of a day, a weekend, a month end.
7. Known traps, each visible in the cronwhen output:
   - An hour range runs through its last hour: `0,30 9-16` ends at 16:30, `*/10 9-16` at 16:50.
   - Day-of-month and day-of-week both set means EITHER: `0 9 8-14 * 2` runs on days 8 to 14 and on every Tuesday.
   - For "second Tuesday" keep one field and test the other in the command: `0 9 8-14 * * [ "$(date +\%u)" -eq 2 ] && /path/job` (`%u` is 1 for Monday to 7 for Sunday). Preview it with `cronwhen.py "0 9 8-14 * 2" --and`.
   - `%` in a crontab command must be written `\%`; a bare `%` ends the command.
   - A user crontab has no user field; `/etc/crontab` and `/etc/cron.d` files have one before the command.
8. Run the command part once by hand (with `\%` turned back into `%`) and read its exit status. For a date test, try both outcomes: `[ "$(date -d 2026-03-10 +%u)" -eq 2 ] && echo runs`.
9. State next to the line: the time zone the cron daemon runs in (`date +%Z`, or `CRON_TZ=`), and what happens when a run is still going at the next start: `flock -n /tmp/job.lock /path/job` skips that run.

There is no cron daemon in the sandbox: the cronwhen listing and the hand run of step 8 are the proof.
