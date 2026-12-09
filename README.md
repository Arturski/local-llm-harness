# local-llm-harness: a personal agent harness on your own GPU

A private AI agent setup in two parts:

- **The GPU server** ("bob", any Ubuntu machine with an NVIDIA GPU) only serves models. It runs Ollama, SSH,
  and nothing else in the background.
- **Your Mac** runs the harness: [OpenCode](https://opencode.ai) agents, tools, memory, web search, a browser,
  scheduled jobs. It uses the server's models through an SSH tunnel, so the agents work on your Mac's files
  while the heavy lifting happens on the GPU.

No cloud models, no API keys. Built and tested with a Lenovo laptop (RTX 4080 Laptop GPU, 12 GB; i9-13900HX;
32 GB RAM; Ubuntu 26.04) as the server and an Apple Silicon Mac as the client.

## What you get

| Piece | Where | What it does |
|---|---|---|
| **Models** (Ollama) | server | Quick 9B, unrestricted 9B, big 35B MoE (default), slow 27B, plus a small embedding model. 32K context (64K on the 9Bs). `bob use slow` switches the active one. |
| **Agents** (OpenCode) | Mac | `build`, `plan`, `orchestrator`, `quick`, `free`, `deep`, `researcher`, `reviewer`, `browser`, `memory`, `toolsmith`. |
| **Native tools** (MCP) | Mac | `harness_web_search`, `harness_web_read`, `harness_memory_search`, `harness_memory_save`, `harness_notify`, `harness_generate_image`. |
| **Web search** | Mac | A private SearXNG in Docker on `localhost`. |
| **Memory** | Mac | Markdown notes in `~/harness/memory`, searchable by meaning. Can also index your documents. |
| **Self-built tools** | Mac | Agents write scripts into `~/harness/tools` and list them so later sessions reuse them. |
| **Browser** | Mac | Headless Chromium driven by the `browser` agent through Playwright MCP. |
| **Scheduled jobs** | Mac | `schedule add briefing "daily 8:00" researcher "..."` runs an agent on a timer (launchd) and notifies you. |
| **Images** | server, on demand | `bob image "…"` or ask an agent. Z-Image-Turbo loads, makes the image and exits. Nothing stays running. |
| **Image input** | both | All chat models read pictures and screenshots. |
| **Benchmark and tests** | Mac | `bench` scores models on your tasks. `harness-test` checks the whole harness end to end. |
| **Server shell** | server | A status box and shortcuts (`q`, `ask`, `oc`, `gpu`, `unload`) for working on the server directly. |

## Quick start

1. **Server** (Ubuntu with an NVIDIA GPU, as your normal user):
   ```bash
   git clone https://github.com/Arturski/local-llm-harness.git && cd local-llm-harness
   LID_IGNORE=1 ./server/install.sh          # IMAGES=1 to add on-demand image generation
   ```
   Reboot if it installed the GPU driver. About 50 GB of models are downloaded (`SKIP_MODELS=1` to skip).
2. **Mac** (needs Homebrew, Docker Desktop, Node.js and OpenCode; SSH key login to the server):
   ```bash
   git clone https://github.com/Arturski/local-llm-harness.git && cd local-llm-harness
   BOB_HOST=you@server ./harness/install.sh
   ```
3. Open a new terminal: `harness-help`, then `oc` in any project folder. `harness-test` checks everything.

Or run everything on the server and use it from a browser: [server mode](docs/server-mode.md)
(`./server/install-harness.sh` on the server, `./server/connect-mac.sh <host>` on the Mac).

Full steps: [setup](docs/setup.md).

## Documentation

- [How it works (interactive)](docs/how-it-works.html): a map of both machines, step-through data flows, what the
  model's context is made of, tools and permissions per agent, memory, files. A single HTML file: open it in a browser.
- [Architecture](docs/architecture.md): what runs where and why
- [Setup](docs/setup.md): server hardware, OS, driver and installer; Mac installer
- [Usage](docs/usage.md): shortcuts, agents, memory, jobs, images, the server shell
- [Testing](docs/testing.md): `harness-test`, what it covers and the last results
- [Server mode](docs/server-mode.md): the whole harness on the server, used from a browser
- [Security](docs/security.md): what is exposed and what agents can do
- [Remote access](docs/remote-access.md): Tailscale, for reaching the server from anywhere
- [Benchmarks](docs/benchmarks.md): measured speeds, and scoring models on your own tasks
- [Troubleshooting and lessons learned](docs/troubleshooting.md)

## Honest limits

- **The model is the ceiling.** A 9B–35B model in a 32K–64K window does short and medium tasks well and loses the
  thread on long open-ended jobs. The `orchestrator` agent rarely delegates to helpers. Check agents' claims.
- **Long sessions on the 9B degrade.** After OpenCode compacts the conversation, the 9B tends to describe tool calls
  instead of making them. `build` runs on whichever model is active, so with a 9B active (`bob use quick` or `free`) a big code task
  runs on the 9B too. Switch to the 35B (`bob use big`) for long work. See [testing](docs/testing.md).
- **Agents act with your user's rights on the Mac.** Permission rules keep them out of keys and personal folders
  and ask before risky commands, but they are pattern rules, not a sandbox. See [security](docs/security.md).
- **The installers** were assembled from steps that were each run and tested on the reference machines, but have
  not been run start to finish on a fresh install. Read them first.

## License

MIT. See [LICENSE](LICENSE).
