#!/usr/bin/env bash
# server/install-harness.sh - run the whole harness on the GPU server instead of a Mac.
#
# OpenCode (as a background service with its web UI), the context proxy, the tools, memory, web search (SearXNG) and
# the browser agent all run here, next to the models. You use it from a browser on another machine through an SSH
# tunnel: nothing listens beyond localhost. Run after server/install.sh, as your normal user, from the repository:
#   ./server/install-harness.sh
# Options:  SKIP_BROWSER=1  no Playwright browser agent      SKIP_SEARCH=1  no SearXNG
# Safe to re-run: it keeps ~/harness data (memory, projects, jobs, images, config).
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
HR="$REPO/harness"
H="$HOME/harness"
OC="$HOME/.opencode/bin/opencode"
WEB_PORT="${WEB_PORT:-4096}"
# automatic updates hold apt's lock for a while after boot: wait for them, then let apt itself wait up to 15 minutes
wait_apt() { while pgrep -f '/usr/bin/unattended-upgrade|apt.systemd.daily' >/dev/null; do sleep 5; done; }
export APT_CONFIG="$(mktemp)"; echo 'DPkg::Lock::Timeout "900";' > "$APT_CONFIG"
step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
render() { sed -e "s|__HARNESS__|$H|g" -e "s|__HOME__|$HOME|g" -e "s|__PLAYWRIGHT_MCP__|${PW_MCP:-playwright-mcp}|g" "$1"; }

[ "$(uname)" = Linux ] || { echo "This installer is for the Linux server (harness/install.sh is for a Mac)."; exit 1; }
[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not root."; exit 1; }
curl -s http://127.0.0.1:11434/api/version >/dev/null || { echo "Ollama isn't answering on 127.0.0.1:11434: run server/install.sh first."; exit 1; }

step "Packages"
wait_apt
sudo APT_CONFIG="$APT_CONFIG" DEBIAN_FRONTEND=noninteractive apt-get install -y -qq jq ripgrep python3-venv >/dev/null
export PATH="$HOME/.local/bin:$HOME/.opencode/bin:$PATH"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh -s -- --quiet   # runs the Python tools that need numpy
loginctl enable-linger "$USER" 2>/dev/null || sudo loginctl enable-linger "$USER"             # user services run without a login

step "OpenCode 2"
case "$("$OC" --version 2>/dev/null)" in
  *v2.*|2.*) "$OC" --version ;;
  *) curl -fsSL https://opencode.ai/v2/install | bash -s -- --no-modify-path ;;
esac

step "Folders and tools (~/harness)"
mkdir -p "$H"/{tools,memory,jobs/logs,bench/results,images,projects,config,tests/results,reviews}
echo local > "$H/config/bob-host"                 # tells the tools they run on the server itself
for f in "$HR"/tools/*; do
  n="$(basename "$f")"
  [ -f "$f" ] || continue
  if [ "$n" = README.md ]; then
    [ -f "$H/tools/README.md" ] || cp "$f" "$H/tools/README.md"          # keep lines agents added
  else
    install -m 0555 "$f" "$H/tools/$n"                                     # read-only: agents can't rewrite them
  fi
done
grep -q '^- `bob`' "$H/tools/README.md" || cat "$HR/tools/README.md" >> "$H/tools/README.md"
grep -q ctx-proxy "$H/tools/README.md" || grep ctx-proxy "$HR/tools/README.md" >> "$H/tools/README.md"
[ -f "$H/bench/tasks.yaml" ] || cp "$HR/bench/tasks.yaml" "$H/bench/tasks.yaml"
[ -f "$H/memory/MEMORY.md" ] || printf '# Memory index\nOne line per note file. Search with: mem search "question"\n' > "$H/memory/MEMORY.md"
grep -q 'harness/tools' "$HOME/.bashrc" || printf '\n# agent harness\nexport PATH="$HOME/harness/tools:$HOME/.opencode/bin:$HOME/.local/bin:$PATH"\n' >> "$HOME/.bashrc"

UD="$HOME/.config/systemd/user"; mkdir -p "$UD"
step "Context proxy (systemd user unit, 127.0.0.1:11435)"
cat > "$UD/harness-ctx-proxy.service" <<EOF
[Unit]
Description=harness context proxy (OpenCode -> Ollama)
After=network.target

[Service]
ExecStart=/usr/bin/python3 $H/tools/ctx-proxy
Environment=HARNESS_HOME=$H
Restart=always
RestartSec=3
StandardError=append:$H/jobs/logs/ctx-proxy.err

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable --now harness-ctx-proxy.service >/dev/null
systemctl --user restart harness-ctx-proxy.service
for i in $(seq 1 20); do curl -s http://127.0.0.1:11435/api/version >/dev/null && break; sleep 0.5; done
curl -s http://127.0.0.1:11435/api/version >/dev/null && echo "context proxy running" || { echo "context proxy didn't start: $H/jobs/logs/ctx-proxy.err"; exit 1; }

if [ -z "${SKIP_SEARCH:-}" ]; then
  step "SearXNG web search (Docker, 127.0.0.1:8888)"
  systemctl is-active --quiet docker || sudo systemctl enable --now docker >/dev/null 2>&1
  D=docker; docker info >/dev/null 2>&1 || D="sudo docker"     # until you log in again after joining the docker group
  id -nG | grep -qw docker || sudo usermod -aG docker "$USER"
  mkdir -p "$H/searxng"
  [ -f "$H/searxng/settings.yml" ] || sed "s|__SEARXNG_SECRET__|$(openssl rand -hex 32)|" "$HR/searxng/settings.yml" > "$H/searxng/settings.yml"
  $D rm -f searxng >/dev/null 2>&1 || true
  $D run -d --name searxng --restart unless-stopped -p 127.0.0.1:8888:8080 -v "$H/searxng:/etc/searxng" searxng/searxng >/dev/null
  echo "searxng started"
fi

if [ -z "${SKIP_BROWSER:-}" ]; then
  step "Browser agent (Playwright MCP + headless Chromium)"
  npm install -g --prefix "$HOME/.local" @playwright/mcp@latest >/dev/null 2>&1
  wait_apt
  sudo env PATH="$PATH" APT_CONFIG="$APT_CONFIG" npx -y playwright install-deps chromium >/dev/null 2>&1 || echo "(couldn't install Chromium's system libraries; the browser agent may fail)"
  npx -y playwright install chromium >/dev/null
  PW_MCP="$HOME/.local/bin/playwright-mcp"
fi

step "OpenCode config (~/.config/opencode)"
C="$HOME/.config/opencode"; mkdir -p "$C/agents" "$C/commands"
[ -f "$C/opencode.json" ] && cp "$C/opencode.json" "$C/opencode.json.bak.$(date +%s)"
render "$HR/opencode/opencode.json" > "$C/opencode.json"
if [ -n "${SKIP_BROWSER:-}" ]; then
  python3 - "$C/opencode.json" <<'PY'
import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["mcp"]["servers"].pop("pw", None); json.dump(d, open(p, "w"), indent=2)
PY
fi
[ -s "$H/config/active-model" ] || echo "qwen3.6:35b" > "$H/config/active-model"
python3 - "$C/opencode.json" "$(cat "$H/config/active-model")" <<'PY'
import json, sys; p, m = sys.argv[1:]; d = json.load(open(p))
d["providers"]["bob"]["models"].setdefault(m, {"name": m, "capabilities": {"input": ["text", "image"], "output": ["text"]}, "limit": {"context": 32768, "output": 4096}})
d["providers"]["bob"]["name"] = "bob (local models via the context proxy)"
ref = {"providerID": "bob", "model": m}
d["model"] = ref; d.setdefault("agents", {}).setdefault("title", {})["model"] = ref
json.dump(d, open(p, "w"), indent=2)
PY
# AGENTS.md is written for the Mac; on the server the agents' tools act on the server itself
render "$HR/opencode/AGENTS.md" | python3 -c '
import sys
s = sys.stdin.read()
rep = [
  ("# Harness (this Mac + the GPU server \"bob\")", "# Harness (on the GPU server \"bob\")"),
  ("You run in OpenCode on the user'"'"'s Mac. The models run on a GPU server (bob). Your tools (shell, files, browser) act on\nthis Mac.",
   "You run in OpenCode on the GPU server bob, next to the models; the user reaches you from a browser. Your tools\n(shell, files, browser) act on bob."),
  ("- This is the user'"'"'s personal Mac. Stay out of their personal files (mail, messages, photos, documents, keychains)\n  unless they point you at something. Never change system settings.",
   "- bob is the user'"'"'s model server: keep Ollama, Docker, Tailscale and the harness services running, and never change\n  system settings. Stay out of the user'"'"'s other folders unless they point you at something."),
  ("For facts about this Mac or bob,", "For facts about bob,"),
  ("- `ollama` runs Ollama'"'"'s CLI on bob.", "- `ollama` is Ollama'"'"'s CLI."),
  (" `bob ssh <command>` runs a command on bob.", ""),
]
for a, b in rep:
    if a not in s: sys.exit("AGENTS.md changed; update install-harness.sh: " + a[:60])
    s = s.replace(a, b)
sys.stdout.write(s)' > "$C/AGENTS.md"
[ -s "$H/AGENTS.local.md" ] && { echo; cat "$H/AGENTS.local.md"; } >> "$C/AGENTS.md"
for f in "$HR"/opencode/agents/*.md; do
  [ -n "${SKIP_BROWSER:-}" ] && [ "$(basename "$f")" = browser.md ] && continue
  render "$f" > "$C/agents/$(basename "$f")"
done
for f in "$HR"/opencode/commands/*.md; do render "$f" > "$C/commands/$(basename "$f")"; done

step "OpenCode service and web UI (127.0.0.1:$WEB_PORT)"
"$OC" service set hostname 127.0.0.1 >/dev/null
"$OC" service set port "$WEB_PORT" >/dev/null
"$OC" service set env PATH "$H/tools:$HOME/.opencode/bin:$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin" >/dev/null
"$OC" service set env HARNESS_HOME "$H" >/dev/null
"$OC" service set env OPENCODE_DISABLE_EXTERNAL_SKILLS 1 >/dev/null
"$OC" service stop >/dev/null 2>&1 || true            # a copy started by hand wouldn't survive a reboot: systemd runs it
cat > "$UD/harness-opencode.service" <<EOF
[Unit]
Description=OpenCode server and web UI for the harness (127.0.0.1:$WEB_PORT)
After=network.target harness-ctx-proxy.service

[Service]
ExecStart=$OC serve --service
Environment=PATH=$H/tools:$HOME/.opencode/bin:$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin
Environment=HARNESS_HOME=$H
Environment=OPENCODE_DISABLE_EXTERNAL_SKILLS=1
WorkingDirectory=$H/projects
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable harness-opencode.service >/dev/null
systemctl --user restart harness-opencode.service
for i in $(seq 1 30); do curl -s -o /dev/null "http://127.0.0.1:$WEB_PORT/" && break; sleep 1; done
curl -s -o /dev/null "http://127.0.0.1:$WEB_PORT/" && echo "web UI answering on 127.0.0.1:$WEB_PORT" || echo "web UI not answering yet: $OC service status"

step "Memory index"
HARNESS_HOME="$H" "$H/tools/mem" sync || echo "(memory index will build on first use)"
# re-create the timers of jobs copied from another machine (a job folder from a Mac becomes ~/harness/projects)
PATH="$H/tools:$PATH" python3 - "$H" <<'PY'
import json, os, subprocess, sys
from pathlib import Path
H = Path(sys.argv[1])
for f in sorted((H / "jobs").glob("*.job")):
    j = json.loads(f.read_text())
    d = j.get("dir") or str(H / "projects")
    if not Path(d).is_dir():
        d = str(H / "projects")
    subprocess.run(["schedule", "add", f.stem, j["when"], j["agent"], j["prompt"], d])
PY

step "Done"
cat <<MSG
Use it from a Mac (from this repository there):  ./server/connect-mac.sh <ssh host of this machine>
  It keeps an SSH tunnel open and prints a pairing link for http://127.0.0.1:$WEB_PORT. Nothing here is exposed.
Elsewhere:  ssh -N -L $WEB_PORT:127.0.0.1:$WEB_PORT $(id -un)@<this machine>, then open the link from
  $OC pair --url http://127.0.0.1:$WEB_PORT      (run here)
Check everything here:  harness-test
MSG
