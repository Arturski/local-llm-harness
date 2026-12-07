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
`OPENCODE_DISABLE_EXTERNAL_SKILLS=1` turns that off (the harness sets it). The status line in OpenCode shows how much
of the window a session uses; a fresh session should start around 9K.

## Every new session is 10 seconds slower than it should be
OpenCode writes each session's title with its `small_model`. With the 35B loaded and `small_model` set to the 9B, a
new session evicted the 35B, loaded the 9B for the title, then loaded the 35B again: ~11 s, every time. The two don't
fit in 12 GB together. Keep `small_model` the same as `model`; `bob use` sets both.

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
answer into the reasoning channel. Fix: `"options": {"reasoningEffort": "none"}` on that model in `opencode.json`
(Ollama maps it to thinking off).

## "Model tried to call unavailable tool 'websearch'"
Small models mistake shell scripts named in the instructions for built-in tools. Expose them as native tools
through an MCP server (`harness/tools/harness-mcp`) instead.

## "permission requested: external_directory (...); auto-rejecting"
OpenCode asks before touching files outside the project, and non-interactive runs (`opencode run`, scheduled jobs)
reject every `ask`. Allow the folders you want in `permission.external_directory`.

## "V2 permissions are not supported by OpenCode V1"
The current docs describe the V2 `permissions` list. OpenCode 1.x needs the `permission` object:
`{"bash": {"*": "allow", "sudo *": "ask"}}`. The web service refuses to start with an invalid config;
run `opencode debug config` to see the error.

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
