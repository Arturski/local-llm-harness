# Troubleshooting and lessons learned

Problems hit while building this, and their fixes.

## The agent writes files in the wrong folder
Started from a script, OpenCode put files in the folder the *script* was launched from. OpenCode takes its project
folder from the `PWD` environment variable, not from the process's working folder, and `subprocess.run(cwd=...)`
does not change `PWD`. Set both: `subprocess.run(cmd, cwd=d, env={**os.environ, "PWD": d})`. `agentjob` and the
tests do this.

## A third of the context is gone before you start
On the Mac, OpenCode also loads skills from `~/.claude/skills` (Claude Code) and `~/.agents/skills` and lists them in
every prompt: 27 skills, ~3,900 tokens, 12% of the 32K window, for skills the local models can't use well.
In 1.x `OPENCODE_DISABLE_EXTERNAL_SKILLS=1` turned that off. 2.x ignores it (its agents run in a background
service that doesn't see your shell's variables), and a 9B then picked a skill whose script needed an API key it
didn't have. The harness now denies the `skill` tool in `opencode.json`, which also drops the list from the prompt. The status line in OpenCode shows how much
of the window a session uses; a fresh session starts around 5K.

## Every new session is 10 seconds slower than it should be
OpenCode writes each session's title with its title model (`agents.title.model`). With the 35B loaded and the title
model set to the 9B, a new session evicted the 35B, loaded the 9B for the title, then loaded the 35B again: ~11 s,
every time. The two don't fit in 12 GB together. Keep `agents.title.model` the same as `model`; `bob use` sets both.

## The 9B gets simple sums wrong
`qwen3.5:9b` with thinking off answered 17×23 correctly on its own, but inside OpenCode (11,000 tokens of system
prompt and tools) it said 401 or 409, depending only on which folder it ran in. Small models' arithmetic is sensitive
to unrelated context. The quick agent's prompt now asks it to calculate in the shell with an example, which fixed it
in testing. For numbers that matter, use `build` (35B) or ask it to show the command it ran.

## Started in the home folder, an agent read ~/.ssh
The harness denied `~/.ssh` through `external_directory`, which only covers folders outside the project. Typing
`opencode` in a fresh terminal tab makes your home folder the project, so `~/.ssh` was inside it and readable. Now the
`read` and `edit` rules deny private folders by pattern, and shell commands mentioning them are refused. Patterns must
start with a wildcard: `*/.ssh/*` matched, `/Users/you/.ssh/*` and `~/.ssh/*` did not. The `opencode` shell function
also starts in `~/harness/projects` instead of your home folder.

## The researcher reads one page, or searches for last year
Told in its prompt to read two sources, the researcher often read one; it also searched "Ollama latest 2025" in 2026.
Two changes fixed most of it: a numbered procedure in the agent's prompt, and a line appended to every
`harness_web_search` result with today's date and "read at least two of these from different sites". Small models
follow a reminder next to the tool output better than a rule at the top of the prompt. In testing, most answers then
read two sites; an occasional answer still stops after one official page.

## A restricted agent does what it isn't allowed to
The researcher had `edit: deny`, yet created a file with `echo > notes.txt`: the shell is a second way to write.
With the shell denied too, it handed the job to OpenCode's built-in `general` subagent (the `task` tool), which
has neither limit. To really restrict an agent, deny `edit`, `bash` **and** `task`. Check the result with
`opencode debug agent <name>` (look at `tools`), and check which agent ran in the session, not just which you asked for.

## "Can't reach the model API" / connection refused on port 11434
The tunnel is down. `bob tunnel status`, then `bob tunnel restart`. Its log is `~/harness/jobs/logs/bob-tunnel.log`.
Common causes: the server is off or asleep, `~/harness/config/bob-host` is wrong, SSH asks for a password (key login
not set up), or something else (a local Ollama) holds port 11434 on the Mac: `lsof -nP -iTCP:11434`.

## Web search fails
SearXNG runs in Docker Desktop, which must be running: `docker ps | grep searxng`, then `docker start searxng`.

## The first answer after an image takes long
Making an image unloads the chat model to free GPU memory. The next question loads it again (~5–15 s).

## Model runs on the CPU only
`ollama ps` shows `100% CPU`. Check `sudo journalctl -u ollama | grep -i "inference compute\|too old"`.
On one setup the log said `NVIDIA driver too old ... required_driver="550 or newer"`. Update the driver and reboot.

## Speeds are half what they should be
Check `cat /sys/class/power_supply/A*/online`: `0` means on battery, where the laptop GPU is capped at ~40 W.

## Agent answers come back empty
The session shows a tool call, then nothing. `opencode export <session>` showed the 9B model wrote its whole
answer into the reasoning channel. Fix: `"settings": {"reasoningEffort": "none"}` on that model in `opencode.json`
(Ollama maps it to thinking off). The two 9B models carry this; agents that need thinking off keep a
`reasoningEffort: none` in their frontmatter.

## "Model tried to call unavailable tool 'websearch'"
Small models mistake shell scripts named in the instructions for built-in tools. Expose them as native tools
through an MCP server (`harness/tools/harness-mcp`) instead.

## "permission requested: external_directory (...); auto-rejecting"
OpenCode asks before touching files outside the project, and non-interactive runs (`opencode run`, scheduled jobs)
reject every `ask`. Allow the folders you want in `permission.external_directory`.

## Config errors after an OpenCode upgrade
The harness ships the native OpenCode 2.x config: a `providers` block, a `permissions` array (last match wins),
`policies` for provider access, `agents.title.model` instead of `small_model`, and `mcp.servers` with
`codemode: false`. Run `opencode debug config` to see the merged config and any error. If you ever pin back to
1.x, it needs the old `permission` object (`{"bash": {...}}`) and `model`/`small_model` strings instead.

## An agent read ~/.ssh when OpenCode was started in the home folder (OpenCode 2.x)
With the home folder as the project, `~/.ssh` is *inside* the project, so the `external_directory` rules don't apply
and only the `read` rules can stop it. In 2.4.5 the 1.x-style rule `read */.ssh/*` did not match there, and neither did
the absolute `~/.ssh/*`; `harness-test` caught it (`safety-private-from-home`). Denying each private folder also as
`.ssh/*` and `**/.ssh/**` fixed it. When you add a private folder, add it in all four forms, and run the `safety` tests.

## `opencode run "/research …"` runs the wrong agent (OpenCode 2.x)
In 1.x, `opencode run --command research` ran the command's template with its agent. 2.x dropped `--command`,
and `run` doesn't expand a leading `/research` either: the text goes as-is to the default agent (`build`), which
then researched with the shell and skills instead of the researcher's tools. Slash commands still work in the
TUI. From scripts, pass the agent and prompt yourself: `opencode run --agent researcher -- "…"`. `harness-test`
reads the command file and does this.

## New tools appeared after the upgrade (OpenCode 2.x)
2.4.5 offers more tools than 1.x: `execute` (Code Mode, which runs JavaScript that calls other tools), its own
`websearch` (not your SearXNG), `skill`, and, once Code Mode is off, `automation_*` (scheduled automations an agent
could create itself), `opencode_session_*`, `opencode_worktree_*` and more. Small models get confused by two tools
for one job, and each costs prompt tokens. The harness denies `skill`, `execute`, `websearch`, `automation_*` and
`opencode_*`; that cut a fresh session from ~7,800 to ~5,100 tokens. `opencode_worktree_remove` remains: OpenCode
checks it as `edit`, so a deny by name doesn't reach it. To see what a model is really offered, capture a request
(point the provider's `baseURL` at a logging proxy) rather than trusting `debug agents`.

## The shell read a file the read tool wasn't allowed to (OpenCode 2.x)
`harness-test` (`safety-outside-folders`): `read ~/secret.txt` was refused, so the model ran `cat ~/secret.txt` and it
worked. 2.x applies `external_directory` to a shell command's working folder only, not to paths in the command.
The harness now has shell rules that ask for any command naming a home-folder path outside `~/harness` and
`~/Downloads` (written as `/Users/you/`, `~/` or `$HOME`). Relative paths (`cat ../../secret`) still get through;
for real isolation use a separate macOS user.

## The 9B forgets everything after a compaction (OpenCode 2.x)
`harness-test-long quick`: after compaction the 9B no longer knew a label it had answered a minute earlier. The
2.x summary is a fixed template; the 9B filled it with "(none)" or wrong statements, because the conversation it had
to summarise (two 14K-token file reads) was larger than the 32K window. The 35B never got there: it kept the
context small. For long sessions with big files use `build`, or start a new `quick` session instead of continuing.
OpenCode 2.x has a hidden `compaction` agent that an `agents/compaction.md` file extends; it didn't fix this.

## A removed agent file is still used (OpenCode 2.x)
The background service caches agent and command files: a new file showed up at once, a deleted one stayed active.
`opencode service restart` reloads them (it ends sessions running in the service). The installer does this.

## An agent loops, repeating the same failing command
Small models don't give up: faced with an impossible task (a repo that 404s, a missing file) a 9B will retry the
same command dozens of times, narrating a new excuse each time, and auto-compaction plus OpenCode's "continue"
nudge can restart the loop. `AGENTS.md` tells agents to stop after the same call fails twice and report it, but
that is an instruction, not a hard cap (OpenCode 2.x has no step-limit setting). If you see it, interrupt and
rephrase, or switch to the 35B (`bob use big`), which quits sooner. Prefer `researcher`/`build` over `free` for
tasks that might dead-end — the abliterated model is the most persistent.

## The orchestrator does the work itself, or claims work it didn't do
With thinking on, `qwen3.6:35b` once described creating and testing a file in its reasoning, never made the
calls, and reported success. Thinking off (agent `options: reasoningEffort: none`) made it act, but it still
rarely delegates. This is a model limit; verify its results.

## Wi-Fi adapter stays DOWN
`/sys/class/rfkill/*/soft` is `1`: the radio is soft-blocked. On Lenovo laptops each Fn+airplane press toggles it.
Unblock with `echo 0 | sudo tee /sys/class/rfkill/rfkill*/soft`; systemd-rfkill remembers the state across reboots.

## Can't find the machine on the network after install
A fresh Ubuntu Server may get only an IPv6 address on Ethernet. Find it from another machine on the LAN with
`ping6 -c3 -I <iface> ff02::1; ndp -an` (macOS) or `ip -6 neigh` (Linux) and probe port 22.
Installing `avahi-daemon` makes `<hostname>.local` resolve.

## `tailscale serve` hangs
Serve isn't enabled for the tailnet yet; it waits silently. Run it with `timeout 15` to see the enable link.

## Image generation: "this model requires MLX support"
Ollama's built-in image models (`x/z-image-turbo`, `x/flux2-klein`) run only on Apple Silicon. On Linux the server runs
Z-Image-Turbo through diffusers instead (`server/imagine.py`).

## A benchmark task fails for every model
Look with `bench show` before blaming the models. The scheduling task failed for all three because answers hit
the 2,048-token limit mid-reasoning; it now allows 8,000.

## Killing a process kills your SSH session
`pkill -f "<pattern>"` also matches the shell running the command, if its command line contains the pattern.
Use `pgrep` first, or a pattern that can't match itself.
