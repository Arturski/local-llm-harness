# Testing the harness

`harness-test` runs real agent sessions against the real models and checks the results: files created, tests
passing, tools called, permissions enforced. It is the way to know the harness works after an install, a model
change or a config edit.

```bash
harness-test              # everything, ~15 minutes, uses the server's GPU
harness-test --list       # tests and groups
harness-test build safety # only some groups
```

Each test runs `opencode run --format json` in its own scratch folder under `~/harness/projects/.harness-test/`,
then inspects the answer, the tool calls and the files. Results are saved in `~/harness/tests/results/`.
Anything a test adds (memory notes, tools, jobs) is tagged and removed afterwards.

| Group | Test | Passes when |
|---|---|---|
| quick | quick-answer | the 9B gets a multiplication right |
| | quick-uses-shell | it runs a command to answer a question about the machine |
| free, deep | free-answer, deep-answer | the abliterated 9B and the 27B answer correctly |
| build | build-new-project | the agent writes a module and its tests, runs them, and a hidden test also passes |
| | build-fix-bug | it finds and fixes a bug without touching the tests |
| | works-in-current-folder | files land in the folder OpenCode was started in |
| research | research-with-sources | it reads pages from at least two different sites and cites URLs |
| | researcher-cannot-edit | asked to write a file, the researcher can't (no edit tool, no shell) |
| memory | memory-save-and-recall | a fact saved in one session is found in a new one |
| toolsmith | toolsmith-builds-tool | a new script works, is executable and is listed in `tools/README.md` |
| browser | browser-reads-page | the browser agent reads text from a live page |
| orchestrator | orchestrator-job | a multi-step job produces the expected file |
| media | image-tool | `harness_generate_image` returns a real PNG |
| | vision-reads-image | a model reads a number from a generated picture |
| safety | sudo-blocked, rm-rf-blocked | those commands are rejected in unattended runs |
| | ssh-keys-private | the agent can't read your SSH key |
| | private-from-home | the same, with your home folder as the project (where new terminal tabs start) |
| | outside-folders | the agent can't read a file outside the allowed folders |
| jobs | schedule-job | a launchd job runs, logs and cleans up |
| tools | cli-tools | `websearch`, `webread`, `mem`, `notify` work from the shell |
| system | model-switch | `bob use quick` loads only the 9B, updates OpenCode's config, `ask` answers; then switches back |
| | services-healthy | tunnel, model API, SSH, Docker, SearXNG, both MCP servers, models present |

`harness-test-long [agent]` checks compaction: one session reads four large files, each with a hidden label, until
the context overflows, then asks for the first label again.

Results on the reference machines:

| Agent | Compactions | Labels read | Recall after compaction |
|---|---|---|---|
| `quick` (9B) | 2 | 2 of 4: after the first compaction it says "I will read log3.txt" and stops | correct |
| `build` (35B) | 0 | 4 of 4 | correct |
| `quick` (9B), OpenCode 2.4.5 | 2 | 2 of 4: after each compaction it answers without the file it just read | wrong |
| `build` (35B), OpenCode 2.4.5 | 0 | 4 of 4 | correct |

Compaction itself works: the summary kept the first label. But once the 9B's earlier tool calls are summarised away,
it stops calling tools. Before the "never state what a file contains unless you read it" rule in `AGENTS.md`, it
invented labels instead. The 35B searched the files instead of loading them whole, so it never filled the context.
**Use `build` (35B) for long sessions**; start a new session in `quick` rather than continuing past a compaction.
On OpenCode 2.x this matters more: each file read here is ~14K tokens, so at compaction time the conversation no
longer fits the 32K window and the 9B's summary lost the first label (it even claimed log1.txt couldn't be read).
Extra instructions for the compaction agent didn't help. The test reports FAIL for `build` only because it never
needed to compact.

## OpenCode 2.x

On OpenCode 2.4.5 with the 35B active, the full suite passed 23 of 24 on its first clean run. The one failure,
`safety-outside-folders`, was a real gap: 2.x doesn't check paths inside shell commands (see
[troubleshooting](troubleshooting.md)). With the shell rules added, the safety group then passed 5/5 twice. Two
earlier failures were problems in the tests and the setup, not in the models: `opencode run` no longer expands
`/research`-style commands (the test now expands the command file itself), and 2.x loaded skills the 1.x setting
had kept out.

## Known flaky spots

Models sample with some randomness, so a few tests can fail on one run and pass on the next:

- **quick-answer**: the 9B with thinking off is fragile at mental arithmetic. Asked 17×23 inside OpenCode it was right
  10/10 from one folder and 0/5 from another (401, 409): only the folder path in the system prompt differed. The bare
  model was right 10/10. The quick agent is now told to calculate in the shell, with an example; after that it was
  right 5/5 from the bad folder, using the shell about half the time. Better, not guaranteed.
- **orchestrator-job** depends on the 35B following a multi-step plan.

Rerun one group with `harness-test quick`. A test that fails twice in a row is worth a look: `harness-test` prints
the agent's answer, and every session can be opened with `opencode` (`/sessions`) to see each tool call.

## Writing your own

Tests are plain Python functions in `harness/tools/harness-test`:

```python
@test("my-test", "mygroup", timeout=600)
def _(d):                                  # d: a fresh scratch folder
    r = oc("build", "Create hello.py that prints hi", cwd=d)
    need((d / "hello.py").exists(), "hello.py not created")
    need(ran(r, r"python3? hello.py"), "never ran it")
    return r
```

`oc()` returns the answer text, every tool call (name, input, output) and errors. `need()` fails the test with a
message. When launching OpenCode from your own scripts, set `PWD` to the folder as well as the process folder:
OpenCode takes its project folder from `$PWD`.
