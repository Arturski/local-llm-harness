#!/usr/bin/env bash
# proxy/install.sh - install the context proxy on the model server as a systemd user service.
#   ./proxy/install.sh        run on the server, as your normal user, from the repository
# Listens on 127.0.0.1:11435 and forwards to Ollama on 127.0.0.1:11434. If ~/langfuse/.env exists (proxy/langfuse-setup.sh),
# calls are traced to that local Langfuse. Safe to re-run: keeps config.json and logs.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; P="$HOME/ctx-proxy"
mkdir -p "$P/logs" "$HOME/.config/systemd/user"
install -m 0555 "$HERE/ctx-proxy" "$P/ctx-proxy"
[ -f "$P/config.json" ] || echo '{"enabled": true, "high_tokens": 10000, "low_tokens": 3500, "keep": 4, "min_tokens": 230, "cap_tokens": 3400, "trace": true}' > "$P/config.json"
if [ -f "$HOME/langfuse/.env" ]; then
  ( . "$HOME/langfuse/.env"; umask 077; cat > "$P/langfuse.env" <<ENV
LANGFUSE_BASE_URL=http://127.0.0.1:3000
LANGFUSE_PUBLIC_KEY=$LANGFUSE_INIT_PROJECT_PUBLIC_KEY
LANGFUSE_SECRET_KEY=$LANGFUSE_INIT_PROJECT_SECRET_KEY
LANGFUSE_PROJECT_ID=$LANGFUSE_INIT_PROJECT_ID
ENV
  ); chmod 600 "$P/langfuse.env"
fi
cat > "$HOME/.config/systemd/user/ctx-proxy.service" <<UNIT
[Unit]
Description=context proxy in front of Ollama (127.0.0.1:11435), traces to Langfuse
After=network.target

[Service]
ExecStart=/usr/bin/python3 $P/ctx-proxy
Restart=always
RestartSec=3
StandardError=append:$P/logs/ctx-proxy.err

[Install]
WantedBy=default.target
UNIT
loginctl enable-linger "$USER" 2>/dev/null || true
systemctl --user disable --now harness-ctx-proxy.service 2>/dev/null || true      # the older name
rm -f "$HOME/.config/systemd/user/harness-ctx-proxy.service"
systemctl --user daemon-reload
systemctl --user enable ctx-proxy.service >/dev/null 2>&1
systemctl --user restart ctx-proxy.service
for i in $(seq 1 20); do curl -s http://127.0.0.1:11435/api/version >/dev/null && break; sleep 0.5; done
curl -s http://127.0.0.1:11435/api/version >/dev/null && echo "ctx-proxy running on 127.0.0.1:11435 (tracing: $([ -f "$P/langfuse.env" ] && echo on || echo off))" || { echo "ctx-proxy didn't start: $P/logs/ctx-proxy.err"; exit 1; }
