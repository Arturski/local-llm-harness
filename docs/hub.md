# The hub: dashboard, voice and images

`hub/` is a small FastAPI app (`bob-hub`, a systemd **user** service) that adds what OpenCode's web UI
doesn't have. One page, four tabs, built for a phone:

| Tab | What it does |
|---|---|
| **Status** | GPU load, memory, temperature and power; loaded models; battery and power profile; CPU, RAM, disk; service health; token use per day and per model (from OpenCode's database); scheduled jobs with their last result; memory index size; last benchmark. "Free GPU" unloads everything. |
| **Voice** | Tap, talk, tap. Speech goes to the agent you pick (`quick` by default), which can use all its tools; the reply is read aloud. Conversations also appear in the OpenCode web UI. A text box works too. |
| **Images** | Text-to-image on the GPU, with a gallery of everything in `~/images`. |
| **Bench** | Results of `bench run`. |

## Access

- Listens on `127.0.0.1:8100` only. On the machine: `http://127.0.0.1:8100`.
- From the phone: `tailscale serve --bg --https=10000 http://127.0.0.1:8100` gives
  `https://<machine>.<tailnet>.ts.net:10000`. **The microphone only works over HTTPS**, so voice needs this.
- Every request, the page included, needs the OpenCode web password (any user name; `webpw` shows it), or
  `Authorization: Bearer <token>` with the token from `~/.config/bob-hub/token`. The `hub` command and agent tools use the token.
- On Android Chrome: menu → "Add to Home screen" gives it its own icon.

## Voice

| Step | Engine | Where | Time |
|---|---|---|---|
| Speech to text | faster-whisper `large-v3-turbo` | GPU when ≥1.6 GB VRAM is free, else CPU (8 threads) | ~0.3 s GPU, ~4 s CPU |
| Agent | OpenCode server API, chosen agent | GPU | ~1–4 s with `quick` |
| Text to speech | Kokoro 82M (ONNX), voice `af_heart` | CPU | ~0.7 s per sentence or two |

- Whisper processes a fixed 30-second window, so CPU time barely depends on how long you talk.
  On the GPU it uses ~1.2 GB and unloads after 2 idle minutes so it doesn't crowd out a big chat model.
  With `qwen3.6:35b` loaded the card is full and Whisper falls back to the CPU.
- The voice turn adds a system note: you're speaking, answer in up to three plain sentences, and for questions
  about the machine run a command instead of saying "I can't". Small models otherwise claim they have no access.
- Kokoro speaks English (also es, fr, it, pt, hi, ja, zh with other voices); Whisper understands ~100 languages.
- Settings (environment variables in `~/.config/systemd/user/bob-hub.service`):
  `HUB_STT_DEVICE=auto|cpu|cuda`, `HUB_STT_THREADS`, `HUB_STT_MODEL`, `HUB_TTS_VOICE`.

## Images

- Model: **Z-Image-Turbo** (6B, Apache 2.0) through diffusers, with the transformer and text encoder loaded in
  4-bit (bitsandbytes NF4) so the whole pipeline fits in ~7 GB of a 12 GB card. 9 steps, no guidance.
- Generating **unloads the chat models first**: they don't both fit. Loaded, the pipeline takes up to ~11.6 GB.
  - Images made by agents (`bob_generate_image`) or `hub image` **free the GPU right after**, so the agent's
    model can load again. Each one takes ~25 s (~10 s loading, ~14 s generating at 1024×1024).
  - The Images tab keeps the pipeline loaded for 60 idle seconds (`HUB_IMAGE_IDLE`), so follow-up images
    take ~14 s. The voice tab frees it before talking to an agent.
  - Chatting in the OpenCode web UI within that minute fails with "cudaMalloc failed: out of memory".
    Wait a minute or tap "Free GPU" on the Status tab, then retry.
- Images are saved in `~/images` as PNG with the prompt, seed and model in the file's metadata.
- From the shell: `imagine "a lighthouse in a storm, oil painting"` or `hub image "…" -W 1344 -H 768 --seed 7`.
- Agents have a `bob_generate_image` tool, so "make me an image of …" works in any agent.
- Ollama's own image generation (`x/z-image-turbo`) only runs on Apple Silicon (MLX); on Linux it reports
  "requires MLX support", which is why the hub runs its own pipeline.

## Images going in

All four chat models read images (Ollama lists `vision`). `opencode.json` marks them with
`"attachment": true` and image input, so you can attach a picture or screenshot in the web UI, or
`opencode run -f photo.png "what's in this?"`.

## Command line

```bash
hub status                          # everything on the Status tab, as JSON
hub unload                          # free the GPU: chat, image and voice models
hub image "prompt" [-W 1024 -H 1024 --seed N]
hub transcribe recording.m4a        # any audio or video file
hub speak "text" -o out.wav [--voice af_heart]
hub-url                             # the phone address
```

## Files

| Path | What |
|---|---|
| `~/hub/app.py`, `~/hub/static/` | the app |
| `~/hub/run` | start script: puts the CUDA 12 libraries Whisper needs on the library path |
| `~/hub/.venv/` | Python packages (~7 GB: PyTorch, diffusers, faster-whisper, …) |
| `~/hub/models/` | Whisper (1.6 GB), Kokoro (0.3 GB), Z-Image-Turbo (~20 GB) |
| `~/.config/bob-hub/token` | API token for local scripts |
| `~/images/` | generated images |

Logs: `journalctl --user -u bob-hub -f`. Restart: `hub-restart`.
