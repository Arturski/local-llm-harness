# Decision log: long builds

One line per decision. Test: the physics-sandbox brief, 60 minutes, scored by 25 hidden tests
([long-builds.md](long-builds.md)). Runs are single, so only large differences count.

| # | Run | Evidence | Decision |
|---|---|---|---|
| 1 | v2 (three models, old harness) | 0 to 1 hidden tests; 45-89% of output was thinking; up to 46 compactions | Add `small-writes`, `lean-context`, `phase-effort`, `--resume`, new loop rule, three profile lines |
| 2 | f1 qwen4 | 16 of 25 in 33 min; then a 3-minute tunnel drop used all 8 resumes | Runner waits for the server before spending a resume |
| 3 | f1 | Window still filled to 28k before each compaction: the model's own writes were not slimmed | `lean-context` also slims old writes, scripts and thinking |
| 4 | f2 qwen4 | 0 of 26; Pi's summary grew 4k to 21k characters, 23 of 60 min spent writing summaries | Add `state-card`: fixed-size card from disk, no model call |
| 5 | f2 | Runner never written; 40 min of inline scripts on one bug | Add `steer`: status line with missing files, commands since last change, minutes used |
| 6 | f3 qwen4 | First reply at plan effort high: 8,192 tokens of thinking, no plan | Plan effort `medium`, plan reply limit 8,192 |
| 7 | f3 | State card took 0 s, but the window was still 19k tokens after it: trimming by count (8 results) never triggered on 11 large writes, and old thinking was resent | `lean-context` trims by size (16,000 recent characters kept whole) and never resends old thinking |
| 8 | f3 result | 20 of 25, 113 steps in 60 min (f2: 47 steps). Still 13 compactions, one file re-read 25 times, no browser app | Keep `state-card`; f4 tests size-based trimming and `steer` together |
| 9 | f4 qwen4 | 13 of 25, but the process is healthy: 2 compactions, 173 steps, every required file exists, 16 test runs. Debug effort never triggered: file looks between failing runs reset the count | Debug phase holds while 3 of the last 5 code runs failed; looks do not count |
| 10 | f5 qwen4 | 16 of 25 with the final settings: all five files, 2 compactions, 16 test runs. Tuned runs with a runner: 16, 20, 13, 16 | Settings kept; test a second model |
| 11 | g1 inkling | 0 of 26: 98% thinking, 9 replies cut off at `low` with about 21,000 characters of thinking and no file. Direct test: `low` and `think:false` are not obeyed reliably, `none` is | Each reply cut off while thinking lowers every phase one step (medium, low, none) for the rest of the job |
| 12 | g2 inkling | 0 of 26 again. The fallback worked (thinking off after 2 cut-offs), but then 7 replies were cut off with nothing in them: one whole file in a single write, longer than the 6,144-token reply limit, so nothing was saved | After a reply cut off while writing, the restart message says so and asks for a first part of at most 150 lines (80 the next time), extended with edits |
| 13 | g3 inkling | 0 of 26 after 90 min, but the process changed: 94 steps (22 before), thinking 25% of output (90%), 435 lines of engine. It built files with `cat >>` in the shell, and twice ran `rm -f engine.js` and started over; no runner | `small-writes` also refuses shell commands that delete or overwrite a source file of 120 lines or more |
| 14 | g4 inkling | 19 of 25 in 90 min (0 in the three runs before): all five files, 13 test runs, thinking 36% of output | Second model confirmed; keep both fallbacks and the shell guard |
| 15 | f6 qwen4 | 1 of 25: runner and browser app existed at minute 3, but the clock stopped the run minutes after an edit left a syntax error in one module | `steer` adds a line in the last eighth of the time: stop adding, run the program, leave it working |
| 16 | f7 qwen4 | 13 of 25; saw the end-of-time line 4 times and stopped itself at 56 min with a working build | Stop tuning: same settings give 16, 1, 13, so single runs cannot rank further changes. Open: last working copy, per-model memory of the fallbacks |
| 17 | suite r1, HTTP service, qwen4 | 14 of 28, ended at 30 of 45 min with exit 143: the brief was on Pi's command line, it mentions `node server.js`, and the model's `pkill -f "node server.js"` killed the agent | The prompt goes to Pi on standard input; an agent that dies without a reason is restarted from the files |
