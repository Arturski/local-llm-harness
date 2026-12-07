# Harness shell setup (sourced from ~/.zshrc). Models run on bob; everything else runs on this Mac.
export HARNESS_HOME="$HOME/harness"
export PATH="$HARNESS_HOME/tools:$HOME/.opencode/bin:$HOME/.local/bin:$PATH"
# keep Claude Code / ~/.agents skills out of the local models' prompts (~3,900 tokens of a 32K window)
export OPENCODE_DISABLE_EXTERNAL_SKILLS=1
export LLM_MAIN="qwen3.5:9b" LLM_FREE="huihui_ai/qwen3.5-abliterated:9b" LLM_BIG="qwen3.6:35b" LLM_SLOW="qwen3.8:27b"

alias oc='opencode'                                  # agent in this folder, default model (35B)
alias ocq='opencode -m "bob/$LLM_MAIN"'              # ... quick 9B
alias ocf='opencode --agent free'                    # ... unrestricted 9B
askb() { ask -m "$LLM_BIG" "$@"; }                   # one-shot question, big model
askf() { ask -m "$LLM_FREE" "$@"; }                  # one-shot question, abliterated model
alias hh='cd "$HARNESS_HOME"'

harness-help() {
  cat <<'HELP'
 harness (OpenCode on this Mac, models on bob)
   oc / ocq / ocf     agent in this folder: default 35B / quick 9B / unrestricted 9B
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
