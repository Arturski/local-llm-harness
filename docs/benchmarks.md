# Benchmarks

Machine: RTX 4080 Laptop GPU (12 GB), i9-13900HX, 32 GB RAM, Ubuntu 26.04, NVIDIA driver 620, Ollama 0.40.21.
Prompt: "Explain how a refrigerator works in about 200 words.", thinking off, `num_predict` 250–400,
generation speed from Ollama's `eval_count / eval_duration`. Plugged in, `balanced` power profile, unless noted.

## Generation speed

| Model | Tokens/s | Placement | Context |
|---|---|---|---|
| `qwen3.5:9b` | 64 | 100% GPU | 32K |
| `huihui_ai/qwen3.5-abliterated:9b` | 67–69 | 100% GPU | 32K |
| `qwen3.6:35b` (MoE) | 67–81 | 98% GPU, ~10 GB resident | 32K |
| `qwen3.8:27b` (dense) | 9–10 | 54% GPU / 46% CPU | 16K |

## Prompt reading speed (2,126-token prompt)

| Model | Tokens/s |
|---|---|
| `qwen3.6:35b` | 233 |
| `qwen3.8:27b` | 419 |

A first request of about 7,600 tokens (system prompt and tools) is read at about 3,100 tokens/s by `qwen3.5:9b`.

## Power matters

| Condition | `qwen3.5:9b` tokens/s | GPU power |
|---|---|---|
| Battery | 30–42 | ~41 W |
| Mains | 64 | ~90 W |

## Context size

Raising the context from 16K to 32K left all three fast models fully on the GPU with no speed change
(GPU memory with `qwen3.6:35b` loaded: ~11.3 GB of 12 GB).

## Quality: a 12-task comparison

Twelve starter tasks (code, shell, extraction, tool calls, reasoning, instructions, writing) with automatic checks,
thinking off, temperature 0, judge `qwen3.6:35b`. The runner belonged to the earlier OpenCode harness (tag
`opencode-harness`, `harness/tools/bench`).

| Model | Score | Tokens/s | Total time |
|---|---|---|---|
| `qwen3.6:35b` | **12/12** | 77.5 | 76 s |
| `qwen3.5:9b` | 10/12 | 63.4 | 88 s |
| `huihui_ai/qwen3.5-abliterated:9b` | 9/12 | 69.1 | 141 s |

- Both 9B models wrote a `dedupe` that crashes on lists, and answered the tokens-to-seconds question with a wrong
  number and no working. The abliterated model also rambled past 8,000 tokens on the scheduling puzzle.
- The judge is one of the contestants. Judged tasks are a sanity check, not a verdict.

A harder, end-to-end test (build a playable flight simulator from one sentence, through Pi) is in [flight-sim-benchmark.md](flight-sim-benchmark.md).

## Ollama or llama.cpp

Same GGUF files, same machine, llama.cpp v1.1.1 built with CUDA against Ollama 0.40.21 (whose runner is llama.cpp).
Median of 3 runs; llama.cpp's figure is the best of the settings tried.

| Model | Ollama generation | llama.cpp generation | Ollama prompt reading | llama.cpp prompt reading |
|---|---|---|---|---|
| `qwen3.6:35b` | 74.2 tok/s | 72.3 tok/s | 534 tok/s | 605 tok/s |
| `qwen3.5:9b` | 63.6 | 70.1 | 3,077 | 3,471 |
| `qwen3.8:27b` | 10.8 | 7.9 (five settings tried) | 452 | - |

No reason to leave Ollama on this machine: it already keeps the 35B's experts in RAM and its shared layers on the GPU.

## Does the server re-read the conversation on every turn?

No, as long as the earlier part of the prompt is unchanged. Measured through the proxy on `qwen3.6:35b`
(a hybrid recurrent/attention model, for which llama.cpp has open reports of full re-reads).

A 6-turn chat that starts with an 8,100-token message:

| Turn | Prompt tokens | Reused from cache | Wait for first token |
|---|---|---|---|
| 1 | 8,129 | 0 | 28.1 s (includes loading the model) |
| 2 | 8,145 | 8,125 | 0.19 s |
| 3-6 | 8,164-8,242 | all but ~23 | 0.19-0.58 s |

An agent run with 24 tool results of about 1,450 tokens each:

| Policy | Full re-reads in 24 steps | Cost of each | Other steps |
|---|---|---|---|
| Clear old results every 4 (the earlier policy) | at steps 8, 12, 16, 20, 24 | 13-14 s | ~3.1 s |
| Clear when tool output passes a high mark, down to a low mark (now; measured with marks at 48,000 and 16,000 characters) | once, at step 17 | 16.8 s | ~3.2 s |

Changing anything earlier in the conversation throws the whole cache away (reused tokens drop to 0), so the proxy
now changes history rarely and in one big step. The shipped marks are lower (36,000 and 12,000 characters) because
code-like text runs nearer 2 to 3 characters per token and the window is 32K. The ~3 s on ordinary steps is the new tool result being read
(about 1,450 tokens at ~500 tokens/s).

## Does the harness help? Four tests on the 35B

All four ran `qwen3.6:35b` through Pi in the sandbox, in December 2026. The samples are small (three to five
runs), so read them as directions, not as rates.

### A reading task that does not fit in the window

Pi gets a folder of 24 meeting notes (about 29,000 tokens; the window is 32,768) and must report three facts
from every note in three unusual formats (`bench/long-read`). "Facts right" is the share of 75 facts; each
cell lists the runs one by one.

First round, with the proxy's budgets counted in characters:

| Proxy setting | Facts right | Formats followed | Minutes | Compactions by Pi |
|---|---|---|---|---|
| No proxy | 1% / 1% / 4% | 0% / 0% / 0% | 5.7 | 2.0 |
| Default (clear above 36,000 characters, keep the last 4 results) | 100% / 1% / 36% | 0% / 0% / 100% | 7.3 | 0.3 |
| Default, keep the last 10 | 0% / 0% / 0% | 0% / 0% / 0% | 7.6 | 0.7 |
| Roomier (clear above 60,000 characters, keep 6) | 0% / 100% / 99% | 0% / 100% / 100% | 5.6 | 0.3 |
| Default + `notes` extension | 80% / 100% / 0% | 100% / 100% / 0% | 10.4 | 0.0 |
| Roomier + `notes` | 0% / 3% / 4% | 0% / 0% / 0% | 12.2 | 2.3 |
| Default + reply room (`context_tokens`) | 100% / 4% / 3% | 100% / 0% / 0% | 10.9 | 1.0 |
| Roomier + reply room | 1% / 1% / 1% | 0% / 0% / 0% | 4.1 | 1.7 |

The same setting scored 100%, 1% and 36%, so this round could not rank the settings. One cause was the
budget itself: a character count let two 8,000-character results through at 12,000 tokens. The proxy now
budgets in estimated tokens (`proxy/ctx-proxy`), and the two main settings were run again, five times each:

| Proxy setting | Facts right | Formats followed | Minutes | Compactions by Pi |
|---|---|---|---|---|
| Default (clear above about 10,000 tokens, keep 4) | 100% / 100% / 72% / 100% / 100% | 100% in all five | 10.2 | 0.4 |
| Roomier (clear above about 17,000 tokens, keep 6) | 0% / 4% / 0% / 3% / 0% | 0% in all five | 5.4 | 2.2 |

- **Without the proxy the task fails every time.** Pi's own compaction is then the only safeguard, and it
  loses what was read early.
- **The default is the setting to use.** With token budgets it got every fact in four runs of five.
- **Keeping more is worse, not better.** The roomier setting failed all five runs. Those are also the runs
  where Pi compacted the conversation (2.2 times a run against 0.4), which is the likely cause.
- **`notes` and reply room showed no gain.** Both were only tested with character budgets, where nothing
  could be told apart, and have not been run again. `notes` stays off, and `context_tokens` keeps its
  default of 0 (off).

### Memory across sessions

Four short sessions each mention a lasting fact in passing (indent with tabs; tests live in `checks/`; the
staging server and the deploy day; never edit `legacy/`), among remarks that should not be kept. Three new
sessions then get tasks where those facts matter (`bench/memory/run.py`).

| Condition | Round | Facts acted on | Memories stored | Of them noise |
|---|---|---|---|---|
| `memory` on | 1 | 3 of 5 | 3 | 0 |
| `memory` on | 2 | 4 of 5 | 4 | 0 |
| `memory` on | 3 | 4 of 5 | 3 | 0 |
| off | 1 to 3 | 0 of 5 each | 0 | 0 |

- The server, the deploy day and `legacy/` carried over in all three rounds. Tabs carried over in two.
  "Tests live in `checks/`" never did.
- Nothing irrelevant was saved.
- The cost is about 410 tokens on every prompt, plus the list of what is stored.

### Memory tidy-up

`pi-memory-consolidate` was given a store seeded with three duplicates, two contradictions and two one-off
remarks among unrelated memories (`bench/memory/consolidate.py`).

| Round | Proposals | Duplicates found (of 3) | Contradictions settled (of 2) | One-offs dropped (of 2) | Wrong proposals |
|---|---|---|---|---|---|
| 1 | 7 | 3 | 2 | 2 | 0 |
| 2 | 0 | 0 | 0 | 0 | 0 |
| 3 | 7 | 3 | 2 | 2 | 0 |

Two rounds found everything and proposed nothing wrong. One round came back empty. An unrelated memory was
never touched. That fits how the tool is used: it only writes proposals, so an empty night costs nothing.

### A lessons playbook on the flight-sim build

Three lessons about loading three.js (`bench/flight-sim/lessons.md`) were given to the model at the start of
the [flight-sim build](flight-sim-benchmark.md). Levels are from the automatic judge, not checked by hand;
"responds" is its top level and is not the same as playable.

| Model | Setup | Builds | Judge's level |
|---|---|---|---|
| Qwen 3.6 35B | lessons only | 3 | 2 respond to the keys; 1 broken on a library path |
| Qwen 3.5 9B | lessons only | 3 | 3 broken |
| Qwen 3.5 9B | lessons and `check_page` | 3 | 3 broken; one ran to the 30-minute limit |

The lessons did not rescue the 9B, even together with the page check. The 35B's builds responded in two of
three, about what the page check alone gave it. `playbook` stays off by default.

## Image generation

Z-Image-Turbo, 4-bit (nf4), 9 steps, 1024×1024, run over SSH from the Mac (`~/imagegen/imagine.py`):

| Step | Time |
|---|---|
| Unload chat model, load the image pipeline | ~20 s |
| Generate | 13–16 s |
| Whole call, including copying the PNG to the Mac | ~38 s |

The pipeline exits after each image, so every call pays the load time. That is the price of running nothing in the
background on the server.

## A long build: the physics sandbox

One job of an hour or more: an engine, a command-line runner, a browser app, tests and a README from a written
brief, scored by 25 hidden tests against the runner. With the harness as it was, qwen3.6 passed 1 of 25 in 180
minutes, and inkling and qwen4 produced no runner. With the six parts described in
[long-builds.md](long-builds.md), qwen4 passed 13 to 20 of 25 in five of seven one-hour runs, and inkling passed 19
of 25 in 90 minutes. The tables for every run, and what is still unsolved, are in that document.
