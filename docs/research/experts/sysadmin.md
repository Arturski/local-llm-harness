# Sysadmin profile: evidence note

Date: 2026-12-13. Labels: **[paper]** study with an evaluation (abstract read, unless stated), **[docs]** official documentation or a primary incident report, **[inference]** my own conclusion, not tested yet on this model.

## What is known

- **Terminal work is far from solved, least of all for small models.** On Terminal-Bench 2.0 (89 tasks, judged by the container's final state) the best agent resolved 63%, the best open-weight model 35.7% and a 20B open model about 3%. Depending on the model, 9% to 27% of commands failed, most often because a program was not installed or not on the PATH (24.1% of failures). Its failure categories include stopping too early and no or weak verification ([Merrill et al. 2026](https://arxiv.org/abs/2601.11868)) **[paper]**, results sections read.
- **Diagnosing incidents is harder still.** On ITBench, agents resolved 13.8% of the site-reliability scenarios ([ITBench, 2025](https://arxiv.org/abs/2502.05352)) **[paper]**.
- **A shell command is judged by running it**: comparing two commands took execution plus a judge ([Westenfelder et al. 2025](https://arxiv.org/abs/2502.06858)) **[paper]**.
- **The classic shell faults are quoting faults.** ShellCheck's SC2086 flags the unquoted expansion, which is split into words and expanded as a glob ([SC2086](https://www.shellcheck.net/wiki/SC2086)). The Bash pitfalls list opens with looping over `ls` output, unquoted `cp $file $target` and names with a leading dash, and also has `cd` without a check ([BashPitfalls](https://mywiki.wooledge.org/BashPitfalls)) **[docs]**.
- **Clean-up scripts destroy data through an empty variable or a wrong target.** Steam's launcher ran `rm -rf "$STEAMROOT/"*` with the variable empty and deleted a user's files ([issue 3671, 2015](https://github.com/ValveSoftware/steam-for-linux/issues/3671)). At GitLab a data directory was removed on the primary instead of the secondary, about 300 GB; the dumps had been failing unnoticed and six hours of data were lost ([postmortem, 2017](https://about.gitlab.com/blog/2017/02/10/postmortem-of-database-outage-of-january-31/)) **[docs]**.
- **Cron facts.** When day-of-month and day-of-week are both restricted the job runs when either matches, and an unescaped `%` ends the command ([crontab(5)](https://man7.org/linux/man-pages/man5/crontab.5.html)) **[docs]**. The task set's evaluator implements both.
- **Short, focused skills help; long or self-written ones do not** ([SkillsBench, 2026](https://arxiv.org/abs/2602.12670)); search summary only.

## How the profile follows

- **Quote everything, `find -print0`, `rm --`, never parse `ls`; `shcheck.py`**: the documented fault list, checked mechanically because shellcheck is not in the sandbox. **[inference]** that a 35B model repeats these habits from the scripts it was trained on.
- **Refuse an empty or `/` target; dry run before any `rm` or `chmod -R`; stay inside the named folder; no symlinks followed**: the Steam and GitLab cases.
- **Look first (what exists, how big, whose)**: GitLab's wrong-host deletion. **[inference]** that listing first prevents the wrong-folder equivalent.
- **Awkward test tree, second run, failure cases**: answers "no or weak verification". **[inference]** that such names are the cheapest test for quoting faults.
- **The profile names what is missing (systemd, cron daemon, shellcheck) and gives stand-ins**: missing programs were the commonest command failure.
- **Backup task: the script must check its own archive**: GitLab's silent backup failures.
- **Logs: window, counts by field, first error**: standard practice; **[inference]**, the benchmarks above do not isolate it.
- **`cronwhen.py` and `netcalc.py`**: schedules and subnets are computed, then compared with the words. That models get this arithmetic wrong unaided is **[inference]**; I did not search for a study.

## Not known

No measurement yet of this profile on the local model. Six tasks, so one task is 17 points. `shcheck.py` is a heuristic and can miss or misreport. Only GNU tools on Debian are covered. Service configuration, named in the profile's brief, has no task and no rule yet.
