# Tools
One line per script: `name` - what it does and how to call it. Agents add their own tools below.

- `ask` - one-shot question to a model on bob: `ask "question"`, `git diff | ask "review this"`, `ask -m qwen3.6:35b "..."`
- `bob` - the GPU server: `bob status`, `bob models`, `bob loaded`, `bob unload`, `bob use quick|free|big|slow` (switch the active model), `bob tunnel status|restart`, `bob image "prompt"`, `bob ssh`
- `ollama` - Ollama's CLI, run on bob over SSH: `ollama list`, `ollama ps`, `ollama pull <model>`, `ollama run <model>`
- `mem` - long-term memory and document search: `mem add "fact" -t topic`, `mem search "question"`, `mem index <folder>`, `mem sync`, `mem stats`
- `websearch` - web search through local SearXNG: `websearch "query" -n 5`
- `webread` - a web page as readable text: `webread https://example.com --max 6000`
- `notify` - notify the user: `notify "message" -t "title"`
- `schedule` - agent jobs on a timer: `schedule add <name> "<when>" <agent> "<prompt>"`, `schedule list|run|log|rm <name>`
- `agentjob` - runs one saved job (used by schedule): `agentjob <name>`
- `bench` - score models on ~/harness/bench/tasks.yaml: `bench run [-m model ...]`, `bench list`, `bench show`
- `harness-test` - end-to-end check of the whole harness: `harness-test`, `harness-test --list`, `harness-test <group>`
- `harness-test-long` - push one session past the context window and check compaction: `harness-test-long [agent]`
- `harness-mcp` - MCP server giving agents the harness_* tools (started by OpenCode)
- `ctx-proxy` - context proxy between OpenCode and the models (launchd runs it): `ctx-proxy --stats` shows how much old tool output it kept out of the context
