# Harness shell setup (sourced from ~/.zshrc). Models run on bob; everything else runs on this Mac.
export HARNESS_HOME="$HOME/harness"
export PATH="$HARNESS_HOME/tools:$HOME/.opencode/bin:$HOME/.local/bin:$PATH"
# OpenCode 1.x: keep Claude Code / ~/.agents skills out of the prompts (2.x: the `skill` deny in opencode.json) (~3,900 tokens of a 32K window)
export OPENCODE_DISABLE_EXTERNAL_SKILLS=1
export LLM_MAIN="qwen3.5:9b" LLM_FREE="huihui_ai/qwen3.5-abliterated:9b" LLM_BIG="qwen3.6:35b" LLM_SLOW="qwen3.8:27b"

# `opencode` (and oc) from any terminal starts the harness. Two guards:
#  - started in your home folder (where new terminal tabs open), it works in ~/harness/projects instead, so the
#    whole home folder doesn't become the agent's project; cd into a folder first to work there.
#  - if the link to bob's models is down, it restarts it first.
opencode() {
  local dir="$PWD"
  if [[ "$PWD" == "$HOME" && ( $# -eq 0 || "$1" == -* ) ]]; then
    dir="$HARNESS_HOME/projects"
    print -P "%F{8}harness: starting in ~/harness/projects (cd into a project folder first to work there)%f"
  fi
  if ! curl -s --max-time 2 http://127.0.0.1:11434/api/version >/dev/null; then
    print -P "%F{8}harness: link to bob is down, restarting it ...%f"
    bob tunnel restart >/dev/null 2>&1
    curl -s --max-time 5 http://127.0.0.1:11434/api/version >/dev/null || echo "harness: can't reach bob's models; check: bob status"
  fi
  (builtin cd "$dir" && command opencode "$@")
}
alias oc='opencode'                                  # agent in this folder, default model (35B)
alias ocq='opencode -m "bob/$LLM_MAIN"'              # ... quick 9B
alias ocf='opencode --agent free'                    # ... unrestricted 9B
askb() { ask -m "$LLM_BIG" "$@"; }                   # one-shot question, big model
askf() { ask -m "$LLM_FREE" "$@"; }                  # one-shot question, abliterated model
alias hh='cd "$HARNESS_HOME"'

harness-help() {
  cat <<'HELP'
 harness (OpenCode on this Mac, models on bob)
   opencode (or oc)   the harness in this folder (from ~ it starts in ~/harness/projects); ocq quick 9B, ocf unrestricted
   ask "…"            one-shot answer (9B); askb big model, askf unrestricted; pipe text in: cat f | ask "summarise"
   bob status         GPU, power, loaded models     bob models / loaded / unload
   bob use [model]    switch the active model (quick, free, big, slow); no name: list them
   ollama list|ps|pull|run   Ollama's own CLI, run on bob
   bob tunnel status  the link to bob's models      bob tunnel restart  if it's down
   bob image "…"      generate an image on bob's GPU (saved in ~/harness/images)
   mem search "…"     search memory and indexed documents   mem add "fact" -t topic   mem index <folder>
   websearch "…"      web search                    webread URL   read a page
   schedule list      agent jobs on a timer         schedule add/run/log/rm
   bench run          score the models on your tasks          harness-test   check everything works
   hh                 cd ~/harness
 in OpenCode: Tab switches agent, /research /remember /recall /tool /job, /undo reverts the last change
HELP
}
