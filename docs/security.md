# Security

This is a single-user setup that favours capability. Know what you are trading.

## What is reachable

| Service | Port | Bound to | Protection |
|---|---|---|---|
| SSH | 22 | all interfaces | key auth (disable passwords if you can) |
| OpenCode web UI | 4096 | all interfaces | HTTP basic auth, one password |
| ntfy | 8090 | all interfaces | unguessable topic name, no auth |
| Ollama | 11434 | localhost | none; reach it via SSH tunnel |
| SearXNG | 8888 | localhost | none |
| Hub | 8100 | localhost | web password or API token on every request |
| Tailscale HTTPS | 443, 8443, 10000 | tailnet only | Tailscale identity + the same password / topic |

On the home network, ports 4096 and 8090 use plain HTTP, so the web password crosses Wi-Fi unencrypted.
Over Tailscale it is encrypted. To allow only Tailscale, bind the web UI to `127.0.0.1` in
`opencode-web.service` and publish ntfy on `127.0.0.1:8090`; the `tailscale serve` addresses keep working.

## What an agent can do

- Agents run shell commands as your user. Permission rules in `opencode.json`:
  - `ask` (rejected automatically in unattended jobs): `sudo *`, `rm -r *`, `rm -rf *`, `git push *`, `shutdown *`, `reboot*`
  - `deny`: `dd *`, `mkfs*`, reading `~/.ssh/*` and the web password files
  - everything else is allowed, including reading and writing outside the project folder.
- These are pattern rules, not a sandbox. A command can be written in a way that does not match a pattern.
- **Passwordless sudo**: if your user has it (the reference machine does), anything that gets past the rules
  has root. Safer: run the harness as a separate user without sudo, or keep sudo password-protected.
- The `browser` agent is told never to enter credentials or submit forms. That is a prompt, not enforcement.
- The hub's voice tab sends what you say to the agent you pick, with that agent's full tool access.
  Speech recognition can mishear; pick `researcher` (cannot edit) when that matters.
- The image model has no content filter beyond what the model itself learned.
- The `free` agent uses an abliterated model with refusals removed. Its output is yours to judge.

## Data

- Everything stays on the machine: models, memory, search queries (SearXNG forwards them to search
  engines without your identity), notifications.
- `enabled_providers: ["ollama"]` keeps OpenCode's cloud models out of the model list.
- Secrets created by the installer, all `chmod 600`: `~/.config/opencode/web-password`,
  `~/.config/opencode/web.env`, `~/.config/ntfy-topic`, `~/searxng/settings.yml` (secret key),
  `~/.config/bob-hub/token` (hub API token, created on first start).
  None of them are in this repository.

## Physical

With `LID_IGNORE=1` the laptop keeps running with the lid closed and never suspends. Keep it ventilated:
the GPU draws ~90 W under load.
