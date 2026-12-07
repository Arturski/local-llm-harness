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

## Not measured

Answer quality. These numbers are speed only. Measure quality on your own tasks before choosing a default.
