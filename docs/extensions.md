# Pi extensions

Four small TypeScript files in `client/agent/extensions/` add tools to Pi. `client/install.sh` copies the ones
you choose into `~/.pi/agent/extensions` (pi-host) and `~/.pi/sandbox-agent/extensions` (pi):

```bash
PI_EXTENSIONS="check-page notes memory playbook" ./client/install.sh     # choose; re-run to change
```

Each one costs prompt space on every request, so they are switched on one by one, and only after a test shows
a gain. `check-page` is on by default: with it the 35B went from none to two working builds out of three in
the [flight-sim test](flight-sim-benchmark.md#second-pass-the-model-can-look-at-its-page). The other three are
off by default. Their tests are in [benchmarks.md](benchmarks.md#does-the-harness-help-four-tests-on-the-35b):

- `memory` earned its place: 3 to 4 of 5 facts from earlier sessions were acted on, against none without it.
  Switch it on if you want facts to carry over.
- `notes` showed no consistent gain on a long reading task.
- `playbook` did not rescue the 9B, and gave the 35B about what `check-page` already does.

| Extension | Tools it adds | Added to every prompt | What it is for |
|---|---|---|---|
| `check-page` | `check_page` | about 410 tokens | The model opens a web page it built and gets script errors, missing files, what is on screen, and a screenshot |
| `notes` | `notes` | about 320 tokens, plus the notes themselves | A note the model keeps for the session, shown back to it before every step |
| `memory` | `remember`, `recall` | about 410 tokens, plus the memory list | Facts that carry over to later sessions, as dated plain files |
| `playbook` | `lesson_feedback`, `propose_lesson` | about 380 tokens, plus the lessons | A short list of lessons you approve, with counts of how often each was used and helped |

For scale: Pi's own prompt and four tools are about 1,500 tokens, and the model's window is 32,768.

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
