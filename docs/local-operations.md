# Operating the Pi harness on Bob

Run `./client/harness status` from the Mac checkout for the installed model defaults, tunnel and service health. Run `./client/harness doctor` for the same report with a failing exit status when it finds drift. It uses the SSH destination saved by the client installer. The reported main revision is the Mac checkout's remote tracking ref. Fetch `origin main` when you need to compare it to GitHub.

Run `./client/harness dashboard --output bob-dashboard.html` to refresh a local offline dashboard. It shows model traffic, median time to first token, cache reuse and reply-budget failures. It contains aggregate counters and service health.

Bob's `harness-update.timer` follows main. To start the normal updater immediately, run `systemctl --user start --no-block harness-update.service` on Bob. The updater runs the service tests, checks changes to the proxy, and verifies a real sandbox job when the release changes the harness. It saves the verification results alongside the release state. Run `~/harness-service/bin/harness-update --verify-current` on Bob to recheck the active release and its checkpoint without switching revisions. Check `~/harness-service/update.json` and the API's `/health` after the restart. The proxy has its own process and configuration in `~/ctx-proxy`.

## Context recovery

Both Mac launchers load `lean-context` in newly started Pi processes. It caps large tool results and masks old calls and results. If Pi asks for one token after its extension trimmed context, the extension can restore some output budget for the local provider when it estimates there is room. The proxy can separately recover budget after a rewrite on Bob. Both recovery paths use a 32,768 token window on Bob and an 8,192 token ceiling. A loaded session can still run out of room. Keep the active task, outstanding decisions and file paths in the project so a clean session can resume from them. The developer profile uses the existing state card when it compacts.

The proxy adds the requested and effective output budgets and the finish reason to Langfuse. It marks a one-token reply that hit its length limit as a warning. On Bob, `~/ctx-proxy/ctx-proxy --stats 500` shows reply-budget raises, truncations and median first-token latency by model. The finish-reason denominator includes only calls that recorded a finish reason.

API jobs expose the effective model and selection reason. An explicit model wins. Quick jobs can reuse Qwen 3.6 when Ollama already has it loaded, or use the configured default. Deep jobs use the configured default unless the caller chose a model. Set `warm_routing` to false in Bob's API config to use the default for quick jobs too.

Each running API job publishes a durable per-attempt checkpoint with turn counts and stop reason. A restart leaves the workspace intact and marks the interrupted job failed. Send `POST /v1/jobs/ID/resume` to queue a new attempt in that workspace with the original request. The runner asks the model to inspect existing work before changing files. A caller can also send a follow-up to the same chat with new instructions.

If Ollama rejects an oversized prompt, `pi-team` stops after the rejected attempt and explains how to continue. Move bulky input into workspace files and ask Pi to read the relevant sections. This differs from a one-token reply after tool output trimming, which the proxy can sometimes recover automatically.

For a checked task use `pi-team do --profile developer --check 'python3 -m unittest -q' "Fix the pagination behavior"` from the project directory. Put the acceptance command up front. The runner records what ran in `.team/evidence/` and marks it done when the agreed checks pass.

Ordinary Pi exposes `remember` for facts you ask it to save. Entries are scoped to the current project by default and carry their source and date. SQLite builds a full-text index of the visible Markdown entries in memory, so the editable files stay authoritative. Set `PI_MEMORY_EMBEDDINGS=1` when launching `pi` or `pi-host` to also search a bounded set of visible entries with Bob's local embedding model. When local embeddings are unavailable, recall still uses keyword search. The developer profile and the ordinary launchers also have `code_lookup`, a bounded symbol search that returns file and line numbers. It marks likely declarations for inspection.

## Comparing changes on the laptop

Run coding evaluations one model at a time. Use the same tasks, sandbox image and run options for both models. Pass `--metadata-url http://127.0.0.1:11435` to `bench/agents/run.py` from the Mac to record the model digest, Docker image ID, source revision and runner arguments. Use a fresh output directory for a changed setup. Restrict a coding comparison to `--suites dev`.

The synthetic meeting-note task in `bench/long-read/run.py` has a `bob+lean` condition for the deployed trimming policy. Compare it to `current` to measure the combined impact of reply-budget recovery and Pi trimming, or to `current+room` for the existing proxy-only recovery variant. Keep the generated test data and results local.

Use hidden-check pass rates, wall time and context failures to choose whether to change the default model. Measure cold and warm runs separately before introducing automatic model switching. The two Mac launchers currently have explicit, different model defaults. A single coding task is a smoke comparison.

Run `python3 bench/agents/compare_local.py --out bench/results/candidate` to execute both model suites sequentially and save `promotion.json`. To score two existing run directories, call `python3 bench/agents/promotion.py BASELINE CANDIDATE`. The result rejects mismatched environments, incomplete pairs, regressions or a lack of improvement. The default requires six matched task runs. An eligible result is evidence for changing the model configuration. Bob's release updater still verifies the revision before switching it live.

For the next evaluation rounds, add a repeated context recovery task, a project recall task with source and isolation checks, and a code lookup task scored on finding the definition and affected files. The existing notes, memory and profile extensions provide baselines. Measure those before adding a database, a new indexer, or GPU scheduling logic.
