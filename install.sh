#!/usr/bin/env bash
# install.sh - set up the local LLM harness on an Ubuntu machine with an NVIDIA GPU.
#
# Run as your normal user (not root) from the repository folder:  ./install.sh
# It uses sudo for system steps and is safe to re-run: existing secrets are kept.
#
# Options (environment variables):
#   MODELS="qwen3.5:9b huihui_ai/qwen3.5-abliterated:9b qwen3.6:35b qwen3.8:27b"   models to pull
#   SKIP_MODELS=1        do not pull models
#   SKIP_BROWSER=1       skip Node.js, Playwright MCP and headless Chromium
#   NTFY_BASE_URL=...    public URL of the ntfy server (default http://<hostname>:8090)
#   LID_IGNORE=1         keep running when the laptop lid is closed and disable suspend
#   SKIP_HUB=1           skip the hub (dashboard, voice, image generation; ~7 GB of Python packages)
#   SKIP_IMAGE_MODEL=1   don't pre-download the ~20 GB image model (it then downloads on first use)
#
# NOTE: every step below was run and tested individually on the reference machine,
# but this script as a whole has not yet been run end to end on a fresh install.
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
MODELS="${MODELS:-qwen3.5:9b huihui_ai/qwen3.5-abliterated:9b qwen3.6:35b qwen3.8:27b}"
USER_NAME="$(id -un)"
step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
subst() { sed -e "s|__HOME__|$HOME|g" -e "s|__USER__|$USER_NAME|g" "$1"; }

[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not root."; exit 1; }
grep -qi ubuntu /etc/os-release || echo "Warning: only tested on Ubuntu 26.04."

step "System packages"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl git zstd unzip docker.io python3-numpy python3-yaml ubuntu-drivers-common >/dev/null
sudo usermod -aG docker "$USER_NAME"
sudo loginctl enable-linger "$USER_NAME"   # scheduled jobs run while logged out

step "NVIDIA driver"
if lspci | grep -qi nvidia; then
  if command -v nvidia-smi >/dev/null && nvidia-smi >/dev/null 2>&1; then
    nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
  else
    sudo ubuntu-drivers install
    NEED_REBOOT=1
    echo "Driver installed. A reboot is needed before the GPU is used (finish this script first)."
  fi
else
  echo "No NVIDIA GPU found; models will run on the CPU (slow)."
fi

step "Ollama"
command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo cp "$REPO/config/systemd/ollama-override.conf" /etc/systemd/system/ollama.service.d/context.conf
sudo systemctl daemon-reload && sudo systemctl restart ollama
for i in $(seq 1 30); do curl -s http://127.0.0.1:11434/api/version >/dev/null && break; sleep 1; done
if [ -z "${SKIP_MODELS:-}" ]; then
  for m in $MODELS qwen3-embedding:0.6b; do echo "pulling $m"; ollama pull "$m"; done
fi

step "SearXNG (private web search, localhost:8888)"
mkdir -p "$HOME/searxng"
if [ ! -f "$HOME/searxng/settings.yml" ]; then
  sed "s|__SEARXNG_SECRET__|$(python3 -c 'import secrets; print(secrets.token_hex(32))')|" "$REPO/config/searxng/settings.yml" > "$HOME/searxng/settings.yml"
fi
sudo docker rm -f searxng >/dev/null 2>&1 || true
sudo docker run -d --name searxng --restart unless-stopped -p 127.0.0.1:8888:8080 \
  -v "$HOME/searxng:/etc/searxng" searxng/searxng >/dev/null

step "ntfy (phone notifications, port 8090)"
mkdir -p "$HOME/ntfy/cache" "$HOME/.config"
NTFY_BASE_URL="${NTFY_BASE_URL:-http://$(hostname):8090}"
sed "s|__NTFY_BASE_URL__|$NTFY_BASE_URL|" "$REPO/config/ntfy/server.yml" > "$HOME/ntfy/server.yml"
sudo docker rm -f ntfy >/dev/null 2>&1 || true
sudo docker run -d --name ntfy --restart unless-stopped -p 8090:80 \
  -v "$HOME/ntfy/server.yml:/etc/ntfy/server.yml" -v "$HOME/ntfy/cache:/var/cache/ntfy" binwiederhier/ntfy serve >/dev/null
[ -s "$HOME/.config/ntfy-topic" ] || echo "$(hostname)-$(python3 -c 'import secrets;print(secrets.token_hex(6))')" > "$HOME/.config/ntfy-topic"
chmod 600 "$HOME/.config/ntfy-topic"

step "Tools (~/tools)"
mkdir -p "$HOME/tools" "$HOME/memory" "$HOME/projects" "$HOME/jobs/logs"
for f in "$REPO"/tools/*; do
  name="$(basename "$f")"
  # keep a tools/README.md the agents may have extended
  [ "$name" = README.md ] && [ -f "$HOME/tools/README.md" ] && continue
  cp "$f" "$HOME/tools/$name"
done
chmod +x "$HOME"/tools/* ; chmod -x "$HOME/tools/README.md"
[ -f "$HOME/memory/MEMORY.md" ] || printf '# Memory index\nOne line per note file. Search with: mem search "question"\n' > "$HOME/memory/MEMORY.md"

if [ -z "${SKIP_BROWSER:-}" ]; then
  step "Browser automation (Node.js, Playwright MCP, headless Chromium)"
  if ! command -v node >/dev/null; then
    curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - >/dev/null
    sudo apt-get install -y -qq nodejs >/dev/null
  fi
  npm config set prefix "$HOME/.npm-global"
  npm install -g @playwright/mcp@latest >/dev/null
  sudo npx -y playwright install-deps chromium >/dev/null
  npx -y playwright install chromium >/dev/null
  mkdir -p /tmp/pw-output
fi

step "OpenCode"
[ -x "$HOME/.opencode/bin/opencode" ] || curl -fsSL https://opencode.ai/install | bash
C="$HOME/.config/opencode"; mkdir -p "$C/agents" "$C/commands"
[ -f "$C/opencode.json" ] && cp "$C/opencode.json" "$C/opencode.json.bak.$(date +%s)"
subst "$REPO/config/opencode/opencode.json" > "$C/opencode.json"
if [ -n "${SKIP_BROWSER:-}" ]; then
  python3 - "$C/opencode.json" <<'PY'
import json, sys; p = sys.argv[1]; d = json.load(open(p)); d["mcp"].pop("pw", None); json.dump(d, open(p, "w"), indent=2)
PY
  SKIP_AGENT=browser.md
fi
subst "$REPO/config/opencode/AGENTS.md" > "$C/AGENTS.md"
for f in "$REPO"/config/opencode/agents/*.md; do
  [ "$(basename "$f")" = "${SKIP_AGENT:-none}" ] && continue
  subst "$f" > "$C/agents/$(basename "$f")"
done
cp "$REPO"/config/opencode/commands/*.md "$C/commands/"

step "Web interface (port 4096, password protected)"
PWF="$C/web-password"
[ -s "$PWF" ] || python3 -c "import secrets,string; print(''.join(secrets.choice(string.ascii_lowercase+string.digits) for _ in range(24)))" > "$PWF"
chmod 600 "$PWF"
printf 'OPENCODE_SERVER_USERNAME=%s\nOPENCODE_SERVER_PASSWORD=%s\nPATH=%s/tools:%s/.opencode/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin\n' \
  "$USER_NAME" "$(cat "$PWF")" "$HOME" "$HOME" > "$C/web.env"
chmod 600 "$C/web.env"
subst "$REPO/config/systemd/opencode-web.service" | sudo tee /etc/systemd/system/opencode-web.service >/dev/null
sudo systemctl daemon-reload && sudo systemctl enable --now opencode-web >/dev/null
sudo systemctl restart opencode-web

if [ -z "${SKIP_HUB:-}" ]; then
  step "Hub: dashboard, voice and image generation (localhost:8100)"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ffmpeg python3-venv sqlite3 >/dev/null
  H="$HOME/hub"; mkdir -p "$H/models/kokoro" "$HOME/images" "$HOME/bench/results"
  cp -r "$REPO/hub/app.py" "$REPO/hub/run" "$REPO/hub/static" "$REPO/hub/requirements.txt" "$H/"
  chmod +x "$H/run"
  [ -x "$H/.venv/bin/python" ] || python3 -m venv "$H/.venv"
  "$H/.venv/bin/pip" install -q --upgrade pip
  "$H/.venv/bin/pip" install -q -r "$H/requirements.txt"
  K="$H/models/kokoro"; KU=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
  [ -s "$K/kokoro-v1.0.onnx" ] || curl -fsSL -o "$K/kokoro-v1.0.onnx" "$KU/kokoro-v1.0.onnx"
  [ -s "$K/voices-v1.0.bin" ]  || curl -fsSL -o "$K/voices-v1.0.bin" "$KU/voices-v1.0.bin"
  [ -f "$HOME/bench/tasks.yaml" ] || cp "$REPO/bench/tasks.yaml" "$HOME/bench/tasks.yaml"
  mkdir -p "$HOME/.config/systemd/user"
  cp "$REPO/config/systemd/bob-hub.service" "$HOME/.config/systemd/user/bob-hub.service"
  systemctl --user daemon-reload && systemctl --user enable --now bob-hub >/dev/null
  systemctl --user restart bob-hub
  if [ -z "${SKIP_MODELS:-}${SKIP_IMAGE_MODEL:-}" ]; then
    echo "downloading the image model (~20 GB)"
    "$H/.venv/bin/hf" download Tongyi-MAI/Z-Image-Turbo --cache-dir "$H/models/hf" >/dev/null
  fi
  # Whisper (~1.6 GB) downloads itself on the first transcription.
fi

step "Shell environment"
cp "$REPO/config/shell/llmrc" "$HOME/.llmrc"
grep -q 'llmrc' "$HOME/.bashrc" || printf '\n# LLM shell environment\n[ -f ~/.llmrc ] && . ~/.llmrc\n' >> "$HOME/.bashrc"
touch "$HOME/.hushlogin"

if [ -n "${LID_IGNORE:-}" ]; then
  step "Ignore lid close, disable suspend"
  sudo mkdir -p /etc/systemd/logind.conf.d
  sudo cp "$REPO/config/systemd/logind-lid.conf" /etc/systemd/logind.conf.d/lid.conf
  sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target >/dev/null
  sudo systemctl kill -s HUP systemd-logind
fi

step "Done"
cat <<MSG
Web interface : http://$(hostname):4096   user: $USER_NAME   password: cat $PWF
Notifications : install the ntfy app, server $NTFY_BASE_URL, topic: cat ~/.config/ntfy-topic
Shell         : open a new terminal or SSH session for the status box and shortcuts (llm-help)
Hub          : http://127.0.0.1:8100 on this machine; for the phone (voice needs HTTPS) see docs/remote-access.md
Remote access : see docs/remote-access.md (Tailscale)
MSG
[ -n "${NEED_REBOOT:-}" ] && echo "REBOOT NOW to load the NVIDIA driver: sudo reboot"
exit 0
