# Pi extensions

Small TypeScript files in `client/agent/extensions/`. Five add tools to Pi; five add no tool and instead change what Pi sends or accepts on a long job (see [Extensions without tools](#extensions-without-tools)). `client/install.sh` copies enabled extensions
into `~/.pi/agent/extensions` (pi-host) and `~/.pi/sandbox-agent/extensions` (pi):

```bash
PI_EXTENSIONS="check-page tasks notes memory playbook" ./client/install.sh     # choose; re-run to change
```

`check-page`, `tasks`, `connection-safety`, `lean-context`, `code-lookup` and `memory` are enabled by default. `lean-context` is enabled
because a live Pi session reached a 30k-token prompt and then repeatedly requested one output token; it reduces
retained old tool output and calls before they reach the model. Tool extensions add prompt text, while
`lean-context` changes which old conversation content Pi sends. The remaining extensions are opt-in. The earlier
measurements are in [benchmarks.md](benchmarks.md#does-the-harness-help-four-tests-on-the-35b):

- `memory` acted on 3 to 4 of 5 facts from earlier sessions in the earlier benchmark. Entries are saved when you ask Pi to remember a lasting fact.
- `notes` showed no consistent gain on a long reading task.
- `playbook` did not rescue the 9B, and gave the 35B about what `check-page` already does.

`lean-context` is installed in both ordinary Pi modes by default. The `developer` expert profile also enables it
when run through `pi-team`.

| Extension | Tools it adds | Added to every prompt | What it is for |
|---|---|---|---|
| `check-page` | `check_page` | about 410 tokens | The model opens a web page it built and gets script errors, missing files, what is on screen, and a screenshot |
| `notes` | `notes` | about 320 tokens, plus the notes themselves | A note the model keeps for the session, shown back to it before every step |
| `memory` | `remember`, `recall` | about 410 tokens, plus the memory list | Facts that carry over to later sessions, as dated plain files |
| `playbook` | `lesson_feedback`, `propose_lesson` | about 380 tokens, plus the lessons | A short list of lessons you approve, with counts of how often each was used and helped |
| `tasks` | `tasks`, `plan_mode`, `submit_plan` | about 780 tokens, plus the open list | A checklist the model makes and works through when you ask for steps, and a read-only planning mode that ends in a plan you approve (opt-in; `PI_TASKS_AUTO=1` for automatic) |

For scale: Pi's own prompt and four tools are about 1,500 tokens, and the model's window is 32,768.

## Extensions without tools

These five add nothing to the prompt. They are loaded by an expert profile (the `extensions:` line in its header),
not by `PI_EXTENSIONS`, and `pi-team` copies every extension into the sandbox so a profile can name any of them.
[long-builds.md](long-builds.md) has the measurements behind them, the diagrams and the settings.

| Extension | Hooks it uses | What it does |
|---|---|---|
| `small-writes` | `tool_call` | Refuses a write of more than 300 lines, and a rewrite of an existing file of 120 lines or more, and tells the model to split the code or use `edit`. Refuses a shell command (`rm`, `cat > file`) that would throw such a file away |
| `lean-context` | `tool_result`, `context` | Caps a long tool result when it arrives; keeps the most recent 16,000 characters of calls and results whole, replaces older results, file contents the model wrote and long inline scripts with one-line notes, and never sends old thinking back |
| `phase-effort` | `tool_result`, `before_provider_request` | Sets `reasoning_effort` and the reply limit by phase: medium while there is no plan file, low while building, medium while 3 of the last 5 runs of code failed. Each reply cut off while still thinking lowers all of these one step, down to `none`. Logs every request to `phase-effort.log` |
| `state-card` | `session_before_compact` | When the window fills, replaces Pi's written summary (which grew to 21,000 characters and took up to three minutes) with a fixed-size card built from the disk: the request, the plan file, the file list, the last steps |
| `steer` | `tool_result`, `context` | Adds one status line to each request: files the request names that are not on disk yet, commands run since the last file change, minutes used of the budget, and near the end a reminder to leave the program working |

The developer profile loads all five.
To try one on every profile without editing a profile: `TEAM_EXTENSIONS="lean-context phase-effort" pi-team run ...`.

## check-page

`check_page` runs `pagecheck` (`client/pagecheck`, also usable by hand):

```bash
pagecheck index.html                       # script errors, failed requests, what is on screen, a screenshot
pagecheck index.html --keys "w:3 ArrowUp:2" --start
pagecheck http://localhost:8000/
pagecheck index.html --offline             # refuse anything fetched from the internet
```

It starts headless Chromium, serves a file from a throwaway local web server (browsers refuse module scripts
on `file://`), and reports:

- script errors and console errors, with file and line
- requests that failed
- every canvas: its size, whether it is 2D or 3D, how much of it is on screen
- whether the picture is blank, whether it moves on its own, and what changed while keys were held
- the text on the page, and a screenshot (given to the model as an image if the model reads images)
- a note when the page loads files from the internet, since it will not work without a connection

It has no dependencies beyond Node 22 and a Chromium-family browser. The sandbox image carries Chromium, which
roughly doubles the image to 1.9 GB; `pi-host` uses the Chrome, Chromium, Edge or Brave installed on the Mac.

## tasks

Makes Pi work the way a coding assistant with a task list does, **when you ask for it**. Installed by default,
opt-in by default: the list starts when you ask for a checklist, steps or a plan (or `/plan`), never on its own.

Why opt-in: with the list automatic, 60 benchmark runs (security, sysadmin and accountant tasks, Qwen 3.6) passed
14/30 without and 18/30 with expert profiles, against 16/30 and 19/30 without the extension, while taking 40-60%
longer and 30-40% more tokens. 28% of all steps were updates to the list itself. `PI_TASKS_AUTO=1` brings the
automatic mode back (below).

- **A checklist when you want one.** Ask for a checklist, steps or a plan and the model first calls
  `tasks` with the goal and detailed steps, then marks each step done with what it ran or looked at to check it.
  The list sits above the input box (`☑ 2/7` in the footer) and is repeated to the model before every step, so
  it survives cleared tool output and summaries.
- **It does not stop half way.** If a run ends with steps still open, it is sent back to finish them, drop them
  with a reason, or ask you (twice at most per message). Ending with a question to you is never overridden.
- **Automatic mode (`PI_TASKS_AUTO=1`).** Any message that looks like a task with several parts gets a hidden
  reminder to make a list, the first change without one is refused once, and the model is told to go into
  planning mode for large or unclear work. (Qwen 3.6 ignored the instructions alone, hence the push.)
- **Talk while it works.** A message typed while it is working is answered first, then it carries on, changing
  the list if your message changes the work.
- **Planning mode.** `/plan`, `/plan <what to plan>`, `pi --plan`, or asking for "a plan" in a message (in
  automatic mode also the model calling `plan_mode` for large or unclear work). Edits and writes are blocked and bash runs only commands that
  read. The model explores, asks what only you can decide (at most 3 questions, each with options), names two
  approaches and picks one, then calls `submit_plan`: goal, findings, approach, 3 to 15 steps that each say how
  they will be checked, and risks. A plan with a step that has no check is sent back. You choose **Approve and
  start**, **Approve with a note**, **Change the plan** or **Cancel**; approved steps become the task list. Plans
  are kept in `~/.pi/agent/plans/`. Without a screen (`team run --json`) a plan the model chose to make is
  approved as submitted; one you asked for is shown and waits for your "go".
- `/tasks` shows the list.

`TEAM_EXTENSIONS="tasks"` turns an extension on for every profile in `team run` and the benchmarks, plain
included. A profile that names its tools now also gets the tools of its extensions (before this, the developer
profile's `check_page` was hidden by its own tool list).

## notes

The context proxy removes old tool output and Pi summarises long sessions. Both lose things the model read or
was told early. `notes` is a file outside the conversation: `<agent folder>/notes/<session id>.md`, at most
6,000 characters. The model appends to it or rewrites it, and the extension adds it to the end of every
request. Adding at the end matters: the server re-reads a prompt from the first changed token, so anything
that changes must come last.

`/notes` in Pi shows the current note.

## memory

One fact per file in `<agent folder>/memory/`, for example `2026-12-11-staging-server.md`:

```
---
date: 2026-12-11
scope: /Users/you/project
title: Staging server
---
The staging server is called heron.
```

- `remember` writes a file. Scope is the project folder by default, or `global`.
- `recall` searches by words across this project's memories and the global ones.
- When a session starts, the list of what is stored (date, title, first line) goes into the system prompt, and
  stays fixed for that session so the prompt cache holds.
- Nothing in the extension edits or deletes a memory. `pi-memory-consolidate` asks the model to look for
  duplicates, contradictions and one-off remarks and writes proposals to `memory/proposals/`; you apply or
  reject them one at a time, and applied originals move to `memory/archive/`.

```bash
pi-memory-consolidate                 # write proposals; changes nothing
pi-memory-consolidate show
pi-memory-consolidate apply 2
pi-memory-consolidate --if-idle       # for a nightly job: skips if a Pi session is running
```

To have proposals written every night at 03:30, install with `PI_MEMORY_NIGHTLY=1 ./client/install.sh`
(`PI_MEMORY_NIGHTLY=0` switches it off). The job covers both settings folders, skips a night when a Pi session
is running or fewer than two memories are stored, and logs to `~/Library/Logs/local-llm-memory-consolidate.log`.
It never applies anything: read the proposals with `pi-memory-consolidate show`. In the test the tool found
every planted duplicate, contradiction and one-off in two rounds of three and returned nothing in the third.

`pi` and `pi-host` keep separate memories, because the sandbox must not see what was learned in other folders.
There is no vector store and no graph: the files are meant to be read and edited by hand.

## playbook

`<agent folder>/playbook.md` holds lessons, one line each:

```
- [L1] (used 4, helped 3) three.js ships only as ES modules: load it with <script type="module"> ...
```

The model sees the list at the start of a session. It can report that a lesson applied and whether it helped,
which moves the two counters and nothing else, and it can propose a lesson, which goes to
`playbook-proposals.md`. Only you change the playbook, one item at a time:

```bash
pi-playbook                        # show the playbook and what is waiting
pi-playbook approve 1              # or: approve 1 "reworded text"
pi-playbook reject 1
pi-playbook add "A lesson of your own."
pi-playbook retire L3              # kept in playbook-retired.md with its counts
```

Both commands act on `~/.pi/sandbox-agent` by default; add `--agent ~/.pi/agent` for pi-host.

## Testing the plumbing

`bench/extensions/test.py` runs Pi against a stand-in model that plays a fixed script, and checks that each
tool is offered and writes its file, that notes arrive at the end of the next request with the rest of the
prompt unchanged, that a new session sees the memory list, and that a proposed lesson waits instead of
joining the playbook. It needs no GPU and takes about ten seconds.
