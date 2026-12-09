#!/usr/bin/env bash
# harness/install.sh - set up the agent harness on a Mac. The models run on the GPU server (server/install.sh).
#
#   BOB_HOST=user@server ./harness/install.sh
#
# BOB_HOST is how this Mac reaches the server over SSH with a key (test: ssh $BOB_HOST true).
# Options:  SKIP_BROWSER=1  no Playwright browser agent      SKIP_SEARCH=1  no SearXNG (web search)
# Needs: Homebrew, Docker Desktop (for web search), Node.js (for the browser agent). Safe to re-run.
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
H="$HOME/harness"
step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
render() { sed -e "s|__HARNESS__|$H|g" -e "s|__HOME__|$HOME|g" -e "s|__BOB_HOST__|${BOB_HOST:-}|g" \
               -e "s|__PLAYWRIGHT_MCP__|${PW_MCP:-playwright-mcp}|g" "$1"; }

[ "$(uname)" = Darwin ] || { echo "This installer is for macOS."; exit 1; }
if [ -z "${BOB_HOST:-}" ] && [ -s "$H/config/bob-host" ]; then BOB_HOST="$(cat "$H/config/bob-host")"; fi
[ -n "${BOB_HOST:-}" ] || { echo "Set BOB_HOST=user@server (the GPU server you can ssh into with a key)."; exit 1; }

step "Checking SSH to $BOB_HOST"
ssh -o BatchMode=yes -o ConnectTimeout=8 "$BOB_HOST" 'curl -s http://127.0.0.1:11434/api/version' \
  || { echo "Can't reach Ollama on $BOB_HOST over SSH. Set up key login (ssh-copy-id) and server/install.sh first."; exit 1; }
echo

step "Folders and tools (~/harness)"
mkdir -p "$H"/{tools,memory,jobs/logs,bench/results,images,projects,config,tests/results,reviews}
echo "$BOB_HOST" > "$H/config/bob-host"
for f in "$REPO"/tools/*; do
  n="$(basename "$f")"
  [ "$n" = README.md ] && [ -f "$H/tools/README.md" ] && continue    # keep lines agents added
  [ -f "$f" ] || continue
  if [ "$n" = README.md ]; then cp "$f" "$H/tools/$n"; else install -m 0555 "$f" "$H/tools/$n"; fi   # read-only: agents can't rewrite them
done
grep -q '^- `bob`' "$H/tools/README.md" || cat "$REPO/tools/README.md" >> "$H/tools/README.md"
[ -f "$H/bench/tasks.yaml" ] || cp "$REPO/bench/tasks.yaml" "$H/bench/tasks.yaml"
[ -f "$H/memory/MEMORY.md" ] || printf '# Memory index\nOne line per note file. Search with: mem search "question"\n' > "$H/memory/MEMORY.md"
command -v uv >/dev/null || brew install uv          # runs the Python tools that need numpy / pyyaml

step "Tunnel to the model API (launchd, localhost:11434)"
P="$HOME/Library/LaunchAgents/local.harness.bob-tunnel.plist"
mkdir -p "$HOME/Library/LaunchAgents"
render "$REPO/launchd/local.harness.bob-tunnel.plist" > "$P"
launchctl bootout "gui/$(id -u)/local.harness.bob-tunnel" 2>/dev/null || true
if lsof -nP -iTCP:11434 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port 11434 is already in use on this Mac (a local Ollama or an old tunnel). Stop it, then re-run."; exit 1
fi
launchctl bootstrap "gui/$(id -u)" "$P"
for i in $(seq 1 20); do curl -s http://127.0.0.1:11434/api/version >/dev/null && break; sleep 0.5; done
curl -s http://127.0.0.1:11434/api/version && echo "  <- model API reachable through the tunnel"

step "Context proxy (launchd, localhost:11435; OpenCode talks to the models through it)"
P="$HOME/Library/LaunchAgents/local.harness.ctx-proxy.plist"
render "$REPO/launchd/local.harness.ctx-proxy.plist" > "$P"
launchctl bootout "gui/$(id -u)/local.harness.ctx-proxy" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$P"
for i in $(seq 1 20); do curl -s http://127.0.0.1:11435/api/version >/dev/null && break; sleep 0.5; done
curl -s http://127.0.0.1:11435/api/version >/dev/null && echo "context proxy running" || { echo "context proxy didn't start: see $H/jobs/logs/ctx-proxy.err"; exit 1; }

if [ -z "${SKIP_SEARCH:-}" ]; then
  step "SearXNG web search (Docker, localhost:8888)"
  docker info >/dev/null 2>&1 || { echo "Docker Desktop isn't running: start it and re-run (or SKIP_SEARCH=1)."; exit 1; }
  mkdir -p "$H/searxng"
  [ -f "$H/searxng/settings.yml" ] || sed "s|__SEARXNG_SECRET__|$(openssl rand -hex 32)|" "$REPO/searxng/settings.yml" > "$H/searxng/settings.yml"
  docker rm -f searxng >/dev/null 2>&1 || true
  docker run -d --name searxng --restart unless-stopped -p 127.0.0.1:8888:8080 \
    -v "$H/searxng:/etc/searxng" searxng/searxng >/dev/null
fi

if [ -z "${SKIP_BROWSER:-}" ]; then
  step "Browser agent (Playwright MCP + Chromium)"
  command -v npm >/dev/null || brew install node
  npm install -g @playwright/mcp@latest >/dev/null 2>&1
  npx -y playwright install chromium >/dev/null
  PW_MCP="$(npm prefix -g)/bin/playwright-mcp"
fi

step "OpenCode config (~/.config/opencode)"
[ -x "$HOME/.opencode/bin/opencode" ] || { echo "Install OpenCode first: https://opencode.ai (then re-run)"; exit 1; }
C="$HOME/.config/opencode"; mkdir -p "$C/agents" "$C/commands"
[ -f "$C/opencode.json" ] && cp "$C/opencode.json" "$C/opencode.json.bak.$(date +%s)"
render "$REPO/opencode/opencode.json" > "$C/opencode.json"
if [ -n "${SKIP_BROWSER:-}" ]; then
  python3 - "$C/opencode.json" <<'PY'
import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["mcp"]["servers"].pop("pw", None); json.dump(d, open(p, "w"), indent=2)
PY
fi
# keep the model chosen with `bob use` (default and title model are the same, so new sessions don't swap models)
[ -s "$H/config/active-model" ] || echo "qwen3.6:35b" > "$H/config/active-model"
python3 - "$C/opencode.json" "$(cat "$H/config/active-model")" <<'PY'
import json, sys; p, m = sys.argv[1:]; d = json.load(open(p))
d["providers"]["bob"]["models"].setdefault(m, {"name": m, "capabilities": {"input": ["text", "image"], "output": ["text"]}, "limit": {"context": 32768, "output": 4096}})
ref = {"providerID": "bob", "model": m}
d["model"] = ref; d.setdefault("agents", {}).setdefault("title", {})["model"] = ref
json.dump(d, open(p, "w"), indent=2)
PY
render "$REPO/opencode/AGENTS.md" > "$C/AGENTS.md"
# machine-specific context (other hosts, shares, devices) stays out of the repo: append ~/harness/AGENTS.local.md if present
[ -s "$H/AGENTS.local.md" ] && { echo; cat "$H/AGENTS.local.md"; } >> "$C/AGENTS.md"
for f in "$REPO"/opencode/agents/*.md; do
  [ -n "${SKIP_BROWSER:-}" ] && [ "$(basename "$f")" = browser.md ] && continue
  render "$f" > "$C/agents/$(basename "$f")"
done
for f in "$REPO"/opencode/commands/*.md; do render "$f" > "$C/commands/$(basename "$f")"; done
# OpenCode 2.x runs agents in a background service that caches agent and command files: restart it to load these
"$HOME/.opencode/bin/opencode" service status >/dev/null 2>&1 && "$HOME/.opencode/bin/opencode" service restart >/dev/null 2>&1 || true

step "Shell (~/.zshrc)"
cp "$REPO/shell.zsh" "$H/shell.zsh"
grep -q 'harness/shell.zsh' "$HOME/.zshrc" 2>/dev/null || printf '\n# agent harness\n[ -f ~/harness/shell.zsh ] && . ~/harness/shell.zsh\n' >> "$HOME/.zshrc"

step "Memory index"
HARNESS_HOME="$H" "$H/tools/mem" sync || echo "(memory index will build on first use)"

step "Done"
cat <<MSG
Open a new terminal, then:  harness-help
Check everything:           harness-test        (about 15 minutes; uses the GPU on $BOB_HOST)
MSG
