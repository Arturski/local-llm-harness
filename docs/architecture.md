# Architecture

```
 Phone (browser, ntfy app)      Other computer (OpenCode client)       Terminal / SSH on the machine
        │  HTTPS via Tailscale            │  SSH tunnel :11434                    │  bash + ~/.llmrc
        │  (:443 web UI, :10000 hub)      │                                       │
        ▼                                 ▼                                       ▼
 ┌──────────────────────────────────────────────────────────────────────────────────────────────┐
 │  the machine (Ubuntu, NVIDIA GPU)                                                            │
 │                                                                                              │
 │  opencode-web.service ── OpenCode server :4096 (password) ── agents, sessions, compaction   │
 │        │                                                                                     │
 │        ├── MCP "bob"  (tools/bob-mcp) ── websearch ── SearXNG :8888 (docker, localhost)      │
 │        │                              ├─ webread                                             │
 │        │                              ├─ mem ── ~/memory/*.md + .index.sqlite                │
 │        │                              └─ notify ── ntfy :8090 (docker) ── phone              │
 │        ├── MCP "pw"   (playwright-mcp) ── headless Chromium (browser agent only)             │
 │        └── models ── Ollama :11434 (localhost) ── GPU                                        │
 │                                                                                              │
 │  bob-hub :8100 (user service) ── status · voice (Whisper, Kokoro → OpenCode API) · images    │
 │        └── Z-Image-Turbo 4-bit on GPU, swapped with the chat model ── ~/images              │
 │  systemd user timers ── tools/agentjob ── `opencode run --agent X` ── log + notify           │
 │  tailscaled ── `tailscale serve` HTTPS :443 → :4096, :8443 → :8090, :10000 → :8100           │
 └──────────────────────────────────────────────────────────────────────────────────────────────┘
```

## Components

### Models: Ollama
- Listens on `127.0.0.1:11434` only. Other computers reach it through an SSH tunnel.
- `config/systemd/ollama-override.conf` sets a 32K default context (`OLLAMA_CONTEXT_LENGTH`) and keeps
  models loaded for 30 minutes (`OLLAMA_KEEP_ALIVE`).
- Thinking is switched off for the two 9B models (`reasoningEffort: none` in `opencode.json`). With thinking on,
  `qwen3.5:9b` sometimes put its whole final answer in the reasoning channel, so the user saw nothing.

| Role | Model | Size | Notes |
|---|---|---|---|
| quick | `qwen3.5:9b` | 6.6 GB | fully on GPU |
| free | `huihui_ai/qwen3.5-abliterated:9b` | 6.6 GB | community abliterated build, refusals removed |
| big (default) | `qwen3.6:35b` | 22 GB on disk | mixture-of-experts; ~10 GB resident, 98% on GPU, as fast as the 9B |
| slow | `qwen3.8:27b` | 17 GB | dense; split ~50/50 GPU/CPU, ~10 tok/s |
| embeddings | `qwen3-embedding:0.6b` | 0.6 GB | runs on CPU (`num_gpu: 0`) so it never evicts a chat model |

All four chat models accept images (`attachment: true` in `opencode.json`).
The hub adds three non-Ollama models: Whisper `large-v3-turbo` (speech to text), Kokoro (text to speech)
and Z-Image-Turbo (text to image). See [the hub](hub.md) for how they share the 12 GB GPU.

### Agent framework: OpenCode
- One OpenCode server (`opencode serve`) runs as a systemd service and serves the web UI.
  The terminal `opencode` command and `opencode run` use the same config in `~/.config/opencode/`.
- `AGENTS.md` is the global instruction file every agent gets: which tools exist and when to use them.
- **Agents** (`config/opencode/agents/`):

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
| toolsmith | all | default | builds, tests and documents scripts in `~/tools` |

- **Commands** (`config/opencode/commands/`): `/research`, `/remember`, `/recall`, `/tool`, `/job`.
- **Compaction**: automatic summary when the context nears the limit, keeping the last 6,000 tokens verbatim,
  20% buffer. OpenCode's own system prompt and tool definitions take about 7,600 tokens, which is why
  the context was raised from 16K to 32K.
- `enabled_providers: ["ollama"]` hides OpenCode's free cloud models so nothing leaves the machine by accident.

### Tools: `tools/`
Plain scripts on `PATH`, usable by you and by agents:

| Script | Purpose |
|---|---|
| `bob-mcp` | MCP stdio server that exposes the tools below as native agent tools |
| `websearch`, `webread` | search through SearXNG; fetch a page as readable text |
| `mem` | `add`, `search`, `index <folder>`, `sync`, `stats` for memory and document search |
| `notify` | push to the phone through ntfy |
| `agentjob`, `schedule` | run saved agent jobs; manage their systemd timers |
| `hub` | client for the hub: `image`, `transcribe`, `speak`, `status`, `unload` |
| `bench` | scores models on `~/bench/tasks.yaml`; results in `~/bench/results/` |
| `gpu-temp` | example tool, written by the toolsmith agent |

Why an MCP server instead of telling agents to run the scripts in the shell: small models often
tried to call `websearch` as if it were a built-in tool and failed. As native tools they are called reliably.

### Memory
- Notes are Markdown files in `~/memory/` with an index file `MEMORY.md`. You can read and edit them;
  run `mem sync` afterwards.
- `mem` chunks text (~1,200 characters), embeds it with `qwen3-embedding:0.6b`, and stores vectors in
  `~/memory/.index.sqlite`. Search is cosine similarity in NumPy; fine for tens of thousands of chunks.
- `mem index ~/projects` adds your files (text and code) to the same index as `doc` entries.

### Scheduled jobs
- `schedule add <name> "<OnCalendar>" <agent> "<prompt>"` writes `~/jobs/<name>.job` and a systemd **user**
  timer. `loginctl enable-linger` lets jobs run while you are logged out; `Persistent=true` runs a missed job at boot.
- `agentjob` wraps the prompt ("this is an unattended scheduled job…"), runs `opencode run`, logs to
  `~/jobs/logs/`, and sends the last lines to the phone.
- In unattended runs any permission rule set to `ask` is automatically rejected, which is the safe default.

### Interfaces
- **Shell**: `~/.llmrc` prints a status box at login (battery, power profile, GPU memory/temperature/power,
  Ollama state, loaded model, disk) and puts `[battery | loaded model]` above every prompt. See [usage](usage.md).
- **Web UI**: OpenCode's own web interface on port 4096, HTTP basic auth.
- **Hub**: dashboard, voice and images on `127.0.0.1:8100`, same password. See [the hub](hub.md).
- **Client on another computer**: `client/bob-tunnel` forwards port 11434 over SSH; `client/opencode.json`
  points OpenCode at it. Files and commands stay on the client; only inference runs on the GPU machine.
