# Operating the Pi harness on Bob

Run `./client/harness status` from the Mac checkout for the installed model defaults, tunnel and service health. Run `./client/harness doctor` for the same report with a failing exit status when it finds drift. It uses the SSH destination saved by the client installer. The reported main revision is the Mac checkout's remote tracking ref. Fetch `origin main` when you need to compare it to GitHub.

Bob's `harness-update.timer` follows main. To start the normal updater immediately, run `systemctl --user start --no-block harness-update.service` on Bob. The updater runs the service tests and a real sandbox job when the release changes the harness. Check `~/harness-service/update.json` and the API's `/health` after the restart. The proxy has its own process and configuration in `~/ctx-proxy`.

## Context recovery

Both Mac launchers load `lean-context` in newly started Pi processes. It caps large tool results and masks old calls and results. The proxy has a second opportunity to raise a low reply budget after it has trimmed the prompt, bounded by its estimate of remaining context. Bob uses a 32,768 token window and an 8,192 token ceiling for this recovery path. A loaded session can still run out of room. Keep the active task, outstanding decisions and file paths in the project so a clean session can resume from them. The developer profile uses the existing state card when it compacts.

The proxy adds the requested and effective output budgets and the finish reason to Langfuse. It marks a one-token reply that hit its length limit as a warning. On Bob, `~/ctx-proxy/ctx-proxy --stats 500` shows reply-budget raises, truncations and median first-token latency by model. The finish-reason denominator includes only calls that recorded a finish reason.

## Comparing changes on the laptop

Run coding evaluations one model at a time. Use the same tasks, sandbox image and run options for both models. Pass `--metadata-url http://127.0.0.1:11435` to `bench/agents/run.py` from the Mac to record the model digest, Docker image ID, source revision and runner arguments. Use a fresh output directory for a changed setup. Restrict a coding comparison to `--suites dev`.

The synthetic meeting-note task in `bench/long-read/run.py` has a `bob+lean` condition for the deployed trimming policy. Compare it to `current` to measure the combined impact of reply-budget recovery and Pi trimming, or to `current+room` for the existing proxy-only recovery variant. Keep the generated test data and results local.

Use hidden-check pass rates, wall time and context failures to choose whether to change the default model. Measure cold and warm runs separately before introducing automatic model switching. The two Mac launchers currently have explicit, different model defaults. A single coding task is a smoke comparison.

For the next evaluation rounds, add a repeated context recovery task, a project recall task with source and isolation checks, and a code lookup task scored on finding the definition and affected files. The existing notes, memory and profile extensions provide baselines. Measure those before adding a database, a new indexer, or GPU scheduling logic.
