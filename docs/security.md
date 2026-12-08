# Security

A single-user setup. The split keeps the server's attack surface small and puts the agents behind permission rules
on the Mac.

## What is reachable

| Machine | Service | Bound to | Protection |
|---|---|---|---|
| server | SSH | all interfaces | key auth (turn off password login if you can) |
| server | Ollama | `127.0.0.1:11434` | not reachable from the network; the Mac uses an SSH tunnel |
| server | Tailscale | tailnet | nothing is served over it by default |
| Mac | tunnel end | `127.0.0.1:11434` | localhost only |
| Mac | SearXNG | `127.0.0.1:8888` | localhost only |

Nothing listens on the network except SSH on the server.

## What an agent can do (Mac)

Agents run commands as your Mac user. Rules in `~/.config/opencode/opencode.json`:

- **Files outside the working folder**: allowed in `~/harness`, `/tmp` and `~/Downloads`; anything else **asks**.
- **Private folders**, always **denied** to the read, edit and shell tools, wherever OpenCode was started: `~/.ssh`,
  `~/.aws`, `~/.gnupg`, `~/.config/gh`, `~/Library/Keychains`, `~/Library/Messages`, `~/Library/Mail`, `~/Library/Cookies`.
  (Rules for folders outside the project don't help when the project *is* your home folder, which is where new terminal
  tabs start. So the `read`/`edit` rules deny each folder in several forms (`~/.ssh/*` as an absolute path, `.ssh/*`
  relative to the project, `*/.ssh/*` and `**/.ssh/**`), and shell commands mentioning `.ssh` are refused.)
- **Shell**: allowed by default. A command naming a path in your home folder (`/Users/you/…`, `~/…`, `$HOME`) **asks**,
  except under `~/harness` and `~/Downloads`: OpenCode 2.x checks only a command's working folder against the folder
  rules, not the paths inside it. (A command naming an allowed path *and* another home path is let through.)
  **Asks** first for `sudo` and `rm -r`/`-rf`/`-fr`/`-R` (anywhere in the command, so also inside `bob ssh '…'` or after a pipe such as `| xargs rm -rf`), `git push`, `osascript`,
  `launchctl`, `defaults write`, `security`, `diskutil`, `shutdown`, `reboot`, and `brew install`/`reinstall`/
  `upgrade`/`uninstall`. **Denied**: `dd`, `mkfs`.
- **Remote folders** (`harness_folder_*`, only if `~/harness/config/remote-folders.json` exists): read, list and write
  files under each configured folder over SSH. The path is resolved on the remote host (symlinks followed) and refused
  if it leaves the folder or touches `.ssh`, `.gnupg`, `.aws` or `.config/gh`; those are also left out of listings.
  Writes are allowed without asking, so only list folders agents may change.
- **Denied OpenCode 2.x tools**: `skill`, `execute` (Code Mode), `websearch` (OpenCode's own search service),
  `automation_*` (agents can't create scheduled automations; use `schedule`) and `opencode_*` (sessions, worktrees).
  `opencode_worktree_remove` stays available to agents that may edit, because OpenCode checks it as `edit`.
- In unattended runs (scheduled jobs, `opencode run`) every **ask** is rejected automatically.

An agent's own limits only hold if it can't delegate: OpenCode's `subagent` tool lets any agent hand work to the
built-in `general` subagent, which has the global rules above. The `researcher` denies `edit`, `shell` and `subagent`.

These are pattern rules, not a sandbox: a command written to avoid the patterns (`cat` through a script, for example)
can still read a file. They stop accidents and casual mistakes by a model, not a determined attacker. For stronger
isolation, run the harness as a separate macOS user.

`harness-test` checks that `sudo`, `rm -rf`, reading your SSH key (also with the home folder as the project) and reading
a file outside the allowed folders are all blocked in unattended runs.

Other things to know:

- The `browser` agent is told never to enter credentials or submit forms. That is a prompt, not enforcement.
- Web pages and search results can contain text aimed at the model (prompt injection). The `researcher` agent has no
  shell and cannot edit files; prefer it for reading untrusted pages.
- The image model has no content filter beyond what it learned.
- The `free` agent uses an abliterated model with refusals removed. Its output is yours to judge.

## The server

- Agents never run there. A plain OpenCode is installed for your own use, with the same kind of rules
  (asks for `sudo`, `rm -r`, `git push`; denies `~/.ssh`, `~/.aws`, `~/.gnupg` and `~/.config/gh` to read, edit
  and shell, also when started in the home folder; denies the OpenCode 2.x extras). Its config is in the 1.x
  format, which both 1.x and 2.x read.
- The Mac logs in with your SSH key, so anything that can use that key on the Mac can run commands on the server.
  The agents' rules deny reading `~/.ssh`, but `bob` and `ssh` commands they run work as you.
- Passwordless sudo on the server is a convenience for you; with agents on the Mac it no longer gives them root
  on the Mac, but an agent that runs `bob ssh` gets a shell on the server.

## Data

- Prompts go only to your server; a `policies` rule (`provider.use` deny `*`, allow `bob`) keeps OpenCode's cloud models out of the list.
- Web searches go through your SearXNG, which forwards them to search engines without your identity.
- Memory is plain Markdown in `~/harness/memory`.
- The context proxy (`127.0.0.1:11435`, localhost only) logs counts and sizes per request, not what was said. With
  `"dump": true` in `config/ctx-proxy.json` (off by default) it keeps the last full request in `jobs/logs/`.
- Secrets created by the installers: the SearXNG key in `~/harness/searxng/settings.yml`, and your own
  `~/harness/config/ntfy-url` if you add one. None of them are in this repository.

## Physical

With `LID_IGNORE=1` the server keeps running with the lid closed and never suspends. Keep it ventilated:
the GPU draws ~90 W under load.
