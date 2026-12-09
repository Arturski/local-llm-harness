# Architecture

For an interactive version (click through the parts, step through requests, see the context sizes), open
[how-it-works.html](how-it-works.html) in a browser.

```
 Mac (the harness)                                                 GPU server "bob" (only models)
 ┌──────────────────────────────────────────────────────┐          ┌──────────────────────────────────────┐
 │ terminal: oc / ask / bob / mem / schedule ...        │          │ Ollama  127.0.0.1:11434  ── GPU      │
 │                                                      │          │                                      │
 │ OpenCode (agents, sessions, compaction)              │  SSH     │ sshd                                 │
 │   ├─ provider "bob" ── ctx-proxy :11435 ── :11434 ───┼─tunnel──▶│                                      │
 │   ├─ MCP "harness" (tools/harness-mcp)               │          │ on demand, via ssh:                  │
 │   │    ├─ websearch ── SearXNG :8888 (Docker)        │          │   ~/imagegen/imagine.py              │
 │   │    ├─ webread                                    │          │   (loads, makes one image, exits)    │
 │   │    ├─ mem ── ~/harness/memory + .index.sqlite ───┼─embed───▶│                                      │
 │   │    ├─ notify ── macOS notification               │          │ tailscaled (for later remote use)    │
 │   │    └─ generate_image ── `bob image` ─────────────┼──ssh────▶│                                      │
 │   └─ MCP "pw" (Playwright) ── headless Chromium      │          │ plain local OpenCode + ~/.llmrc      │
 │                                                      │          │ (for working on the server itself)   │
 │ launchd: local.harness.bob-tunnel (keeps the tunnel) │          └──────────────────────────────────────┘
 │ launchd: local.harness.ctx-proxy (context proxy)     │
 │ launchd: local.harness.job.* ── agentjob ── notify   │
 └──────────────────────────────────────────────────────┘
```

This is the default, **Mac mode**. In [server mode](server-mode.md) the whole left box runs on the server instead
(OpenCode as a systemd service with its web UI on `127.0.0.1:4096`, the proxy, SearXNG, Chromium, memory and jobs as
systemd timers), and the Mac keeps only an SSH tunnel to the web UI.

## Why split it this way

- **The server stays simple.** It runs Ollama, SSH, Tailscale and the NVIDIA services. No web servers, no Docker,
  no agent processes. Fewer things to break, patch or expose; reboots just work.
- **Agents work where your files are.** Projects, documents and downloads live on the Mac, so the agents run there
  and only send prompts to the GPU.
- **One transport.** Everything the Mac needs from the server goes through SSH: the tunnel for the model API and a
  one-off `ssh` for image generation. Ollama never listens on the network.

## The server

| Piece | Details |
|---|---|
| Ollama | `127.0.0.1:11434`. `server/ollama-override.conf` sets a 32K default context and a 30-minute keep-alive. The two 9Bs get 64K (`PARAMETER num_ctx 65536` baked in by `server/install.sh`): 7.8 GB on the 12 GB GPU instead of 6.6 GB. |
| Models | see the table below |
| Image generation | `~/imagegen` (Python venv + Z-Image-Turbo, 4-bit). `imagine.py` unloads the chat models through the Ollama API, generates one image, prints JSON and exits. No service. |
| Plain OpenCode | `~/.config/opencode` with a local `ollama` provider and basic permission rules, no MCP. The config uses the 1.x format, which OpenCode 2.x converts when it loads it, so it works with either version. |
| Shell | `~/.llmrc`: status box at login, `[battery \| loaded model]` above the prompt, shortcuts. |
| Tailscale | `tailscaled` stays running for later use from a phone or other devices. Nothing is served over it now. |
| Lid / suspend | `LID_IGNORE=1` makes a laptop keep running with the lid closed. |

| Role | Model | Size | Notes |
|---|---|---|---|
| quick | `qwen3.5:9b` | 6.6 GB | fully on GPU, thinking off |
| free | `huihui_ai/qwen3.5-abliterated:9b` | 6.6 GB | community abliterated build, refusals removed, thinking off |
| big (default) | `qwen3.6:35b` | 22 GB on disk | mixture-of-experts; ~10 GB resident, 98% on GPU, as fast as the 9B |
| slow | `qwen3.8:27b` | 17 GB | dense; split ~50/50 GPU/CPU, ~10 tokens/s |
| embeddings | `qwen3-embedding:0.6b` | 0.6 GB | runs on the CPU so it never evicts a chat model |

Thinking is off for the 9B models (`reasoningEffort: none`): with it on, `qwen3.5:9b` sometimes put its whole
answer in the reasoning channel and the user saw nothing.

## The Mac

Everything lives in `~/harness` (`HARNESS_HOME`):

| Folder | Contents |
|---|---|
| `tools/` | the scripts below; agents add their own and list them in `tools/README.md` |
| `memory/` | Markdown notes, `MEMORY.md` index, `.index.sqlite` vectors |
| `jobs/` | `<name>.job` files; `logs/` with one Markdown log per run, plus the tunnel log |
| `images/` | generated images |
| `bench/` | `tasks.yaml` and results |
| `projects/` | scratch space agents may use freely |
| `tests/` | `harness-test` results |
| `config/` | `bob-host` (how to reach the server), `active-model` (set by `bob use`), optional `ntfy-url` |
| `searxng/` | SearXNG settings with its secret key |

### Tunnel
`~/Library/LaunchAgents/local.harness.bob-tunnel.plist` runs `ssh -N -L 127.0.0.1:11434:127.0.0.1:11434 <bob>`
with `KeepAlive`, so launchd restarts it after sleep, network changes or a server reboot. `bob tunnel status|restart`
manages it. Port 11434 must be free on the Mac (no local Ollama).

### Context proxy
OpenCode resends the whole conversation on every step, so every file an agent read and every command output stays in
the model's window until the session compacts, and the 9Bs drift after a few compactions. `tools/ctx-proxy`
(`local.harness.ctx-proxy`, `127.0.0.1:11435`) sits between OpenCode and the tunnel and rewrites each
`/v1/chat/completions` request:
- the latest 4 tool results stay whole; older results over 800 characters become a one-line stub naming the call
  ("read src/x.go returned 12,000 characters …; run the tool again if you need the exact text")
- results are cleared 4 at a time, so the start of the conversation stays identical between batches and Ollama's
  prompt cache keeps working (in a 25-step session the history changes 4 times, not 25)
- a single result over 20,000 characters is cut, with a note to read in slices (the `read` tool's own 50 KB limit
  can't be configured)

Everything else passes through as is; `ask`, `bob` and `mem` use the tunnel directly. Settings are in
`config/ctx-proxy.json` (read on every request; `{"enabled": false}` turns it off without a restart), and
`jobs/logs/ctx-proxy.log` has one line per request with what was cleared. `ctx-proxy --stats` sums it up.

### OpenCode
- Config in `~/.config/opencode/`, rendered from `harness/opencode/` by the installer.
- Provider `bob` points at the context proxy (which forwards to the tunnel). A `policies` rule (`provider.use` deny `*`, then allow `bob`) hides
  OpenCode's cloud models, so nothing leaves your machines by accident.
- `AGENTS.md` is the instruction file every agent gets: work in the current folder, which tools exist, and
  "only say you did something if a tool did it". The installer appends `~/harness/AGENTS.local.md` if it exists,
  for machine-specific context (other hosts, devices) that stays out of the repo.
- **Agents** (`harness/opencode/agents/`):

| Agent | Mode | Model | Purpose |
|---|---|---|---|
| build | primary | default (35B) | OpenCode's coding agent |
| plan | primary | default | plans without editing |
| orchestrator | primary | default, thinking off | plans as a todo list, delegates to helpers, verifies |
| quick | primary | 9B | fast chat and small tasks |
| free | primary | abliterated 9B | unrestricted chat and tasks |
| deep | primary | 27B | slow careful reasoning |
| researcher | all | default | web + local research with sources, cannot edit |
| browser | all | default | the only agent with browser tools |
| memory | all | default | saves and recalls notes |
| toolsmith | all | default, thinking off | builds, tests and documents scripts in `~/harness/tools` |

- **One model at a time**: the 12 GB GPU fits one chat model. OpenCode's `model` (default) and the title model
  (`agents.title.model`, which writes session titles) are both set to the active model, so starting a session
  doesn't swap models. `bob use` changes both.
- **Commands** (`harness/opencode/commands/`): `/research`, `/remember`, `/recall`, `/tool`, `/job`.
- **Compaction**: automatic summary when the context nears the limit (32K on the big models, 64K on the 9Bs),
  keeping the last 6,000 tokens verbatim, 20% buffer. OpenCode's system prompt, tool definitions and `AGENTS.md` take about 5,100 tokens (3,500 for the researcher, 10,000 for
  the browser agent with its Playwright tools); [how-it-works.html](how-it-works.html) breaks this down per agent.
  Permission rules keep OpenCode 2.x's extras out of the prompt: skills from `~/.claude/skills` and
  `~/.agents/skills` (`skill`, ~3,900 tokens on the reference Mac), Code Mode (`execute`), OpenCode's own
  `websearch`, and the internal `automation_*`/`opencode_*` tools.

- **Tool output cap**: `tool_output` cuts shell, grep and web output at 16 KB / 400 lines (default 50 KB / 2,000
  lines) and saves the rest to a file the agent can read in parts. The `read` tool has its own fixed limit (2,000
  lines / 50 KB), so `AGENTS.md` tells agents to check a file's size, grep first and read code in slices of up
  to 250 lines, and to keep findings in `notes.md` on long tasks so a compaction doesn't send them back to the start.
- **Step limits** (`steps`): each agent may make a fixed number of model calls per message (build 60, free 60,
  orchestrator 80, browser 50, general 40, deep 40, quick 30, toolsmith 30, explore 30, researcher 25, memory 15).
  At the limit OpenCode disables tools and the agent has to report what it did and what is left.

### Tools (`harness/tools/`)

| Script | Purpose |
|---|---|
| `ctx-proxy` | context proxy between OpenCode and the models: clears old tool results, cuts huge ones (`--stats` for savings) |
| `harness-mcp` | MCP stdio server that exposes the tools as native `harness_*` agent tools (plus `harness_folder_*` for the remote folders in `config/remote-folders.json`, if any) |
| `ollama` | Ollama's CLI, run on the server over SSH |
| `bob` | the server: `status`, `use` (switch the active model), `models`, `loaded`, `unload`, `tunnel`, `image`, `ssh` |
| `ask` | one-shot question, streamed, no thinking; reads piped text |
| `websearch`, `webread` | search through SearXNG; fetch a page as readable text |
| `mem` | `add`, `search`, `index <folder>`, `sync`, `stats` for memory and document search |
| `notify` | macOS notification (and an ntfy URL if `config/ntfy-url` exists) |
| `schedule`, `agentjob` | manage launchd jobs; run one saved job |
| `bench` | score models on `bench/tasks.yaml` |
| `harness-test`, `harness-test-long` | end-to-end checks; see [testing](testing.md) |

Python tools that need packages (`mem`, `bench`) run with `uv run --script` and inline dependencies, so nothing is
installed into the system Python.

Why an MCP server instead of telling agents to run the scripts: small models often tried to call `websearch` as if
it were a built-in tool and failed. As native tools they are called reliably.

### Memory
- Notes are Markdown files with an index `MEMORY.md`. Edit them freely; run `mem sync` afterwards.
- `mem` chunks text (~1,200 characters), embeds it with `qwen3-embedding:0.6b` on the server (through the tunnel),
  and stores vectors in `memory/.index.sqlite`. Search is cosine similarity in NumPy.
- `mem index ~/Documents/notes` adds your own files to the same index.

### Scheduled jobs
- `schedule add <name> "<when>" <agent> "<prompt>" [folder]` writes `jobs/<name>.job` and a launchd agent
  `local.harness.job.<name>`. `<when>`: `08:30`, `daily 7:05`, `weekdays 09:00`, `mon,thu 18:00`, `hourly`,
  `hourly :15`, `every 30m`, `every 2h`.
- `agentjob` runs `opencode run --agent <agent>` with a 30-minute limit, logs to `jobs/logs/`, and sends a notification.
- Unattended runs reject any permission rule set to `ask`, which is the safe default.
- launchd runs jobs only while you are logged in; a job missed during sleep runs when the Mac wakes.
