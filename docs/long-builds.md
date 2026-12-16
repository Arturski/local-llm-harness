# Long builds on a small window

A local model with a 32,768-token window can write a correct 200-line module. Asked to build a whole program over
an hour or more, the same model fails in a way that has little to do with how well it codes. This page describes
that failure as measured, the six parts of the harness that deal with it, and how to check that they are working.
The interactive version is the "A long build" tab of [request-flow.html](request-flow.html).

## What goes wrong

The test: one detailed brief for a 2D physics sandbox (engine, command-line runner, browser app, tests), given to
three models through `pi-team run -p developer`, three hours each, scored by 26 hidden tests that drive the build's
own command-line runner. No model delivered a program that could be tried.

| Measured | qwen3.6:35b | inkling-2-mini | qwen4:35b-a3b |
|---|---|---|---|
| Time used | 180 min | 180 min | 58 min (stopped) |
| Share of generated text that was thinking | 45% | 89% | 54% |
| Replies cut off at the length limit while still thinking | 1 | 9 | 0 |
| Times the window filled and was summarised | 46 | 8 | 9 |
| First three calls after a summary that only re-read files | 42 of 136 | 17 of 22 | 19 of 27 |
| One-off inline scripts, against runs of a test file | 114 against 25 | 16 against 0 | 8 against 0 |
| Plan file updated after it was written | never | never | twice |
| Command-line runner existed | at the end, wrong format | never | not yet |
| Hidden tests passed | 1 of 25 | 0 | 0 |

The three runs share one loop:

```mermaid
flowchart LR
    A[Write or read<br/>a large file] --> B[Window fills with<br/>old output and old writes]
    B --> C[Pi summarises<br/>the conversation]
    C --> D[Model re-reads the plan<br/>and its own files]
    D --> E[Thinks again about<br/>a decision already made]
    E --> A
    E -. reply hits the length limit<br/>while still thinking .-> F[Session ends,<br/>restart from the files]
    F --> D
```

Four things feed it:

1. **The window is spent on the past.** A whole-file read is about 2,000 characters and a 300-line write about
   3,500 tokens, and both are resent on every later step. In the qwen3.6 run the model's own writes (208,000
   characters) were larger than everything it read (184,000). The proxy on the server already clears old tool
   *results* ([architecture.md](architecture.md#what-the-proxy-does-to-a-request)); nothing cleared what the model
   itself had written.
2. **Thinking is not free and not controlled.** Half or more of all output was thinking. On inkling, nine replies
   used the whole 16,384-token limit on thinking alone, about twelve minutes each at 23 tokens a second. Pi's
   `off` level sends no reasoning field at all, and Ollama then applies the model's own default, which is `high`
   for inkling and for qwen4. So "off" was never off.
3. **Nothing ran end to end until late.** Each model went deep on the engine first. With no runner there was
   nothing to test from outside, so checks were inline scripts that were thrown away, and a bug could absorb an
   hour (qwen3.6 spent about 90 minutes on one joint).
4. **The harness stopped the wrong things.** The loop detector counted the fourth run of the same test command
   as a loop even though files had changed in between, and a reply cut off for length ended the session.

## The six parts

```mermaid
sequenceDiagram
    participant T as pi-team run
    participant P as Pi (one session)
    participant X as Extensions
    participant S as ctx-proxy and model
    T->>P: brief, developer profile, extensions
    loop every step
        P->>X: context (the conversation about to be sent)
        X-->>P: lean-context: old output, old writes and old thinking replaced by notes
        X-->>P: steer: one status line (missing files, stuck, clock)
        P->>X: before_provider_request (the request body)
        X-->>P: phase-effort: reasoning_effort and reply limit for this phase
        P->>S: POST /v1/chat/completions
        S-->>P: reply with a tool call
        P->>X: tool_call
        X-->>P: small-writes: refuse a write over 300 lines or a rewrite
        P->>P: run the tool
        P->>X: tool_result
        X-->>P: lean-context: cap long output, phase-effort: count failures
        opt the window is full
            P->>X: session_before_compact
            X-->>P: state-card: a card built from the disk, in place of a written summary
        end
    end
    P-->>T: stopped (done, cut off, or looping)
    T->>P: cut off for length: new session from the files (--resume)
```

### 1. `small-writes`: one write cannot fill the window

`client/agent/extensions/small-writes.ts`, on for the developer profile. It refuses a `write` of more than 300
lines, and a `write` that replaces an existing file of 120 lines or more with another large one. The refusal says
what to do instead: split into modules, change files with `edit`. The first attempt at the physics build ended
after ten minutes because the model wrote one 25 KB engine file three times.

The same rule covers the shell. A model that is refused a rewrite can delete the file with `rm`, or overwrite it
with `cat > file`, and start the module again from nothing; one model did this twice in 90 minutes. A shell command
that would delete or overwrite a source file of 120 lines or more is refused. Appending with `>>` is allowed.

Settings: `SMALL_WRITES_LINES` (300), `SMALL_WRITES_REWRITE` (120).

### 2. `lean-context`: the window is for the work in hand

`client/agent/extensions/lean-context.ts`. Two rules, applied inside Pi before the request leaves:

- **A new tool result is capped.** `bash` output over 3,500 characters and `read` output over 7,000 keep their
  head and tail, with a note on how to get the rest (a line range, grep, or a file).
- **Only recent work stays whole.** The most recent 16,000 characters of calls and results are sent as they are.
  Older ones are slimmed: a result becomes one line naming the call, a `write` keeps its path but not its content
  ("file content, now on disk: 212 lines"), a long inline script keeps its first 200 characters. Failed calls are
  kept, because the model needs to see what did not work.
- **Old thinking is never sent back.** The reasoning in an earlier reply has done its job once the reply is made.

The limit is a size, not a count. The first version kept the last 8 results; eleven writes of 150 to 250 lines
filled the window before anything was old enough to clear, and one planning reply left 19,000 characters of
thinking in every later request.

The boundary between "old" and "recent" moves eight messages at a time, not on every step. The server reuses its
prompt cache only while the earlier text is byte-identical, so a boundary that moved every step would force a full
re-read every step ([measured](benchmarks.md#does-the-server-re-read-the-conversation-on-every-turn)).

This works with the proxy, not instead of it. The proxy clears old *results* on the server for every client. This
extension also clears the model's own old *calls* and thinking, which the proxy leaves alone, and because it runs
inside Pi, Pi's own count of the window drops too, so its summarising starts later.

Settings: `LEAN_RECENT` (16000), `LEAN_STEP` (8), `LEAN_BASH` (3500), `LEAN_READ` (7000).

### 3. `phase-effort`: think when planning, act when building

`client/agent/extensions/phase-effort.ts`. Before each request it decides which phase the job is in and sets two
fields in the request body: `reasoning_effort` and the reply limit.

```mermaid
stateDiagram-v2
    [*] --> Plan
    Plan --> Build: a plan file exists (PLAN.md or CHECKLIST.md)
    Build --> Debug: 3 of the last 5 runs of code failed
    Debug --> Build: runs pass again
    note right of Plan: effort medium, reply limit 8,192 tokens
    note right of Build: effort low, reply limit 6,144 tokens
    note right of Debug: effort medium, reply limit 8,192 tokens
```

It always sends an explicit `reasoning_effort`, so the model's default never applies by accident. The reply limit
bounds the cost of a reply that runs away: at 23 tokens a second 6,144 tokens is under five minutes, where the old
16,384 was twelve. A lower reply limit also leaves more of the window for the conversation, because the server
reserves the reply's space.

**Fallback for models that ignore the setting.** Some models keep thinking at `low` until the reply is cut off.
Inkling 2 Mini did this nine times in a row: about 21,000 characters of thinking, no file. Asked directly, the same
model obeys `none` (thinking off) and writes the file. So `pi-team run` counts every reply that was cut off while
still thinking in `phase-effort-state.json`, and each one lowers all three phases one step for the rest of the job:
medium, then low, then none. A model that behaves never triggers it.

A reply can also be cut off while writing, not thinking: the model puts a whole file in one write call and the call
is longer than the reply limit, so nothing is saved. `pi-team run` tells the two apart. After a cut-off write, the
restart message says what happened and asks for a first part of at most 150 lines (80 after a second time), extended
with edits.

Settings are in `phase-effort.json` next to the extension:

```json
{"plan": "medium", "build": "low", "debug": "medium",
 "planCap": 8192, "buildCap": 6144, "debugCap": 8192, "fails": 3, "window": 5,
 "planFiles": ["PLAN.md", "CHECKLIST.md"]}
```

Two details came from the test runs. Plan effort is `medium`: at `high`, the first reply of one run was 8,192
tokens of thinking and no plan. And only runs of code count towards the debug phase: looking at files with `sed`
or `grep` between two failing test runs used to reset the count, so the debug phase never started.

The values a model accepts are listed by `ollama show MODEL` under Capabilities. `none` switches thinking off
where the model allows it; inkling's model card says its lowest level still thinks a little, which is why the reply
limit matters as well.

### 4. `state-card`: a full window costs nothing and loses nothing

`client/agent/extensions/state-card.ts`. When the window fills, Pi asks the model to write a summary of the
conversation, and each summary builds on the one before. In a one-hour build that summary grew from 4,000 to
21,000 characters and took up to three minutes to write. By mid-run the window was 80% full straight after a
summary, the next one came three steps later, and about 23 of the 60 minutes went to writing summaries.

The extension answers Pi's `session_before_compact` event itself, with no model call. The card has a fixed size
and holds:

- the original request, word for word;
- the plan file as it is on disk;
- the files, most recently changed first, with line counts;
- the model's last eight tool calls and last three remarks;
- one instruction: carry on, and open a file only when about to change it.

Settings: `STATE_CARD_PLAN` (3000 characters of the plan), `STATE_CARD_FILES` (40).

### 5. `steer`: facts the model cannot see for itself

`client/agent/extensions/steer.ts`. The profile says "thin version first" and "leave a bug after three attempts".
A small model follows that at the start and forgets it: with identical settings one run wrote its command-line
runner at minute 15, and another never wrote it and spent 40 minutes on one bug with inline scripts. The model
also has no clock.

The extension adds one line to the last message of each request. Each part is shown only while it is true:

- **Missing files.** Files the request names in backticks that are not on disk yet.
- **Stuck.** The number of commands since a file was last written or edited, from 8 upward.
- **Clock.** Minutes used of the budget, which `pi-team run` writes next to the extension as `steer.json`.
  In the last eighth of the time (at least five minutes) it adds: stop adding or restructuring, run the program,
  fix only what stops it from running, leave it working. One run was stopped by the clock minutes after an edit
  left a syntax error in one module, and scored 1 of 25 for it.

```
[Status from the harness] Not on disk yet: index.html, README.md. Make the smallest working version of each
before improving anything else. 9 commands since you last changed a file. Make the change now, or write this bug
in the plan as open and go on with the next part. 22 of 60 minutes used.
```

The line is added to the outgoing copy only. It is not stored in the session, so it does not pile up, and the
earlier text stays identical for the server's prompt cache.

Setting: `STEER_STUCK` (8).

### 6. `pi-team run`: restart from the files, and a loop rule that knows about progress

Two changes in `client/team`:

- **`--resume N`.** When a reply is cut off for length the session is over. With `--resume`, `pi-team` starts a
  new session in the same folder, up to N times within the same time and step budget, with a short note: read
  the plan, see what exists, carry on. The files are the state.
- **Waiting for the server.** If the model server cannot be reached (a dropped tunnel, a restart), the run waits a
  minute at a time, up to twenty times, before it uses a resume. Without this a three-minute network drop used all
  eight resumes in two minutes and ended a run that was going well.
- **The loop rule.** A run is stopped when the same call is made three times in a row, or four times with no
  file written or edited in between. Running the tests again after a change is progress and no longer counts.

### The developer profile

Three lines in `client/agent/team/agents/developer.md` address the order of work:

- build the thinnest version that runs end to end through every fixed interface first, then improve one part at
  a time;
- keep checks in a test file that one command runs, not in one-off inline scripts;
- tick the plan when a part works, and after three failed attempts at one bug write it down as open and move on.

## Checking that it works

| Question | Where to look |
|---|---|
| Did the effort setting reach the model? | `phase-effort.log` next to the extension: one line per request with phase, effort and reply limit. Compare the thinking share of the run with a run without the extension. |
| Is the window still churning? | `compactions` in the `--json` result of `pi-team run`, or `compaction_end` lines in the `--events` file. |
| Is the model re-reading? | The first calls after each `compaction_end` in the events file. |
| Did a reply run away? | `stopReason: "length"` on a `turn_end` whose content is only thinking. |
| Was a run cut off and resumed? | `resumes` in the `--json` result. |

`physics/metrics.py` in the benchmark folder prints these for one or more runs side by side.

## Results

One job: build a 2D physics sandbox (engine, command-line runner, browser app, tests, README) from a written
brief, scored by 25 hidden tests against the runner. A run with no runner counts 26 tests, all failed. Server: one
12 GB RTX 4080 laptop GPU, 32k window. Single runs.

**qwen4:35b-a3b, 60 minutes.** Runs 1 to 5 added the parts one at a time; runs 5 to 7 use the final settings.

| Run | What was new | Hidden tests | Steps | Compactions | Thinking, share of output | Required files |
|---|---|---|---|---|---|---|
| Before | old harness | 0 of 26 | 57 | 9 | 54% | 1 of 5 |
| 1 | `lean-context` by count, `phase-effort` (cut at 33 min by a dropped tunnel) | 16 of 25 | 36 | 5 | 35% | 3 of 5 |
| 2 | own writes trimmed | 0 of 26 | 52 | 11 | 66% | 2 of 5 |
| 3 | `state-card` | 20 of 25 | 112 | 13 | 50% | 3 of 5 |
| 4 | `lean-context` by size, `steer`, plan effort medium | 13 of 25 | 173 | 2 | 33% | 5 of 5 |
| 5 | debug phase on 3 of 5 failed runs | 16 of 25 | 132 | 2 | 56% | 5 of 5 |
| 6 | thinking fallback, shell guard | 1 of 25 | 118 | 6 | 24% | 5 of 5 |
| 7 | end-of-time line | 13 of 25 | 154 | 3 | 23% | 5 of 5 |

Run 6 had a runner at minute 3 and was stopped by the clock just after an edit left a syntax error, so the runner
printed nothing. Run 7 saw the end-of-time line four times and stopped by itself at 56 minutes with a working build.

**inkling-2-mini:nodraft, 90 minutes**, final settings of the day, as a second model.

| Run | What was new | Hidden tests | Steps | Replies cut off | Thinking, share of output | Lines of code |
|---|---|---|---|---|---|---|
| Before (180 min) | old harness | 0 of 26 | 83 | 9 | 90% | 246 |
| 1 | settings tuned on qwen4 | 0 of 26 | 18 | 9 | 98% | 0 |
| 2 | thinking lowered after a cut-off | 0 of 26 | 22 | 9 | 90% | 0 |
| 3 | smaller parts after a cut-off write | 0 of 26 | 94 | 4 | 25% | 435 |
| 4 | shell guard | 19 of 25 | 87 | 6 | 36% | 720 |

What the numbers support: with the old harness neither model produced a runner. With the six parts, six of seven
qwen4 runs and the last inkling run did, and five of the last seven runs scored between 13 and 20 of 25. The spread
between runs with the same settings (16, 1, 13) is larger than the effect of any single late change, so the scores
do not rank those changes. What still fails in every run is the hard physics: joints, springs and bounce.

## What is not solved

- These are single runs. One long task per run means only large differences are meaningful.
- Nothing keeps a last working copy. The end-of-time line asks the model to leave the program running; a build
  broken at the moment the clock stops still scores as broken.
- A model that needed both fallbacks (inkling) spends its first 10 to 15 minutes on replies that are cut off before
  the harness has adapted. The settings are not remembered per model between jobs.
- The phase rule is simple: a plan file exists or it does not. A job with no plan file stays in the plan phase.
- Nothing detects a bug that survives many edits with changing files, and nothing forces the thin end-to-end
  version; the profile only asks for it. Both are described in
  [research/thinking-control.md](research/thinking-control.md) with the evidence for each.

## Found by the challenge suite (December 2026)

Four more jobs of other kinds (an interpreter, an HTTP service, an existing codebase with tickets, a data pipeline) found three gaps the physics build never hit. Each fix is in the decision log with its numbers.

- **The agent killed by its own model.** A brief that says how to start the server (`node server.js`) was on Pi's command line, so the model's `pkill -f "node server.js"` killed the agent. The prompt now goes in on standard input, and an agent that dies is restarted. HTTP service: 14 to 27 of 28.
- **Re-reading in circles.** Old tool output is hidden to keep the window small. On a 1,500-line codebase a reasoning model read the same four files 18 times and never edited. A file's third and sixth unchanged read now asks for notes in `NOTES.md`, which is never hidden or cut down. Inkling: 6 to 15 of 28.
- **A whole-file write that never fits.** Ollama sends a tool call only once it is complete, so a write cut off by the reply limit arrives as an empty reply and nothing can be rescued. The model tried the same write 8 times. Each such cut-off now doubles the build reply length, up to 16,384 tokens. Inkling interpreter: 0 to 20 of 28.
- **A request cut in half by the state card.** The card promised the request "word for word" but kept 7,000 characters; every brief in the suite is 9,000 to 12,400. After a compaction a model found "tickets #9-#13 truncated", could not find them on disk (the prompt goes in on standard input) and planned them out: 10 of 28 tests. The card now keeps 16,000 characters and the request is written to `REQUEST.md`, which is never hidden. Found by classifying every lost test of 17 runs, not by reading scores.
- **Reading instead of editing, and losing track of its own fixes.** After the notes rule, a reasoning model still read for 40 of 60 minutes before its first edit, and after a compaction re-applied fixes it had already made. Writing `NOTES.md` reset the "commands since you last changed a file" count, so that line never fired. `steer` now judges change from the disk (a `sed -i` counts, a notes file does not) and says "no code has been changed yet" after 20% of the time; the state card lists every file changed since the start with lines added and removed.
