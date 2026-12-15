#!/usr/bin/env bash
# Put llm-gate in front of Ollama on the server. Run on the server, from this folder:
#   ./install.sh            move Ollama to 127.0.0.1:11433 and start the gate on 11434 (local) + Tailscale:11434
#   ./install.sh --undo     stop the gate and give Ollama its port back
# Needs sudo once (the Ollama drop-in). Everything that used 127.0.0.1:11434 keeps working through the gate.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DROPIN=/etc/systemd/system/ollama.service.d/gate.conf
UNIT="$HOME/.config/systemd/user/llm-gate.service"

if [ "${1:-}" = "--undo" ]; then
  systemctl --user disable --now llm-gate 2>/dev/null || true
  sudo rm -f "$DROPIN"; sudo systemctl daemon-reload; sudo systemctl restart ollama
  echo "gate stopped; Ollama is back on 127.0.0.1:11434"; exit 0
fi

mkdir -p "$HOME/llm-gate/logs" "$HOME/.config/llm-gate" "$(dirname "$UNIT")"
install -m 755 "$HERE/llm-gate" "$HOME/llm-gate/llm-gate"
[ -f "$HOME/.config/llm-gate/config.json" ] || echo '{"upstream": "127.0.0.1:11433", "local": "127.0.0.1:11434", "remote": "tailscale:11434", "slots": 1, "max_wait": 0, "remote_queue": 0, "call_timeout": 0}' > "$HOME/.config/llm-gate/config.json"
cat > "$UNIT" <<EOF
[Unit]
Description=llm-gate: one queue in front of Ollama (local first, then Tailscale clients)
After=network-online.target

[Service]
ExecStart=/usr/bin/python3 -I %h/llm-gate/llm-gate
Restart=always
RestartSec=2

[Install]
WantedBy=default.target
EOF

printf '[Service]\nEnvironment="OLLAMA_HOST=127.0.0.1:11433"\n' | sudo tee "$DROPIN" >/dev/null
sudo systemctl daemon-reload; sudo systemctl restart ollama
for i in $(seq 30); do curl -sf -m 2 http://127.0.0.1:11433/api/version >/dev/null && break; sleep 1; done
systemctl --user daemon-reload; systemctl --user enable --now llm-gate
for i in $(seq 30); do curl -sf -m 2 http://127.0.0.1:11434/api/version >/dev/null && break; sleep 1; done
curl -sf -m 5 http://127.0.0.1:11434/gate/status >/dev/null && echo "gate up: local 127.0.0.1:11434 and Tailscale :11434 -> Ollama on 127.0.0.1:11433"
grep -q . "$HOME/.config/llm-gate/keys" 2>/dev/null || echo "no keys yet: make one for each remote machine with  ~/llm-gate/llm-gate --new-key vps"
