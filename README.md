# bob: a personal local-LLM agent harness

Turn a gaming laptop with an NVIDIA GPU into a private, always-on AI agent server.
Everything runs on the machine: models, web search, memory, tools, browser, notifications.
You use it from a terminal, from another computer, or from your phone's browser.

Built and tested on one machine ("bob"): a Lenovo laptop with an RTX 4080 Laptop GPU (12 GB),
an i9-13900HX, 32 GB RAM and Ubuntu 26.04, with Ollama and [OpenCode](https://opencode.ai) as the agent framework.

## What you get

| Piece | What it does |
|---|---|
| **Models** (Ollama) | Four local models with roles: quick 9B, unrestricted 9B, big 35B MoE, slow 27B. 32K context, all on the GPU except the 27B. |
| **Agents** (OpenCode) | `build`, `plan`, `orchestrator`, `quick`, `free`, `deep`, `researcher`, `browser`, `memory`, `toolsmith`, each tied to a model and a job. |
| **Native tools** (MCP) | `bob_web_search`, `bob_web_read`, `bob_memory_search`, `bob_memory_save`, `bob_notify_phone`, `bob_generate_image`, `bob_transcribe_audio`, served by a small local MCP server. |
| **Web search** | A private SearXNG instance on the machine. No API keys. |
| **Memory** | Plain Markdown notes in `~/memory`, plus a meaning-based search index (local embedding model + SQLite). Also indexes your documents. |
| **Self-built tools** | Agents write reusable scripts into `~/tools` and list them in a README so later sessions reuse them. |
| **Browser** | A headless Chromium the `browser` agent drives through Playwright MCP. |
| **Scheduled jobs** | `schedule add briefing "*-*-* 08:00" researcher "..."` runs an agent on a timer and pushes the result to your phone. |
| **Notifications** | A self-hosted ntfy server; the ntfy Android app receives them. |
| **Voice** | Talk to any agent from the phone: Whisper speech-to-text (GPU, 0.3 s) and Kokoro text-to-speech. |
| **Images** | Local text-to-image (Z-Image-Turbo, 4-bit, fits next to nothing else in 12 GB), plus image input for all chat models. |
| **Dashboard** | GPU, models, power, services, token use, jobs, memory and benchmark results on one phone-friendly page. |
| **Benchmark** | `bench run` scores your models on your own tasks with automatic checks and a judge model. |
| **Interfaces** | Terminal with a status box and shortcuts, OpenCode's web UI (phone), the hub (dashboard, voice, images), and a Mac/PC client that uses the GPU over an SSH tunnel. |
| **Remote access** | Tailscale, with HTTPS addresses only your devices can reach. |

## Quick start

On a fresh Ubuntu machine with an NVIDIA GPU, as your normal user:

```bash
git clone https://github.com/<you>/<this-repo>.git && cd <this-repo>
./install.sh
```

Then reboot if the script installed the GPU driver, and open a new terminal: you'll see the status box and `llm-help`.
The installer downloads about 50 GB of chat models and 30 GB for the image model, plus ~7 GB of Python packages
for the hub; `SKIP_MODELS=1`, `SKIP_IMAGE_MODEL=1` and `SKIP_HUB=1` skip those.

> The installer was assembled from steps that were each run and tested on the reference machine,
> but it has not yet been run start to finish on a fresh install. Read it first, and report problems.

## Documentation

- [Architecture](docs/architecture.md): how the pieces fit together
- [Setup](docs/setup.md): hardware, OS install, driver, installer, manual steps
- [Usage](docs/usage.md): shortcuts, agents, commands, phone, other computers, scheduled jobs
- [The hub](docs/hub.md): dashboard, voice and image generation
- [Remote access](docs/remote-access.md): Tailscale and HTTPS
- [Security](docs/security.md): what is exposed and the trade-offs made
- [Benchmarks](docs/benchmarks.md): measured speeds, and scoring models on your own tasks
- [Troubleshooting and lessons learned](docs/troubleshooting.md)

## Honest limits

- **The model is the ceiling.** A 9B–35B model in a 32K window does short and medium tasks well.
  It loses the thread on long open-ended jobs. The `orchestrator` agent does not reliably delegate
  to helpers, and once reported work it had not done. Check its claims.
- **Agents act with your user's rights.** See [security](docs/security.md) before giving the user passwordless sudo.
- **Single user, single machine.** No multi-user auth beyond one web password.

## License

MIT. See [LICENSE](LICENSE).
