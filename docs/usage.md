# Usage

## On the Mac

`harness-help` prints this list.

| Shortcut | What it does |
|---|---|
| `opencode` (or `oc`) | the harness in the current folder, from any terminal; started in your home folder it works in `~/harness/projects` instead |
| `ocq` / `ocf` | the same on the quick 9B / unrestricted 9B |
| `ask "…"` / `askb "…"` / `askf "…"` | one-shot answer (9B / 35B / abliterated); pipe text in: `git diff \| ask "review this"` |
| `bob status` | server GPU, temperature, power, CPU, RAM, disk, tunnel, loaded models |
| `bob use [quick\|free\|big\|slow]` | switch the active model; no name lists them ([below](#switching-models)) |
| `bob models`, `bob loaded`, `bob unload` | installed models, what is in memory, free the GPU |
| `bob tunnel status\|restart` | the SSH link to the models |
| `bob image "…" [-W 1024 -H 768 --seed 7]` | make an image on the server's GPU, saved in `~/harness/images` |
| `bob ssh` | a shell on the server |
| `ollama list\|ps\|pull\|run …` | Ollama's own CLI, run on the server over SSH |
| `mem search "…"`, `mem add "…" -t topic`, `mem index <folder>` | memory and document search |
| `websearch "…"`, `webread URL` | web search, read a page |
| `schedule list\|add\|run\|log\|rm` | agent jobs on a timer |
| `bench run`, `bench show` | score the models on your tasks |
| `harness-test` | check the harness end to end |
| `hh` | `cd ~/harness` |

Model names are at the top of `~/harness/shell.zsh` (`LLM_MAIN`, `LLM_FREE`, `LLM_BIG`, `LLM_SLOW`).

`opencode` is a small shell function (in `~/harness/shell.zsh`, loaded by `~/.zshrc`, so it works in Terminal, Warp,
iTerm or VS Code). It restarts the link to bob if it is down, and if you start it in your home folder, where new
terminal tabs open, it works in `~/harness/projects` instead: with your whole home folder as the project, the agent
would treat every file in it as fair game. `cd` into a project folder first to work there.

The harness targets OpenCode 2.x (tested on 2.4.5). The config is the native 2.0 format: a `providers` block, an
ordered `permissions` array (last match wins), `policies` for provider access, and `mcp.servers` with `codemode`
off so the harness tools stay exposed as `harness_*`. Auto-update is set to `notify`, so OpenCode upgrades only
when you choose to; run `harness-test` after any upgrade, especially the `safety` group.

## Agents

Pick one with Tab in OpenCode, `oc --agent <name>`, or `opencode run --agent <name> "…"`.
Agents work in the folder you start them in, and can freely use `~/harness`, `/tmp` and `~/Downloads`.
Anything else outside the folder needs your approval (and some places are always off limits; see [security](security.md)).

- **Everyday**: `quick` for fast answers, `build` (default) for real work in a project folder.
- **Research**: `researcher` or `/research <question>`. It searches with the current year for anything recent, reads at
  least two sites (official sources first), cites a URL for each claim, says when it found only one source, and cannot edit files.
- **Web pages that need clicking**: `browser`. It is told never to enter passwords or payment details or to submit
  purchases, posts or messages. That is an instruction to the model, not a technical block.
- **Memory**: say "remember …", or `/remember …` and `/recall …`.
- **New tools**: `/tool <what it should do>`. The toolsmith writes, tests and documents a script in `~/harness/tools`.
- **Bigger jobs**: `orchestrator` or `/job <description>`. Keeps a todo plan; it rarely delegates, so verify its results.
- **Code review**: `reviewer` or `/review <folder or what to look for>`. Looks for bugs, vulnerabilities and planted
  backdoors, and reports them by severity with file:line. It only reads: it never runs, builds or installs the code,
  and keeps its notes in `~/harness/reviews/<project>.md` so a long review survives context compaction.
- **Hard reasoning**: `deep` (27B, ~10 tokens/s).
- **Unrestricted**: `free`.
- **Images**: ask any agent to "make an image of …" (`harness_generate_image`), or attach a picture or screenshot
  and ask about it.

In OpenCode, `/undo` reverts the last change and `/sessions` reopens an earlier session.

## Switching models

bob's 12 GB GPU holds one chat model at a time. `bob use` picks which one:

```bash
bob use                # list: * marks the active model, and what is loaded
bob use slow           # unload the others, load the 27B (~8 s), make it the default
bob use big            # back to the 35B
bob use qwen3:14b      # any installed model works; it is added to OpenCode's list
```

The active model becomes the default for `ask`, for new OpenCode sessions (`oc`, the `build`, `plan`, `orchestrator`,
`researcher`, `browser`, `memory` and `toolsmith` agents, scheduled jobs) and for OpenCode's session titles.
The `quick`, `free` and `deep` agents always use their own model, so picking one of them switches the GPU to it.
`bob use` just writes OpenCode's config; the background service reads it live, so new sessions use the new model at once.
An `oc` window that is already open keeps the model it started with: there, `/models` (or ctrl+p, "switch model")
switches. You can also ask any agent to "switch to the 27B".

`ollama` on the Mac runs Ollama's own CLI on the server over SSH, so `ollama list`, `ollama ps`, `ollama pull qwen3:14b`
and `ollama run <model>` work as usual. Agents may use it too; `ollama rm` asks first.

Any request for a model that isn't loaded still works: Ollama swaps it in (10–20 s) and unloads the other.
`bob use` just makes that happen once, up front, and keeps everything else pointed at the same model.

## Documents

```bash
mem index ~/Documents/notes ~/code/some-project     # re-run to pick up changes
mem search "what did I decide about the database" -n 5
mem stats
```

Hits below a similarity of 0.5 are left out (`--min` to change it): those are unrelated notes, and showing them
made small models claim the memory knew something it didn't. Agents use the same index through `harness_memory_search`.

## Other machines: local context and remote folders

Two optional files on the Mac tell the agents about machines that aren't part of the harness. Neither is in the repo.

- `~/harness/AGENTS.local.md` is appended to every agent's instructions by the installer (on the server,
  `~/AGENTS.local.md`). Describe the machine and how to reach it, e.g. `ssh pi "<command>"` with a `Host pi` entry
  in `~/.ssh/config` (agents can't read or change that file).
- `~/harness/config/remote-folders.json` gives agents `harness_folder_list`, `harness_folder_read` and
  `harness_folder_write` for named folders on other hosts:

```json
{"pi": {"host": "pi", "path": "/home/dietpi", "description": "Raspberry Pi home folder"}}
```

`"host"` is passed to `ssh` (an alias from `~/.ssh/config`, or `user@host`); `"bob"` means the GPU server, so a
folder that only bob can reach (an sshfs or NFS mount there) also works. Direct is simpler and doesn't depend on bob. Reads come in slices of up to 1,000 lines.
After changing either file, re-run the installer or `opencode service restart`.

## Scheduled jobs

```bash
schedule add briefing "weekdays 08:00" researcher "Summarise today's top AI news with sources"
schedule add tidy "every 2h" build "..." ~/code/project     # optional working folder
schedule list                 # all jobs and their schedule
schedule run briefing         # run now, print the log
schedule log briefing         # latest result
schedule rm briefing
```

`<when>`: `08:30`, `daily 7:05`, `weekdays 09:00`, `mon,thu 18:00`, `hourly`, `hourly :15`, `every 30m`, `every 2h`.
Each run ends with a notification. Jobs run while you are logged in; a run missed during sleep happens on wake.
Unattended jobs can't approve `ask` rules, so a job that needs `sudo` or `rm -r` stops there.

## Images

`bob image "a lighthouse at dusk, oil painting"` takes about 40 seconds the first time after a chat (it unloads the
chat model, loads the image model, generates, exits). The chat model loads again on the next question.
Images and their prompt and seed (PNG metadata) are kept in `~/harness/images`.

## On the server

(For running the whole harness on the server and using it from a browser, see [server mode](server-mode.md). Then
`oc` on the server opens the harness itself, and the `harness-help` shortcuts work there too.)

SSH in (`bob ssh`) for a status box and these shortcuts (`llm-help`):

| Shortcut | What it does |
|---|---|
| `q` / `qf` / `qb` / `qs` | chat with quick 9B / abliterated 9B / big 35B / slow 27B |
| `ask "…"` / `askf` / `askb` | one-shot question |
| `oc` / `ocf` / `ocb` | plain OpenCode in the current folder (no harness tools) |
| `models`, `loaded`, `unload` | list, show loaded, free the GPU |
| `gpu`, `gpuw` | GPU snapshot, live view |
| `perf`, `quiet` | power profile performance / balanced |

In a chat: `/bye` leaves, `/set nothink` turns thinking off.
