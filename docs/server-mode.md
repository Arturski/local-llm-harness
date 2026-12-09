# Server mode: the whole harness on the server

By default the agents run on a Mac and only the models run on the server. In server mode everything runs on the
server, next to the models: OpenCode (as a service with its web UI), the context proxy, the tools, memory, web search
and the browser agent. You use it from a browser on any computer, through an SSH tunnel. The Mac then needs nothing
but SSH.

Choose it when you'd rather keep agents off your own computer, or use the harness from several machines. Keep the
Mac mode when you want agents to work on files on the Mac.

## Install

On the server, after `server/install.sh`, as your normal user, from the repository:

```bash
./server/install-harness.sh          # SKIP_BROWSER=1 / SKIP_SEARCH=1 leave out the browser agent / SearXNG
```

It installs OpenCode 2, `uv`, `jq`, `ripgrep`, the tools in `~/harness/tools` (read-only), the agents, SearXNG in
Docker, Playwright with headless Chromium, and two systemd user services that start at boot:

| Service | Listens on | What it is |
|---|---|---|
| `harness-ctx-proxy` | `127.0.0.1:11435` | the [context proxy](architecture.md#context-proxy) in front of Ollama |
| `harness-opencode` | `127.0.0.1:4096` | `opencode serve`: the API and the web UI |

`~/harness/config/bob-host` contains `local`, which tells the tools (`bob`, `ollama`, `mem`, the MCP tools) that they
run on the server itself: no SSH, no tunnel. Re-running the installer keeps your data. Scheduled jobs become systemd
timers (`systemctl --user list-timers`).

## Use it from a Mac

From this repository on the Mac:

```bash
./server/connect-mac.sh bob          # your SSH host for the server
```

It keeps a tunnel open (launchd agent `local.harness.web-tunnel`) so the web UI is at `http://127.0.0.1:4096`, and
prints a pairing link: open it in the browser (links work once and expire after 5 minutes). `./server/connect-mac.sh --pair bob` prints a new link for
another browser; `--remove` takes the tunnel away. From any other computer:

```bash
ssh -N -L 4096:127.0.0.1:4096 you@server
```

and get a link with `~/.opencode/bin/opencode pair --url http://127.0.0.1:4096` on the server. Never use
`opencode pair --remote`: it publishes the UI on the internet.

## Moving from Mac mode

Copy your data, then install on the server:

```bash
rsync -a --exclude /tools/ --exclude /config/bob-host --exclude '/memory/.index.sqlite*' ~/harness/ you@server:harness/
```

The installer rebuilds the memory index and re-creates the timers of scheduled jobs. Check `~/harness/AGENTS.local.md`
on the server: notes written for the Mac (paths, "this Mac") need rewording. Then remove the Mac side: the launchd
agents `local.harness.*`, `~/harness`, `~/.config/opencode`, and the line in `~/.zshrc`.

## Differences from Mac mode

- Agents' shell, files and browser act on the server. `AGENTS.md` is rewritten for that by the installer.
- Agents run as the user who installed it. Permission rules don't contain a determined model, so if that user has
  passwordless sudo, an agent can get root ([security](security.md#what-an-agent-can-do-mac)). Prefer a user
  without sudo, or turn passwordless sudo off.
- Extra rules ask before `docker`, `systemctl`, `crontab`, `tailscale`, `apt`, `snap`, `pkill` and `killall`
  ([security](security.md#the-server)).
- `notify` sends to ntfy if `~/harness/config/ntfy-url` exists, otherwise writes to
  `~/harness/jobs/logs/notifications.log` (there is no desktop to show it).
- `bob status`, `bob use`, `bob image` work the same; `bob tunnel` has nothing to do; `bob ssh` runs locally.
- `harness-test` runs on the server and checks the systemd services instead of the Mac's launchd jobs.
