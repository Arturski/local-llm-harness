#!/usr/bin/env bash
# Run the harness as a service on the model server, for an app that calls it over Tailscale. As your normal user:
#   ./install.sh            install or repair; makes a key called "app" when there is none
#   ./install.sh --undo     stop and remove the services and the sandbox network (keeps chats, settings and keys)
# Needs Docker, bubblewrap, git and the context proxy (proxy/install.sh). The first run builds the sandbox image, about 1.9 GB.
# After this the service follows the main branch by itself: see harness-update. Guide for callers: docs/assistant-api.md
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; DATA="$HOME/harness-service"; UNITS="$HOME/.config/systemd/user"
if [ "${1:-}" = "--undo" ]; then
  systemctl --user disable --now harness-update.timer harness-api 2>/dev/null || true
  docker rm -f harness-relay >/dev/null 2>&1 || true; docker network rm harness-net >/dev/null 2>&1 || true
  rm -f "$UNITS"/harness-api.service "$UNITS"/harness-update.service "$UNITS"/harness-update.timer; systemctl --user daemon-reload
  echo "stopped; $DATA and ~/.config/harness-api are kept"; exit 0
fi
for c in docker bwrap git tailscale; do command -v $c >/dev/null || { echo "missing: $c" >&2; exit 1; }; done
curl -fsS -o /dev/null http://127.0.0.1:11435/api/version || { echo "the context proxy is not running (proxy/install.sh)" >&2; exit 1; }
mkdir -p "$DATA/bin" "$UNITS"; chmod 700 "$DATA"; mkdir -p -m 700 "$HOME/.config/harness-api"
install -m 755 "$HERE/harness-update" "$DATA/bin/harness-update"
cat > "$UNITS/harness-api.service" <<EOU
[Unit]
Description=harness-api: the agent harness for the assistant app (Tailscale :11437)
After=network-online.target ctx-proxy.service
StartLimitIntervalSec=0

[Service]
ExecStart=/usr/bin/python3 -I %h/harness-service/current/server/harness/harness-api
Restart=always
RestartSec=2

[Install]
WantedBy=default.target
EOU
cat > "$UNITS/harness-update.service" <<EOU
[Unit]
Description=harness-update: move the harness service to the newest tested commit of main

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I %h/harness-service/bin/harness-update
EOU
cat > "$UNITS/harness-update.timer" <<EOU
[Unit]
Description=Check for a new harness version every 5 minutes

[Timer]
OnBootSec=3min
OnUnitInactiveSec=5min

[Install]
WantedBy=timers.target
EOU
systemctl --user daemon-reload
[ -L "$DATA/current" ] || { echo "first version: fetching, testing, building the sandbox image (some minutes)"; python3 -I "$DATA/bin/harness-update"; }
API="$DATA/current/server/harness/harness-api"
grep -q . "$HOME/.config/harness-api/keys" 2>/dev/null || python3 -I "$API" --new-key app
systemctl --user enable --now harness-api; systemctl --user restart harness-api
for _ in $(seq 60); do curl -sf -m 2 http://127.0.0.1:11437/health >/dev/null && break; sleep 1; done
curl -sf -m 5 http://127.0.0.1:11437/health; echo
python3 -I "$API" --network
echo "trying one real job"; python3 -I "$API" --smoke
systemctl --user enable --now harness-update.timer
echo "up. Keys: ~/.config/harness-api/keys   Log: journalctl --user -u harness-api -u harness-update"
