#!/usr/bin/env bash
# client/uninstall.sh - remove what client/install.sh installed. Keeps ~/.pi (your settings and sessions).
set -u
launchctl bootout "gui/$(id -u)/local.llm.tunnel" 2>/dev/null
launchctl bootout "gui/$(id -u)/local.llm.memory-consolidate" 2>/dev/null
rm -f "$HOME/Library/LaunchAgents/local.llm.tunnel.plist" "$HOME/Library/LaunchAgents/local.llm.memory-consolidate.plist" "$HOME/Library/Logs/local-llm-memory-consolidate.log""$HOME/.local/bin/pi" "$HOME/.local/bin/pi-host" "$HOME/.local/bin/pi-team" "$HOME/.local/bin/pagecheck" "$HOME/.local/bin/pi-playbook" "$HOME/.local/bin/pi-memory-consolidate" "$HOME/Library/Logs/local-llm-tunnel.log"
rm -rf "$HOME/.local/share/pi-host" "$HOME/.config/local-llm"
docker rmi pi-sandbox:tools pi-sandbox >/dev/null 2>&1
echo "removed. Your Pi settings and sessions are still in ~/.pi"
