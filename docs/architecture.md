# Architecture

For a step-by-step picture, open [request-flow.html](request-flow.html) in a browser: it follows one request
across the diagram and shows what each part does, including how `pi-team` picks an expert and checks a plan's tasks. [context-proxy.html](context-proxy.html) explains the proxy alone,
with a simulator for trying its settings on a session.

## Parts

| Part | Where | Listens on | Job |
|---|---|---|---|
| Pi (`pi`, `pi-host`) | Mac | - | The agent: four tools (read, write, edit, bash) and a terminal UI |
| SSH tunnel (`local.llm.tunnel`, launchd) | Mac | 127.0.0.1:11435, :3300 | Carries model calls and the Langfuse UI to the server |
| `ctx-proxy` (systemd user unit) | server | 127.0.0.1:11435 | Rewrites old tool output, traces each call |
| Ollama | server | 127.0.0.1:11434 | Serves `qwen3.6:35b`, 32K window, kept loaded 30 minutes |
| Langfuse (Docker Compose) | server | 127.0.0.1:3000 | Stores and shows traces |
| `langfuse-retention.timer` | server | - | Deletes traces older than 7 days, daily at 04:30 |
| `pi-team` | Mac | - | Routes a request to one expert, plans checked tasks, runs a fresh Pi per task ([agent-library.md](agent-library.md)) |
| Pi extensions `small-writes`, `lean-context`, `phase-effort`, `state-card`, `steer` | Mac, inside Pi | - | Keep a long job inside the window: limit the size of a write, replace old steps with notes, set thinking by phase, replace Pi's summary with a card from the disk ([long-builds.md](long-builds.md)) |
| `laya`, `qwen3-embedding:0.6b` | server, in Ollama | through the proxy | Small models that choose the expert; the embedding model runs on the processor |
| `kiwix-serve` | server | 127.0.0.1:8090 | The offline reference library (Wikipedia, Stack Exchange, Wikibooks, iFixit, survival guides, 185 GB), searched first by the research tools |
| `pdf-library` (`server/library/pdfserve.py`) | server | 127.0.0.1:8091 | Full-text search over the library's PDF books (144 documents, 17k pages, SQLite FTS5 built by `pdfindex.py`); the research tools add up to 3 PDF pages to each search |

`pi` in Docker reaches the tunnel through `host.docker.internal`; `pi-host` uses `127.0.0.1`. Both send
OpenAI-style chat requests to `/v1/chat/completions` on the proxy.

## Why one proxy and no gateway

There is one user, one model and one server, so a single chokepoint is enough: every model call passes through
`ctx-proxy`, which is the only place that changes prompts and the only place that records them. A gateway layer
(LiteLLM, Langfuse's gateway) earns its keep when there are several providers, keys, budgets or fallbacks to manage.
Pi already switches between providers itself, so adding a hosted model later is an entry in `models.json`, not a
new service. If a second machine is added for utilities, the proxy and Langfuse can move there unchanged: only
the tunnel's target and the proxy's `CTX_PROXY_UPSTREAM` change.

## What the proxy does to a request

Agents resend the whole conversation on every step. Two measured facts on this stack decide the policy
([numbers](benchmarks.md#does-the-server-re-read-the-conversation-on-every-turn)):

1. If the earlier part of the prompt is byte-identical, the server reuses its cache and reads only the new text
   (0.2 s to first token on an 8,000-token chat).
2. If anything earlier changes, the cache is thrown away and the whole prompt is read again (13 to 17 s on 7,000
   tokens).

So the proxy:

- leaves tool output alone until the total still in the prompt passes `high_tokens` (10,000), then replaces the
  oldest results with one-line stubs until it is under `low_tokens` (3,500). Results under `min_tokens` (230) go
  only if the larger ones were not enough. Never cleared: the latest `keep` (4) results, and any result from the
  model's latest step, which it has not seen yet (Pi can read two dozen files in one step). A stub names the tool
  call and quotes the first line of what it replaced, so the model knows what it ran;
- after a clear, waits for at least `high_tokens` minus `low_tokens` of new output before the next one, even when
  the four protected results alone are above the low mark. Without that, every large new result cleared the one
  that had just left the protected window, and each clear costs a full re-read;
- decides this from the history alone, replaying it result by result, so the same conversation always gets the same
  stubs and the prompt changes only at those rare steps;
- cuts any single result over `cap_tokens` (3,400) when it first appears, with a note to read the rest in slices.
  When one step returns many results, each is cut to a share of `high_tokens` (never below 400) so they fit
  together. A result cut on arrival never invalidates the cache later.
- passes on only the parts of Ollama's API that agents use (chat, embeddings, model list and details, the routing
  model). Pulling, creating, copying and deleting models is refused with 403, because the sandbox reaches this port;
  `"management_api": true` in its config lets them through.

`proxy/test_ctx_proxy.py` checks each of these, and the faults a review found in earlier versions, against a fake
model server (`python3 proxy/test_ctx_proxy.py`, standard library only).

The sizes are estimated tokens, not characters. Characters mislead badly on tool output: measured on the 35B,
prose and code run 3.6 characters per token, but logs and file listings 1.7, JSON 1.9, key material and hex 1.2 to
1.4, and plain numbers 1.0 (every digit is a token). Under the earlier character limits one step that printed
16,000 characters of SSH host keys took 12,000 tokens, over a third of the window, and nothing was cut. The estimate
(`tokens_of` in the proxy) was fitted to the model's own counts on nine kinds of output and is within 14% on seven
kinds it was not fitted on. Limits given the old way (`high_chars` and so on) still work and are read as prose.

This is observation masking, which matched LLM summarization on solve rate at lower cost in the study the design
follows (Lindenbauer et al. 2025; see the [review](research/context-and-memory.md)). Pi's own compaction
(a model-written summary) stays on as the backstop: it starts when the prompt passes 24,576 tokens
(`reserveTokens` 8,192) and keeps the last 8,000 tokens.

The proxy clears tool *results*. On a long build the model's own calls are as large: in one three-hour run it wrote
208,000 characters of file contents against 184,000 characters read. The `lean-context` extension clears those
inside Pi, and `phase-effort` sets how much the model thinks in each phase; both are described in
[long-builds.md](long-builds.md).

Settings: `~/ctx-proxy/config.json` on the server, read on every request. `"enabled": false` passes requests
through untouched; `"trace": false` stops tracing; `"dump": true` keeps the last request in `logs/` for debugging.

## What is traced

One Langfuse trace per user turn, one generation per model call, grouped into sessions (a session is identified
by its first user message). Each generation carries the messages as sent after rewriting, the reply including
reasoning and tool calls, token counts split into computed and cached, time to first token, and how many tool
results were cleared or cut. The log `~/ctx-proxy/logs/ctx-proxy.log` has the same numbers, one JSON line per call.

The number to watch is cached tokens against prompt tokens: a call with a large prompt and zero cached tokens
is a full re-read, and should only happen at the start of a session, after a clearing step, or after a compaction.

Self-hosted Langfuse has a retention setting only in its Enterprise edition, so `proxy/langfuse-retention` deletes
old traces through the public API. Change the number of days in `~/langfuse/retention-days`.

ClickHouse, which Langfuse stores traces in, also logs about itself: in six days of use that was 1.7 GB against 64 MB of
trace data. `proxy/clickhouse-logging.xml` and `proxy/clickhouse-profiler.xml` set it to log warnings only, turn its
profilers off, and keep its own log tables for 7 days.

## Planned: memory and a harness that improves

From the [literature review](research/context-and-memory.md), in order. Each stage is judged on the traces before
the next is built.

1. **Done**: measure cache reuse per call; clear tool output rarely and deterministically; cap results on arrival.
2. Tune the marks and the keep-window on real sessions (the study's best keep-window was 10 turns; this uses 4
   results). Lower Pi's per-tool output limits so less needs cutting.
3. A notes file the agent rewrites and that is recited at the end of the prompt, so goals survive clearing and
   compaction (a Pi extension).
4. Long-term memory as dated plain files searched with grep, no vector store or graph to begin with.
5. Consolidation while the machine is idle, producing proposed edits for review, never applying them.
6. A playbook of itemized lessons with use counters, changed one item at a time and only with approval.
   Whole-file rewrites by the model degrade over time (ACE, 2025).
