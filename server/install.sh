#!/usr/bin/env bash
# server/install.sh - turn an Ubuntu machine with an NVIDIA GPU into the model server for the harness.
#
# Run as your normal user (not root) from the repository folder:  ./server/install.sh
# Installs only what serves models: the NVIDIA driver, Ollama (localhost only), the models, a plain local
# OpenCode and a shell with model shortcuts. The harness itself runs on your Mac (harness/install.sh) and
# reaches Ollama through an SSH tunnel. Safe to re-run.
#
# Options (environment variables):
#   MODELS="qwen3.5:9b huihui_ai/qwen3.5-abliterated:9b qwen3.6:35b qwen3.8:27b"   chat models to pull
#   SKIP_MODELS=1   do not pull models
#   IMAGES=1        also set up on-demand image generation (~5 GB of Python packages + ~30 GB model; no service)
#   LID_IGNORE=1    keep running with the laptop lid closed and disable suspend
set -euo pipefail

REPO="$(cd "$(dirname "$0")" && pwd)"
MODELS="${MODELS:-qwen3.5:9b huihui_ai/qwen3.5-abliterated:9b qwen3.6:35b qwen3.8:27b}"
step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not root."; exit 1; }
grep -qi ubuntu /etc/os-release || echo "Warning: only tested on Ubuntu 26.04."

step "System packages"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl git zstd ubuntu-drivers-common >/dev/null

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

step "Ollama (127.0.0.1:11434)"
command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo cp "$REPO/ollama-override.conf" /etc/systemd/system/ollama.service.d/context.conf
sudo systemctl daemon-reload && sudo systemctl restart ollama
for i in $(seq 1 30); do curl -s http://127.0.0.1:11434/api/version >/dev/null && break; sleep 1; done
if [ -z "${SKIP_MODELS:-}" ]; then
  for m in $MODELS qwen3-embedding:0.6b; do echo "pulling $m"; ollama pull "$m"; done
fi
# The 9Bs fit a 64K window on a 12 GB GPU (7.8 GB vs 6.6 GB at 32K), which halves how often long sessions compact.
# Baked into the model so it beats the 32K default; re-run after `ollama pull` of these models (a pull resets it).
for m in qwen3.5:9b huihui_ai/qwen3.5-abliterated:9b; do
  ollama show "$m" >/dev/null 2>&1 || continue
  printf 'FROM %s\nPARAMETER num_ctx 65536\n' "$m" | ollama create "$m" -f /dev/stdin >/dev/null 2>&1 && echo "$m: 64K context"
done

if [ -n "${IMAGES:-}" ]; then
  step "On-demand image generation (~/imagegen; runs only while making an image)"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv >/dev/null
  mkdir -p "$HOME/imagegen/models/hf"
  cp "$REPO/imagine.py" "$HOME/imagegen/"
  [ -x "$HOME/imagegen/.venv/bin/python" ] || python3 -m venv "$HOME/imagegen/.venv"
  "$HOME/imagegen/.venv/bin/pip" install -q --upgrade pip
  "$HOME/imagegen/.venv/bin/pip" install -q -r "$REPO/imagegen-requirements.txt"
  [ -n "${SKIP_MODELS:-}" ] || "$HOME/imagegen/.venv/bin/hf" download Tongyi-MAI/Z-Image-Turbo --cache-dir "$HOME/imagegen/models/hf" >/dev/null
fi

step "Plain local OpenCode (for working directly on this machine)"
[ -x "$HOME/.opencode/bin/opencode" ] || curl -fsSL https://opencode.ai/install | bash
C="$HOME/.config/opencode"; mkdir -p "$C"
[ -f "$C/opencode.json" ] && cp "$C/opencode.json" "$C/opencode.json.bak.$(date +%s)"
sed "s|__HOME__|$HOME|g" "$REPO/opencode.json" > "$C/opencode.json"
cp "$REPO/AGENTS.md" "$C/AGENTS.md"
[ -s "$HOME/AGENTS.local.md" ] && { echo; cat "$HOME/AGENTS.local.md"; } >> "$C/AGENTS.md"   # machine-specific context, not in the repo

step "Shell environment"
cp "$REPO/llmrc" "$HOME/.llmrc"
grep -q 'llmrc' "$HOME/.bashrc" || printf '\n# LLM shell environment\n[ -f ~/.llmrc ] && . ~/.llmrc\n' >> "$HOME/.bashrc"
touch "$HOME/.hushlogin"

if [ -n "${LID_IGNORE:-}" ]; then
  step "Ignore lid close, disable suspend"
  sudo mkdir -p /etc/systemd/logind.conf.d
  sudo cp "$REPO/logind-lid.conf" /etc/systemd/logind.conf.d/lid.conf
  sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target >/dev/null
  sudo systemctl kill -s HUP systemd-logind
fi

step "Done"
cat <<MSG
Ollama listens on 127.0.0.1:11434 only. On your Mac:  BOB_HOST=$(id -un)@<this machine> ./harness/install.sh
On this machine: open a new terminal or SSH session for the status box and shortcuts (llm-help).
MSG
[ -n "${NEED_REBOOT:-}" ] && echo "REBOOT NOW to load the NVIDIA driver: sudo reboot"
exit 0
