#!/usr/bin/env bash
# client/install.sh - set up the Pi coding agent on a Mac, with the models served by another machine.
#   ./client/install.sh user@server      first run: the SSH address of the model server (key login must work)
#   ./client/install.sh                  later runs: reuses the saved address
# Installs:  an SSH tunnel kept open by launchd (this Mac's 127.0.0.1:11435 -> the server's context proxy,
#            127.0.0.1:3300 -> the server's Langfuse), Pi itself (private copy under ~/.local/share/pi-host),
#            the sandbox image, and these commands in ~/.local/bin:  pi (in Docker),  pi-host (direct),
#            pi-team (the expert profiles and the task runner; see docs/agent-library.md)  and
#            pagecheck (opens a web page headlessly; Pi's check_page tool uses it, and so can you).
# Safe to re-run. Remove with ./client/uninstall.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CONF="$HOME/.config/local-llm"; BIN="$HOME/.local/bin"; PREFIX="$HOME/.local/share/pi-host"
LABEL="local.llm.tunnel"; PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
# Which client extensions to switch on. Tool extensions add prompt text; lean-context trims old conversation content.
#   PI_EXTENSIONS="check-page tasks connection-safety lean-context notes" ./client/install.sh   to choose; re-run to change
EXTENSIONS="${PI_EXTENSIONS:-check-page tasks connection-safety lean-context code-lookup memory}"
step() { printf '\n==> %s\n' "$*"; }

mkdir -p "$CONF" "$BIN" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
if [ $# -ge 1 ]; then (umask 077; printf '%s\n' "$1" > "$CONF/server-host"); fi
[ -s "$CONF/server-host" ] || { echo "usage: $0 user@server" >&2; exit 2; }
HOST="$(cat "$CONF/server-host")"

step "SSH tunnel to the model server"
ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST" 'curl -fsS -o /dev/null http://127.0.0.1:11435/api/version' \
  || { echo "cannot reach the context proxy on the server (run proxy/install.sh there first)" >&2; exit 1; }
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>/usr/bin/ssh</string><string>-N</string>
    <string>-o</string><string>BatchMode=yes</string>
    <string>-o</string><string>ExitOnForwardFailure=yes</string>
    <string>-o</string><string>ServerAliveInterval=15</string>
    <string>-o</string><string>ServerAliveCountMax=3</string>
    <string>-L</string><string>127.0.0.1:11435:127.0.0.1:11435</string>
    <string>-L</string><string>127.0.0.1:3300:127.0.0.1:3000</string>
    <string>-L</string><string>127.0.0.1:8090:127.0.0.1:8090</string>
    <string>-L</string><string>127.0.0.1:8091:127.0.0.1:8091</string>
    <string>$HOST</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/local-llm-tunnel.log</string>
</dict></plist>
PL
chmod 600 "$PLIST"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
for _ in $(seq 1 20); do curl -fsS -o /dev/null http://127.0.0.1:11435/api/version 2>/dev/null && break; sleep 1; done
curl -fsS -o /dev/null http://127.0.0.1:11435/api/version && echo "models: http://127.0.0.1:11435   traces: http://localhost:3300"

step "Pi on this machine (pi-host)"
npm install -g --prefix "$PREFIX" --ignore-scripts --no-fund --no-audit --loglevel=error @earendil-works/pi-coding-agent
VER="$("$PREFIX/bin/pi" --version 2>/dev/null | tail -1)"
cat > "$BIN/pi-host" <<SH
#!/usr/bin/env bash
# pi-host - the Pi coding agent directly on this machine, with your whole account. Use pi for the sandboxed one.
export PI_OFFLINE="\${PI_OFFLINE:-1}"
export TEAM="\${TEAM:-\$HOME/.pi/agent/team}"
exec "$PREFIX/bin/pi" "\$@"
SH
chmod +x "$BIN/pi-host"

step "Settings"
install_agent() {   # $1 = agent folder, $2 = how that side reaches this Mac's 127.0.0.1
  mkdir -p "$1"
  for f in models.json settings.json; do
    [ -f "$1/$f" ] && ! cmp -s <(sed "s/@HOST@/$2/" "$HERE/agent/$f") "$1/$f" && cp "$1/$f" "$1/$f.bak"
    sed "s/@HOST@/$2/" "$HERE/agent/$f" > "$1/$f"
  done
  mkdir -p "$1/extensions"                                      # tools added to Pi; see docs/extensions.md
  for f in "$HERE"/agent/extensions/*.ts; do
    n="$(basename "$f" .ts)"
    case " $EXTENSIONS " in *" $n "*) cp "$f" "$1/extensions/";; *) rm -f "$1/extensions/$n.ts";; esac
  done
  # The expert profiles, their skills and tools (pi-team). Plain pi does not load any of this, so it costs no context.
  # research.json (where the search tool looks: an offline collection or a search server) is yours and is kept.
  keep=""; [ -f "$1/team/research.json" ] && keep="$(cat "$1/team/research.json")"
  rm -rf "$1/team"; cp -R "$HERE/agent/team" "$1/team"
  mkdir -p "$1/team/extensions"; cp "$HERE"/agent/extensions/*.ts "$1/team/extensions/"
  [ -n "$keep" ] && printf '%s\n' "$keep" > "$1/team/research.json"
  find "$1/team" -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
}
install_agent "$HOME/.pi/agent" 127.0.0.1
install_agent "$HOME/.pi/sandbox-agent" host.docker.internal
python3 - "$HOME/.pi/agent/settings.json" "$PREFIX" <<'PY'
import json, sys
p, prefix = sys.argv[1:3]; s = json.load(open(p))
s["selfUpdateCommand"] = ["npm", "install", "-g", "--prefix", prefix, "--ignore-scripts", "{installSpec}"]
json.dump(s, open(p, "w"), indent=2); open(p, "a").write("\n")
PY
echo "~/.pi/agent (pi-host) and ~/.pi/sandbox-agent (pi); extensions on: $EXTENSIONS"

step "Sandbox image (pi)"
if docker info >/dev/null 2>&1; then
  docker build -q -t pi-sandbox --build-arg "PI_VERSION=${VER:-latest}" -f "$HERE/Dockerfile.pi" "$HERE" >/dev/null && echo "pi-sandbox built (Pi ${VER:-latest})"
else
  echo "Docker is not running: start Docker Desktop and run this script again to build the sandbox"
fi
# PI_TOOLS=1 also builds pi-sandbox:tools: numpy, pandas, scipy, scikit-learn, Semgrep with its standard rules, Bandit
# and gitleaks (about 1.1 GB more on disk). The data-scientist and security profiles use it when it exists.
if [ "${PI_TOOLS:-0}" = 1 ] && docker image inspect pi-sandbox >/dev/null 2>&1; then
  docker build -q -t pi-sandbox:tools -f "$HERE/Dockerfile.tools" "$HERE" >/dev/null && echo "pi-sandbox:tools built"
fi
install -m 0755 "$HERE/pi" "$BIN/pi"
install -m 0755 "$HERE/team" "$BIN/pi-team"                               # expert profiles and the task runner
install -m 0755 "$HERE/pagecheck" "$BIN/pagecheck"     # for pi-host; the sandbox image carries its own copy and browser
install -m 0755 "$HERE/playbook" "$BIN/pi-playbook"                        # review the lessons Pi keeps
install -m 0755 "$HERE/memory-consolidate" "$BIN/pi-memory-consolidate"    # propose tidy-ups of Pi's memory

# PI_MEMORY_NIGHTLY=1 adds a launchd job that runs pi-memory-consolidate --if-idle at 03:30 for both settings
# folders. It only ever writes proposals, and does nothing while a Pi session runs or when nothing is stored.
# PI_MEMORY_NIGHTLY=0 switches the job off again; leaving the variable out keeps whatever is there.
NLABEL="local.llm.memory-consolidate"; NPLIST="$HOME/Library/LaunchAgents/$NLABEL.plist"
if [ "${PI_MEMORY_NIGHTLY:-}" = 1 ]; then
  cat > "$NPLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$NLABEL</string>
  <key>ProgramArguments</key><array><string>/bin/sh</string><string>-c</string>
    <string>"$BIN/pi-memory-consolidate" --if-idle; "$BIN/pi-memory-consolidate" --if-idle --agent "$HOME/.pi/agent"</string></array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>30</integer></dict>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/local-llm-memory-consolidate.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/local-llm-memory-consolidate.log</string>
</dict></plist>
PL
  launchctl bootout "gui/$(id -u)/$NLABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$NPLIST"
  echo "memory tidy-up proposals every night at 03:30 (pi-memory-consolidate show)"
elif [ "${PI_MEMORY_NIGHTLY:-}" = 0 ]; then
  launchctl bootout "gui/$(id -u)/$NLABEL" 2>/dev/null || true
  rm -f "$NPLIST"
fi

step "Done"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "add $BIN to your PATH";; esac
command -v fd >/dev/null || echo "optional: pi-host uses fd for file search and warns without it (brew install fd)"
"$BIN/pagecheck" --browser >/dev/null 2>&1 || echo "optional: pi-host's check_page tool needs Chrome, Chromium, Edge or Brave on this Mac (the sandbox has its own)"
echo "pi        sandboxed: sees only the folder you start it in"
echo "pi-host   direct: your whole account"
echo "pi-team   expert profiles: pi-team profiles | pi-team run \"request\" | pi-team plan \"goal\" (add --host for direct)"
