# Sharing the GPU: llm-gate

One GPU, two kinds of users: you at this machine (Pi, the agent team, benchmarks) and other machines that want
the same models over Tailscale, such as a VPS. Ollama on its own serves
requests in arrival order, so a VPS batch of 45 calls would make you wait minutes for every reply.

`server/gate/llm-gate` is a small queue in front of Ollama (Python, no dependencies):

```
local clients ──> 127.0.0.1:11434 ─────────────┐
                                                ├─> llm-gate ──> Ollama on 127.0.0.1:11433
VPS ──> Tailscale ──> <server>:11434 (API key) ─┘
```

- **You first.** Model calls run one at a time. When the GPU frees up, a waiting local call always goes next;
  remote calls go in arrival order after that. A call already running is never cut off, so the most you wait is
  the one call in progress.
- **The VPS waits its turn.** Remote calls queue behind yours and run as soon as the GPU is free, however long
  that takes; nothing is turned away. (Optional limits exist, `max_wait` and `remote_queue` below, but are off.)
- **Only what the VPS needs.** Remote callers need a key (sent as the OpenAI `api_key`) and can reach model calls
  and model lists only: no pulling, deleting or creating models. The gate listens on the Tailscale address only,
  never on the LAN or the internet.
- **Nothing local changes.** Ollama moves to port 11433 and the gate takes 11434, so the Mac's tunnel, the
  context proxy and the `ollama` command on the server keep working unchanged.
- A local job can step back behind the VPS with the header `X-Gate-Priority: low` (long benchmarks).
- `curl http://127.0.0.1:11434/gate/status` shows what runs and what waits. The log
  (`~/llm-gate/logs/gate.jsonl`) has who, model, wait and duration per call, never prompts or keys.

Tested with a fake slow model: a local call sent after two remote calls ran before both; with the optional
limits switched on, a remote call that found the queue full got 503 at once and one that waited past the limit
got 503 with `Retry-After`. Against the
real server: no key gives 401, `/api/pull` from outside gives 403, a chat call over Tailscale answers.

## Install (on the server)

```bash
cd server/gate && ./install.sh          # needs sudo once, for the Ollama port drop-in
~/llm-gate/llm-gate --new-key vps       # one key per remote machine; it is printed once and kept in ~/.config/llm-gate/keys
./install.sh --undo                     # back to plain Ollama on 11434
```

Settings are in `~/.config/llm-gate/config.json`: `max_wait` (seconds a remote call may queue; 0 = no limit,
the default), `remote_queue` (how many may wait; 0 = no limit, the default), `call_timeout` (seconds one call may run; 0 = no limit, the default: a call stops when its caller hangs up, so bound it with the client's timeout), `slots` (calls at once; keep 1 unless Ollama's `OLLAMA_NUM_PARALLEL` is raised).

## Connecting a VPS

1. **Put the VPS on the tailnet.** On the VPS, install Tailscale from tailscale.com and run `tailscale up`
   (with a tagged auth key if you want it tagged, for example `tag:vps`).
2. **Limit what it can reach** (recommended). In the Tailscale admin console's access policy, let the VPS reach
   this server's port 11434 and nothing else on your network:
   ```json
   {"tagOwners": {"tag:vps": ["autogroup:admin"]},
    "grants": [{"src": ["tag:vps"], "dst": ["<server's Tailscale name or tag>"], "ip": ["tcp:11434"]}]}
   ```
   The default policy lets every device reach every other one, so this rule only limits the VPS once the
   default "allow all" rule is narrowed to your own devices. Check the policy preview before saving.
3. **Give it the key.** On the server: `grep '^vps ' ~/.config/llm-gate/keys | cut -d' ' -f2`, and put it in the
   VPS's environment (not in the code).
4. **Point the pipeline at it:** base URL `http://<server's Tailscale name>:11434/v1`, API key as above, the model
   tag chosen in the benchmark. Set the client timeout long (or off): a call waits for whatever you are running
   on the server, then runs.
5. **Check from the VPS:** `curl -H "Authorization: Bearer $KEY" http://<server>:11434/v1/models`.

## What it does not do

- **Model switching costs time.** Only one large model fits on the GPU. If the VPS uses a different model from
  the one you are using, each switch reloads a model (10 to 30 seconds). Using the same model on both sides
  avoids it.
- **No preemption.** A long remote call that has started finishes before your next call starts.
- The gate is one more process in the path: if it stops, nothing reaches Ollama until systemd restarts it
  (2 seconds). `./install.sh --undo` removes it entirely.
