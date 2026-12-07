# Usage

## Shell shortcuts

Every interactive login (terminal or SSH) shows a status box and the shortcut list. A dim line above each
prompt shows `[battery | loaded model]`.

| Shortcut | What it does |
|---|---|
| `q` / `qf` / `qb` / `qs` | chat with quick 9B / abliterated 9B / big 35B / slow 27B |
| `ask "…"` / `askf "…"` / `askb "…"` | one-shot question, answer printed, no thinking |
| `oc` / `ocf` / `ocb` | OpenCode agent in the current folder, on quick / abliterated / big model |
| `models`, `loaded`, `unload` | list installed models, show what is in memory, free the GPU |
| `gpu`, `gpuw` | GPU snapshot, live GPU view |
| `perf`, `quiet` | power profile performance / balanced (needs sudo) |
| `webpw`, `web-status`, `web-restart` | web UI password, service status, restart |
| `llm-status`, `llm-help` | status box, shortcut list |
| `imagine "…"` | generate an image into `~/images` |
| `bench run`, `bench show` | score models on your own tasks; see what failed |
| `hub status`, `hub-url`, `hub-restart` | hub data as JSON, its phone address, restart it |
| `hub transcribe FILE`, `hub speak "…" -o out.wav` | speech to text, text to speech |

Model names live at the top of `~/.llmrc` (`LLM_MAIN`, `LLM_FREE`, `LLM_BIG`, `LLM_SLOW`).

In a chat: `/bye` leaves, `/set nothink` turns thinking off, `/?` lists more.

## Agents

Pick an agent in the web UI, with Tab in the OpenCode terminal UI, or with `opencode run --agent <name> "…"`.

- **Everyday**: `quick` for fast answers, `build` (default) for real work in a project folder.
- **Research**: `researcher` or `/research <question>`. It searches, reads at least two sources, cites URLs, and cannot edit files.
- **Web pages that need clicking**: `browser`. It will not enter passwords or payment details, and will not submit purchases, posts or messages. That is an instruction to the model, not a technical block.
- **Memory**: say "remember …", or use `/remember …` and `/recall …`. Notes are in `~/memory/`.
- **New tools**: `/tool <what it should do>`. The toolsmith writes, tests and documents a script in `~/tools`.
- **Bigger jobs**: `orchestrator` or `/job <description>`. Keeps a todo plan and should delegate steps.
  It does not do so reliably; verify its results.
- **Hard reasoning**: `deep` (27B, ~10 tokens/s).
- **Unrestricted**: `free`.
- **Images**: ask any agent to "make an image of …" (it calls `bob_generate_image`), or attach a picture or
  screenshot and ask about it. All chat models read images.
- **Audio files**: "transcribe ~/Downloads/meeting.m4a and summarise it" uses `bob_transcribe_audio`.

## Documents

Make your files searchable by meaning:

```bash
mem index ~/projects ~/Documents/notes     # re-run to pick up changes
mem search "what did I decide about the database" -n 5
mem stats
```

Agents use the same index through `bob_memory_search`.

## Scheduled jobs

```bash
schedule add briefing "*-*-* 08:00" researcher "Summarise today's top AI news with sources"
schedule list                 # next run times
schedule run briefing         # run now
schedule log briefing         # latest result
schedule rm briefing
```

`<when>` is systemd `OnCalendar` syntax: `hourly`, `daily`, `Mon *-*-* 09:00`. Check one with
`systemd-analyze calendar "<when>"`. Each run sends its result to the phone.

## Phone

1. Install **Tailscale** and sign in to the same account as the machine ([remote access](remote-access.md)).
2. **Web UI**: open `https://<machine>.<tailnet>.ts.net` in Chrome, user = your Linux user, password = `webpw`.
   Use "Add to Home screen" / "Install app".
3. **Hub** (voice, images, dashboard): open `https://<machine>.<tailnet>.ts.net:10000` (`hub-url` prints it),
   any user name, password = `webpw`. Allow the microphone. Add it to the home screen too.
4. **Notifications**: install **ntfy**, add server `https://<machine>.<tailnet>.ts.net:8443`, subscribe to the topic
   from `cat ~/.config/ntfy-topic`. Allow it to run in the background.

On the home network without Tailscale, `http://<machine-ip>:4096` and `http://<machine-ip>:8090` also work,
but the password then crosses the Wi-Fi unencrypted.

## From another computer

Use the GPU from your laptop or desktop, while the agent works on that computer's files:

```bash
cp client/bob-tunnel ~/.local/bin/ && chmod +x ~/.local/bin/bob-tunnel
mkdir -p ~/.config/opencode && cp client/opencode.json ~/.config/opencode/opencode.json
curl -fsSL https://opencode.ai/install | bash

export BOB_HOST=user@<machine>.<tailnet>.ts.net    # or user@<machine-ip>
bob-tunnel                                          # start | stop | status
cd ~/some-project && opencode
```

The tunnel forwards `localhost:11434` to the machine's Ollama over SSH, using your SSH key.
Port 11434 must be free on the client (no local Ollama running).
