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

OpenCode's first request of a session (about 7,600 tokens of system prompt and tools) is read at about
3,100 tokens/s by `qwen3.5:9b`.

## Power matters

| Condition | `qwen3.5:9b` tokens/s | GPU power |
|---|---|---|
| Battery | 30–42 | ~41 W |
| Mains | 64 | ~90 W |

## Context size

Raising the context from 16K to 32K left all three fast models fully on the GPU with no speed change
(GPU memory with `qwen3.6:35b` loaded: ~11.3 GB of 12 GB).

## Quality: your own benchmark

`bench` scores models on tasks you write in `~/harness/bench/tasks.yaml` on the Mac. Each task has a prompt and automatic checks:
expected strings, a regex, JSON fields, Python tests the answer's code must pass, an expected tool call, a word
limit, or a rubric for a judge model. Answers from all models are collected first, then judged by one model, so the
GPU doesn't swap models for every task. `bench show` prints what failed and the answer.

The repository ships 12 starter tasks (code, shell, extraction, tool calls, reasoning, instructions, writing).
**Replace them with tasks from your own work**: that's the point. Results on the starters, thinking off, temperature 0,
judge `qwen3.6:35b`:

| Model | Score | Tokens/s | Total time |
|---|---|---|---|
| `qwen3.6:35b` | **12/12** | 77.5 | 76 s |
| `qwen3.5:9b` | 10/12 | 63.4 | 88 s |
| `huihui_ai/qwen3.5-abliterated:9b` | 9/12 | 69.1 | 141 s |

- Both 9B models wrote a `dedupe` that crashes on lists, and answered the tokens-to-seconds question with a wrong
  number and no working. The abliterated model also rambled past 8,000 tokens on the scheduling puzzle.
- All three wrote the correct tool calls, JSON extraction, systemd timer and shell command, and scored 5/5 on both judged writing tasks.
- The judge is one of the contestants. Judged tasks are a sanity check, not a verdict.

## Image generation

Z-Image-Turbo, 4-bit (nf4), 9 steps, 1024×1024, through `bob image` from the Mac:

| Step | Time |
|---|---|
| Unload chat model, load the image pipeline | ~20 s |
| Generate | 13–16 s |
| Whole `bob image` call, including copying the PNG to the Mac | ~38 s |

The pipeline exits after each image, so every call pays the load time. That is the price of running nothing in the
background on the server.
