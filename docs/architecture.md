# Architecture

For an interactive version (click through the parts, step through requests, see the context sizes), open
[how-it-works.html](how-it-works.html) in a browser.

```
 Mac (the harness)                                                 GPU server "bob" (only models)
 ┌──────────────────────────────────────────────────────┐          ┌──────────────────────────────────────┐
 │ terminal: oc / ask / bob / mem / schedule ...        │          │ Ollama  127.0.0.1:11434  ── GPU      │
 │                                                      │          │                                      │
 │ OpenCode (agents, sessions, compaction)              │  SSH     │ sshd                                 │
 │   ├─ provider "bob" ── localhost:11434 ──────────────┼─tunnel──▶│                                      │
 │   ├─ MCP "harness" (tools/harness-mcp)               │          │ on demand, via ssh:                  │
 │   │    ├─ websearch ── SearXNG :8888 (Docker)        │          │   ~/imagegen/imagine.py              │
 │   │    ├─ webread                                    │          │   (loads, makes one image, exits)    │
 │   │    ├─ mem ── ~/harness/memory + .index.sqlite ───┼─embed───▶│                                      │
 │   │    ├─ notify ── macOS notification               │          │ tailscaled (for later remote use)    │
 │   │    └─ generate_image ── `bob image` ─────────────┼──ssh────▶│                                      │
 │   └─ MCP "pw" (Playwright) ── headless Chromium      │          │ plain local OpenCode + ~/.llmrc      │
 │                                                      │          │ (for working on the server itself)   │
 │ launchd: local.harness.bob-tunnel (keeps the tunnel) │          └──────────────────────────────────────┘
 │ launchd: local.harness.job.* ── agentjob ── notify   │
 └──────────────────────────────────────────────────────┘
```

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
| Ollama | `127.0.0.1:11434`. `server/ollama-override.conf` sets a 32K default context and a 30-minute keep-alive. |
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

### OpenCode
- Config in `~/.config/opencode/`, rendered from `harness/opencode/` by the installer.
- Provider `bob` points at the tunnel. A `policies` rule (`provider.use` deny `*`, then allow `bob`) hides
  OpenCode's cloud models, so nothing leaves your machines by accident.
- `AGENTS.md` is the instruction file every agent gets: work in the current folder, which tools exist, and
  "only say you did something if a tool did it".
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
- **Compaction**: automatic summary when the context nears the limit, keeping the last 6,000 tokens verbatim,
  20% buffer. OpenCode's system prompt, tool definitions and `AGENTS.md` take about 5,100 tokens (3,500 for the researcher, 10,000 for
  the browser agent with its Playwright tools); [how-it-works.html](how-it-works.html) breaks this down per agent.
  Permission rules keep OpenCode 2.x's extras out of the prompt: skills from `~/.claude/skills` and
  `~/.agents/skills` (`skill`, ~3,900 tokens on the reference Mac), Code Mode (`execute`), OpenCode's own
  `websearch`, and the internal `automation_*`/`opencode_*` tools.

### Tools (`harness/tools/`)

| Script | Purpose |
|---|---|
| `harness-mcp` | MCP stdio server that exposes the tools as native `harness_*` agent tools |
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
