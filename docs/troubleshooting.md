# Troubleshooting and lessons learned

Problems hit while building this, and their fixes.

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
through an MCP server (`tools/bob-mcp`) instead.

## "permission requested: external_directory (...); auto-rejecting"
OpenCode asks before touching files outside the project, and non-interactive runs (`opencode run`, scheduled jobs)
reject every `ask`. Allow the folders you want in `permission.external_directory`.

## "V2 permissions are not supported by OpenCode V1"
The current docs describe the V2 `permissions` list. OpenCode 1.x needs the `permission` object:
`{"bash": {"*": "allow", "sudo *": "ask"}}`. The web service refuses to start with an invalid config;
check `journalctl -u opencode-web`.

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

## `npm install -g` fails with EACCES
Install into your home folder: `npm config set prefix ~/.npm-global`.

## Killing a process kills your SSH session
`pkill -f "<pattern>"` also matches the shell running the command, if its command line contains the pattern.
Use `pgrep` first, or a pattern that can't match itself.
