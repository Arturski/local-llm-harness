#!/usr/bin/env bash
# server/connect-mac.sh - use the harness that runs on the server (server/install-harness.sh) from a Mac's browser.
#
# Keeps an SSH tunnel open (a launchd agent) so the server's OpenCode web UI is at http://127.0.0.1:4096 on this Mac,
# then prints a one-time pairing link for this browser. Nothing on the server listens beyond its own localhost.
#   ./server/connect-mac.sh <ssh host of the server>      e.g. ./server/connect-mac.sh bob
#   ./server/connect-mac.sh --pair <host>                 just a new pairing link (another browser)
#   ./server/connect-mac.sh --remove                      stop and remove the tunnel
set -euo pipefail
PORT="${WEB_PORT:-4096}"
LABEL=local.harness.web-tunnel
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

pair() {
  echo "Pairing link (one use; open it in this Mac's browser):"
  ssh -o BatchMode=yes "$1" "\$HOME/.opencode/bin/opencode pair --url http://127.0.0.1:$PORT"
}

case "${1:-}" in
  --remove) launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true; rm -f "$PLIST"; echo "tunnel removed"; exit 0 ;;
  --pair) pair "${2:?usage: $0 --pair <host>}"; exit 0 ;;
  ""|-*) sed -n '2,8p' "$0"; exit 1 ;;
esac
HOST="$1"
[ "$(uname)" = Darwin ] || { echo "This sets up a Mac (launchd). Elsewhere run: ssh -N -L $PORT:127.0.0.1:$PORT $HOST"; exit 1; }
ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST" "curl -s -o /dev/null http://127.0.0.1:$PORT/" \
  || { echo "The web UI isn't answering on $HOST: run server/install-harness.sh there first."; exit 1; }
if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | grep -v "^COMMAND" | grep -qv "^ssh "; then
  echo "Something else on this Mac already listens on port $PORT. Use WEB_PORT=<port> on both sides."; exit 1
fi

mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- The harness's web UI on the server, at http://127.0.0.1:$PORT here. launchd reopens the tunnel when it drops. -->
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/ssh</string>
    <string>-N</string>
    <string>-o</string><string>BatchMode=yes</string>
    <string>-o</string><string>ExitOnForwardFailure=yes</string>
    <string>-o</string><string>ServerAliveInterval=15</string>
    <string>-o</string><string>ServerAliveCountMax=3</string>
    <string>-o</string><string>ConnectTimeout=10</string>
    <string>-L</string><string>127.0.0.1:$PORT:127.0.0.1:$PORT</string>
    <string>$HOST</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/harness-web-tunnel.log</string>
</dict>
</plist>
EOF
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
for i in $(seq 1 20); do curl -s -o /dev/null "http://127.0.0.1:$PORT/" && break; sleep 0.5; done
curl -s -o /dev/null "http://127.0.0.1:$PORT/" || { echo "tunnel didn't come up: $HOME/Library/Logs/harness-web-tunnel.log"; exit 1; }
echo "Web UI: http://127.0.0.1:$PORT (tunnel kept open by launchd: $LABEL)"
pair "$HOST"
