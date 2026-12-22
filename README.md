# local-llm-harness

A coding agent on your Mac, with the model served by a GPU machine you own. Nothing leaves your network.

```
 Mac                                           GPU server (Ubuntu, NVIDIA)
 ┌──────────────────────────────┐              ┌───────────────────────────────────────────┐
 │ pi        agent in Docker,   │  SSH tunnel  │ ctx-proxy :11435   trims old tool output,  │
 │           sees one folder    ├─────────────►│                    records every call      │
 │ pi-host   agent on the Mac   │   :11435     │      │                     │               │
 │                              │   :3300      │      ▼                     ▼               │
 │ browser → localhost:3300     ├─────────────►│ Ollama :11434        Langfuse :3000        │
 └──────────────────────────────┘              │ qwen3.6:35b          traces, kept 7 days   │
                                               └───────────────────────────────────────────┘
```

- **Agent**: [Pi](https://pi.dev). `pi` runs it in a container that can see only the folder you start it in;
  `pi-host` runs it directly.
- **Model**: `qwen3.6:35b` on Ollama, about 74 tokens/s on a 12 GB RTX 4080 laptop GPU ([benchmarks](docs/benchmarks.md)).
- **Context proxy**: one small Python file between the agent and Ollama. It keeps old tool output out of the
  prompt without breaking the server's prompt cache, and sends each model call to Langfuse.
- **Page check**: the sandbox carries a headless browser, and Pi has a `check_page` tool that opens a web page
  the model built and reports script errors, missing files, what is on screen and a screenshot.
- **Tracing**: self-hosted Langfuse on the server, reachable only through the SSH tunnel, 7 days of history.
- Everything on the server listens on `127.0.0.1`. The only open port is SSH.

## Set up

On the server (Ubuntu 26.04, NVIDIA GPU), as your normal user:

```bash
git clone https://github.com/Arturski/local-llm-harness && cd local-llm-harness
./server/install.sh            # NVIDIA driver, Ollama, the model, shell shortcuts
./proxy/langfuse-setup.sh      # optional: local tracing (Docker)
./proxy/install.sh             # the context proxy
```

On the Mac (needs Node 22.19+, key-based SSH to the server, and Docker Desktop for the sandboxed command):

```bash
./client/install.sh user@server
```

## Use

```bash
cd ~/some/project
pi                       # sandboxed: this folder only
pi -p "what does this repo do?"
pi-host                  # no sandbox: your whole account
```

Traces: open `http://localhost:3300` on the Mac. The first login is in `~/langfuse/.env` on the server
(`LANGFUSE_INIT_USER_EMAIL` and `LANGFUSE_INIT_USER_PASSWORD`); change the password after signing in.

The sandbox image is about 1.9 GB, half of it the browser. `pagecheck page.html` runs the same check by hand.
Optional Pi extensions for session notes, long-term memory and a lessons playbook are off by default
([docs/extensions.md](docs/extensions.md)).

Settings live in `~/.pi/agent` (pi-host) and `~/.pi/sandbox-agent` (pi). The proxy's settings are in
`~/ctx-proxy/config.json` on the server and are read on every request.

## What is in here

| Path | What |
|---|---|
| `server/` | Model server setup: Ollama, model, shell shortcuts, optional image generation |
| `proxy/` | `ctx-proxy`, its installer, Langfuse setup and the 7-day retention job |
| `client/` | Mac setup: SSH tunnel, Pi, the sandbox image, `pi` and `pi-host`, `pagecheck`, Pi extensions |
| `server/harness/` | The harness as a service for an app over Tailscale: a job queue with a sandbox per job, kept on the newest tested commit of `main` |
| `docs/assistant-api.md` | Integration guide for that service: tool definitions, endpoints, example code, and notes for the owner |
| `docs/request-flow.html` | Interactive diagram: one request followed from the terminal to the GPU and back, how `pi-team` routes a request to an expert, and a recorded plan-and-go run with its checks (open it in a browser) |
| `docs/context-proxy.html` | Interactive: the proxy's six stages, why it counts tokens rather than characters, and a simulator of its clearing policy (open it in a browser) |
| `docs/architecture.md` | How the parts fit, what the proxy does and why, what is planned |
| `docs/security.md` | What the sandbox does and does not protect |
| `docs/benchmarks.md` | Speed, Ollama against llama.cpp, prompt-cache measurements |
| `docs/flight-sim-benchmark.md` | One prompt, each local model: who can build a playable flight sim through Pi (runner and results in `bench/flight-sim/`) |
| `docs/extensions.md` | The Pi extensions: page check, session notes, long-term memory, lessons playbook |
| `docs/long-builds.md` | Why hour-long builds failed on a 32k window and the four parts that deal with it: write limits, context notes, thinking by phase, restart from files |
| `docs/research/thinking-control.md` | Literature review: how much a local model should think in an agent, and how to test it |
| `bench/` | Test runners and stored results: flight-sim builds, idle timeout, extension plumbing |
| `docs/research/context-and-memory.md` | Literature review behind the context and memory design |

The earlier OpenCode-based harness (memory, web search, scheduled jobs, browser) is at the tag `opencode-harness`.
