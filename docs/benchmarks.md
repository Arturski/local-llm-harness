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

## Image generation

Z-Image-Turbo, 4-bit (nf4), 9 steps, 1024×1024, run over SSH from the Mac (`~/imagegen/imagine.py`):

| Step | Time |
|---|---|
| Unload chat model, load the image pipeline | ~20 s |
| Generate | 13–16 s |
| Whole call, including copying the PNG to the Mac | ~38 s |

The pipeline exits after each image, so every call pays the load time. That is the price of running nothing in the
background on the server.
