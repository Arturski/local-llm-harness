# Context and memory for a local-model coding harness: literature review

Date: 2026-12-09. Scope: one user, one 12 GB GPU server running Ollama (llama.cpp runner) with a 35B hybrid mixture-of-experts model (32K window) and a 9B model (64K window), the Pi coding agent on a Mac, and a small rewriting proxy (ctx-proxy) between them.

How to read the evidence labels: **[paper]** is a peer-reviewed paper or arXiv preprint with an evaluation; **[vendor]** is an engineering post or product documentation; **[field report]** is a GitHub issue or personal blog. Numbers are quoted from the pages opened; where a claim rests on one source or on the authors' own benchmark, that is stated. Speed estimates marked *estimate* are arithmetic on the speeds given for this setup (about 530 tokens/s prompt processing and 74 tokens/s generation on the 35B model), not measurements.

## 1. Summary: ranked recommendations

> **Measured since this review was written** (December 2026, see [benchmarks](../benchmarks.md#does-the-server-re-read-the-conversation-on-every-turn)):
> on Ollama 0.40.21 the default model does reuse its prompt cache between turns when the earlier prompt is unchanged
> (0.2 s to first token on an 8,000-token chat), and loses all of it when earlier history changes (13 to 17 s).
> Recommendations 1 and 3 are implemented in `proxy/ctx-proxy`, and its clearing policy was changed from fixed
> batches to a high and low mark for that reason. All 51 arXiv citations below were checked against arXiv's records;
> the other sources and the items in section 5 were not independently re-verified.

Ranked by expected benefit per unit of effort.

1. **Measure cache reuse per turn before changing anything else (Langfuse).** The default model is a hybrid recurrent/attention architecture ([model card](https://huggingface.co/Qwen/Qwen3.6-35B-A3B)), and there are field reports of llama.cpp silently reprocessing the whole prompt every turn for exactly this model family ([issue 22384](https://github.com/ggml-org/llama.cpp/issues/22384), [issue 24714](https://github.com/ggml-org/llama.cpp/issues/24714)). A miss on a 24K-token context costs about 45 s (*estimate*). Ollama's chat response reports prompt tokens, cached prompt tokens and prompt-evaluation time ([API docs](https://docs.ollama.com/api/chat)); log all three per request from ctx-proxy.
2. **Freeze the prompt prefix.** Identical system prompt, tool list, template options and thinking setting for the whole session; dates and other volatile text only at the tail; no side requests (titles, summaries) on the same model slot mid-task. Evidence: formal and measured results on provider caches ([Kumar 2026](https://neurips.cc/virtual/2026/162685), [Lumer et al. 2026](https://arxiv.org/abs/2601.06007)) and consistent vendor guidance. Proxy change plus an Ollama/template setting.
3. **Bound tool results when they first enter the context, not afterwards.** A result trimmed at insertion never invalidates the cache; a result rewritten later always does. The current 20,000-character cap is roughly 15% of a 32K window per result. Evidence: finding the answer in a tool response degrades 7 to 91% as the response gets longer ([LongFuncEval](https://arxiv.org/abs/2505.10570)). Pi extension (`tool_result` hook) or proxy; always state what was cut and how to get the rest.
4. **Keep observation masking as the main in-session mechanism; do not replace it with LLM summarization.** Masking roughly matched summarization on solve rate and was cheapest in four of five configurations; the study includes a 32B open model ([Lindenbauer et al. 2025](https://arxiv.org/abs/2508.21433)). Tune the keep-window (the paper's best was 10 turns, the proxy keeps 4) and batch size against measured cache cost.
5. **Run the model well below its window and make compaction rare and safe.** Small models degrade early as context fills ([Chroma 2025](https://www.trychroma.com/research/context-rot), [NoLiMa](https://arxiv.org/abs/2502.05167), [Bud ContextCompact](https://arxiv.org/abs/2610.25516)); compaction silently drops constraints ([Salle et al. 2026](https://arxiv.org/abs/2610.31778)). Check Pi's compaction settings for a 32K window and pin constraints through compaction with a `session_before_compact` hook.
6. **Give the agent a notes/todo file it rewrites and re-reads.** Structured note-taking and "recitation" put goals at the end of the context where small models attend best ([Liu et al. 2023](https://arxiv.org/abs/2307.03172), [Du et al. 2025](https://aclanthology.org/2025.findings-emnlp.1264)). Mostly vendor evidence for the practice itself. Pi extension plus a file convention.
7. **Keep long-term memory as files; add plain text search over notes and raw sessions next to the embedding index; do not build a graph.** A grep-only baseline was among the strongest of twelve memory systems across five scenarios ([Chen et al. 2026](https://aclanthology.org/2026.aacl-long.211/)); a filesystem agent beat a published graph-memory score on LoCoMo ([Letta 2025](https://www.letta.com/blog/benchmarking-ai-agent-memory), vendor). Memory layout change.
8. **Consolidate memory offline, when the machine is idle, producing proposals rather than edits.** Offline consolidation is supported by [sleep-time compute](https://arxiv.org/abs/2504.13171) and [LightMem](https://arxiv.org/abs/2510.18866); on a one-model server it also avoids evicting the working cache. Cron job on the server.
9. **Let the harness evolve through an itemized playbook with counters and human approval, changed only between sessions.** [ACE](https://arxiv.org/abs/2510.04618) shows itemized incremental updates work and whole-file rewrites collapse; [Gloaguen et al. 2026](https://arxiv.org/abs/2602.11988) show context files often do not help and cost over 20% more. Memory layout plus review step.
10. **Use sub-agents or branches sparingly, and consider running llama-server directly if several conversations must stay warm.** Sub-agent gains are vendor-reported and for research tasks; on a single slot each switch evicts the parent's cache. llama-server has a host-RAM prompt cache and slot save/restore that I could not find exposed through Ollama.

## 2. What "not re-ingesting history" means on this stack

The agent re-sends the full conversation as text each turn. The server tokenizes it, compares it with what the model slot already holds, and computes only from the first differing token onward. So "not re-ingesting" is not a memory feature to add; it is a property to protect. With an append-only prompt, the work per turn is the new suffix; the total cost of a session falls from quadratic to linear in the number of turns ([Kumar 2026](https://neurips.cc/virtual/2026/162685), a formal result validated on two production models).

Things that break it on this stack:

- **Any change to earlier rendered tokens.** A changed system prompt, reordered tool definitions, a timestamp, non-deterministic JSON key order, or a proxy that rewrites old messages. Matching is on rendered tokens, not on the JSON sent ([Schmalbach 2026](https://www.vincentschmalbach.com/why-llamacpp-reprocesses-the-whole-prompt-after-every-tool-call-and-how-to-keep-the-kv-cache-warm/), field report; [Manus 2025](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus), vendor). ctx-proxy's stubbing is such a change; batching limits how often it happens but each batch recomputes everything after the earliest stubbed result.
- **Thinking traces.** By default the model's chat template keeps only the latest turn's reasoning, so the previous assistant turn is re-rendered differently on the next request. The model card documents a `preserve_thinking` option and says it "can improve KV cache utilization" ([model card](https://huggingface.co/Qwen/Qwen3.6-35B-A3B)). One closed pull request reports 0% cache hits caused by an empty `reasoning_content` field on replayed messages and a commenter seeing the same symptom with this exact model ([opencode PR 28352](https://github.com/anomalyco/opencode/pull/28352), field report, unmerged). The cost of preserving thinking is context: thinking tokens then stay in the window.
- **The hybrid architecture.** The 35B model interleaves three recurrent (Gated DeltaNet) layers per attention layer. Recurrent state is overwritten in place, so the server cannot roll back to an arbitrary token; it can only return to a saved *context checkpoint* ([Particula 2026](https://particula.tech/blog/prompt-reprocessing-swa-hybrid-models-kv-cache), field report). If no checkpoint precedes the point of divergence, the whole prompt is reprocessed. Whether this is a bug or expected is disputed: a reporter measured turn-two prefill dropping from 12K tokens to 31 with a patch; the maintainer closed the issue saying nothing needed fixing ([issue 22384](https://github.com/ggml-org/llama.cpp/issues/22384)). llama-server's defaults are 32 checkpoints per slot with a minimum spacing of 8,192 tokens ([server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)); on a 32K window that is few restore points, so a mid-history edit may rewind much further than the edit itself. I could not verify how Ollama 0.40's runner configures this. This is the main reason for recommendation 1.
- **Unloading and slot contention.** The cache dies with the model (Ollama's default keep-alive is 5 minutes; this setup uses 30) and with any other conversation that takes the slot. Ollama's default is one parallel request per model on non-Apple backends, and each extra parallel slot multiplies the allocated context ([Ollama FAQ](https://docs.ollama.com/faq)). Pi's compaction call is itself "another conversation": it evicts the working cache, and the post-compaction prompt is new from the summary onward. Rough cost per compaction on the 35B: one to one and a half minutes (*estimate*).
- **A cached prefix is cheap, not free.** Every new token still attends to all cached tokens ([Together AI and Ollama 2026](https://www.together.ai/blog/making-open-models-work-for-long-horizon-agentic-workloads), vendor), and answer quality still falls with length (section 3.2).

## 3. Findings

### 3.1 Serving level

**What is measured.** On hosted APIs, prompt caching cut cost 41 to 80% and time to first token 13 to 31% across more than 500 agent sessions, and caching only the stable system prompt was more consistent than caching everything, because dynamic tool results break reuse ([Lumer et al. 2026](https://arxiv.org/abs/2601.06007), preprint). Misapplied caching with a system prompt that switches between phases cost 24.9% more than no caching ([Kumar 2026](https://neurips.cc/virtual/2026/162685)); that penalty is a provider pricing effect, but the underlying loss of reuse applies locally. Cache mis-integration is common and silent: a study of 120 caching pull requests in ten agent projects found most errors produce no runtime error ([Zhang et al. 2026](https://arxiv.org/abs/2610.34817), accepted at ICSE 2027).

**Layout rules** (vendor consensus, consistent with the papers above): stable content first, append-only history, deterministic serialization, volatile content last, tool definitions fixed for the session ([Manus 2025](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus); [Together AI and Ollama 2026](https://www.together.ai/blog/making-open-models-work-for-long-horizon-agentic-workloads)). The second post adds that changing reasoning effort mid-session can rewrite the first system block for some templates.

**Practical in llama.cpp today.**
- Prefix reuse is on by default (`cache_prompt`). `--cache-reuse` tries to reuse chunks after a removed middle section by shifting cache entries; it is off by default ([server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)). I found no evidence it works for recurrent layers.
- A host-memory prompt cache (`--cache-ram`, default 8,192 MiB) keeps evicted prompts in ordinary RAM and swaps the best-matching one back into the slot; merged October 2025 ([PR 16391](https://github.com/ggml-org/llama.cpp/pull/16391)). This is what makes several warm conversations possible on one slot. Checkpoints for hybrid models were observed at roughly 63 to 214 MiB each ([Particula 2026](https://particula.tech/blog/prompt-reprocessing-swa-hybrid-models-kv-cache)), which matters on a 30 GB machine already holding part of the model in RAM.
- Slot save/restore to disk (`--slot-save-path`, `POST /slots/{id}?action=save|restore`) exists ([discussion 13606](https://github.com/ggml-org/llama.cpp/discussions/13606)). One blog measured a 219 MB file for about 4K tokens and a 5K-token conversation resuming in 1.4 s instead of 9.9 s on a similar hybrid model ([ai-muninn 2026](https://ai-muninn.com/en/blog/kv-cache-disk-restore-7x), single field report). Automatic disk persistence was declined upstream; policy is left to the client.
- Through Ollama: keep-alive, parallel-slot count and cache quantization are exposed ([Ollama FAQ](https://docs.ollama.com/faq)). I did not find slot save/restore or the host-RAM cache exposed. Recent release notes mention persisting inactive conversation caches only for the Apple runner ([releases](https://github.com/ollama/ollama/releases)).
- Cache quantization: Ollama documents 8-bit as about half the memory with "no noticeable impact" and 4-bit as a larger loss, worse at long contexts (vendor statement, not a published measurement). In this model only one layer in four is attention, with two key/value heads, so the attention cache is already small and the gain is probably minor (my inference from the model card).

**Research-only for this setup.** [Prompt Cache](https://arxiv.org/abs/2311.04934) (Gim et al., MLSys 2024) precomputes attention states for reusable prompt modules (8x faster first token on GPU, 60x on CPU). [CacheBlend](https://arxiv.org/abs/2405.16444) (Yao et al.) reuses caches for chunks that are *not* at the start by recomputing a small subset of tokens (2.2 to 3.3x faster first token); this is the technique that would make mid-history edits cheap, and it is not in llama.cpp. [CacheGen](https://arxiv.org/abs/2310.07240) (Liu et al., SIGCOMM 2024) compresses caches 3.5 to 4.3x for transfer. [RAGCache](https://arxiv.org/abs/2404.12457) (Jin et al.) caches retrieved documents in a tree on vLLM. Compression research such as [KIVI](https://arxiv.org/abs/2402.02750) (2-bit quantization, ICML 2024) and [H2O](https://arxiv.org/abs/2306.14048) (eviction of low-attention tokens) reports small quality loss on the authors' tasks; a later benchmark of more than ten such methods across seven task types is titled as a warning about what is given up in return ([Yuan et al. 2024](https://arxiv.org/abs/2407.01527)). None of these has been evaluated on hybrid recurrent models as far as I found.

### 3.2 Context management inside a session

**How fast quality falls with length.** Position matters: accuracy is best when the needed text is at the start or end and worst in the middle ([Liu et al. 2023](https://arxiv.org/abs/2307.03172), TACL). When the question shares no keywords with the answer, 11 of 13 models fell below half of their short-context score at 32K tokens ([NoLiMa](https://arxiv.org/abs/2502.05167), ICML 2025). Length hurts even with perfect retrieval and blanked-out filler, by 13.9 to 85% across five models; having the model first restate the evidence helps ([Du et al. 2025](https://aclanthology.org/2025.findings-emnlp.1264), EMNLP Findings). Every model family in Chroma's 18-model study degraded with length, including open models of 8B and 32B ([Chroma 2025](https://www.trychroma.com/research/context-rot), vendor research report). In agent tasks, four large open-weight models lost 22 to 48% of their accuracy when environment descriptions grew from 8K to 32K tokens, and three frontier models lost 13 to 38% (computed from Table 1 of [LOCA-bench](https://arxiv.org/abs/2602.07962)). Multi-turn conversations with underspecified requests cost 39% on average, and models rarely recover from an early wrong turn ([Laban et al. 2025](https://arxiv.org/abs/2505.06120)), which argues for fresh sessions with a handoff note over endlessly long ones.

**Masking versus summarization.** The key study: in SWE-agent on SWE-bench Verified, replacing tool outputs older than 10 turns with a placeholder cut cost by about half in most configurations, was the cheapest strategy in four of five, and was statistically indistinguishable from LLM summarization on solve rate in most. For the 32B open model without thinking: raw 17.0% solved, masking 15.0%, summary 16.0%; with thinking: 23.0%, 24.6%, 24.8%; differences mostly within confidence intervals. Summaries made runs about 13 to 15% longer, apparently by encouraging the agent to keep going, and summary calls cannot reuse the cache ([Lindenbauer et al. 2025](https://arxiv.org/abs/2508.21433), NeurIPS 2025 workshop). The best window was scaffold-specific: 10 turns for SWE-agent, 58 for OpenHands. Anthropic reports 29% better performance from tool-result clearing alone on an internal evaluation and 84% fewer tokens on a 100-turn test ([Anthropic 2025](https://claude.com/blog/context-management), vendor, internal benchmark), and its documentation states the trade-off directly: clearing invalidates the cached prefix, so clear enough at once to be worth it ([context editing docs](https://platform.claude.com/docs/en/build-with-claude/context-editing)).

**Conflicting finding.** On LOCA-bench, deletion-based methods (tool-result and thinking clearing) gave only small changes, and letting the model process data in code instead of in context helped most; frontier models benefited more from these strategies than the open model tested ([LOCA-bench](https://arxiv.org/abs/2602.07962)). The likely reconciliation is task type: in software tasks the state lives on disk and can be re-read, in data-heavy tasks the tool output is the task.

**Compaction.** With a fixed scaffold, none of five compaction strategies beat plain self-summarization, and more aggressive ones cost some models up to 20 points. The first summary dropped about a third of the rules the agent had been given, and instructions about *how* to work were dropped about six times more often than descriptions of *what* to build ([Salle et al. 2026](https://arxiv.org/abs/2610.31778), preprint, frontier models). For small models specifically: a 1.2B model answered recall questions better from a compacted 16K context (0.335) than from the full 32K history (0.176); a 27B model on a 49K window improved from 41% to 53% on long coding sessions, but each summary took a median 161 s and erased the gain under a 45-minute budget ([Bud ContextCompact](https://arxiv.org/abs/2610.25516), single-team preprint evaluating its own product).

**Learned compression.** Guidelines optimized from failure analysis reduced peak tokens 26 to 54% and helped smaller models as agents by up to 46% ([ACON](https://arxiv.org/abs/2510.00615), ICML 2026). Compressing old observations into soft tokens kept a 4B agent working under a 32K limit (21.1% versus 11.1% solved) but requires training ([Zou et al. 2026](https://arxiv.org/abs/2609.31430)). These need training pipelines; not first steps here.

**Sub-agents and isolation.** Anthropic reports a multi-agent research system beating a single agent by 90.2% on an internal evaluation at about 15 times the tokens of a chat, with sub-agents returning 1,000 to 2,000-token summaries ([Anthropic 2025a](https://www.anthropic.com/engineering/multi-agent-research-system), [2025b](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), vendor). Cognition argues the opposite for coding: sub-agents lack the parent's implicit decisions ([Cognition 2025](https://cognition.com/blog/dont-build-multi-agents), opinion, no measurements). Trained variants of the idea work: branch-and-fold agents used a 10x smaller active context ([Context-Folding](https://arxiv.org/abs/2510.11967)), and treating a long input as a variable the model inspects with code beat compaction by a median 26% ([Recursive Language Models](https://arxiv.org/abs/2512.24601)). One preprint fine-tuned this setup's exact 35B model to manage its own context with two tools and an 8K working window, matching a frontier model with a 1M window on one synthetic benchmark ([Sandlund 2026](https://arxiv.org/abs/2610.02404), single author, under review). The evidence that *untrained* small models can do this reliably is missing.

**Just-in-time retrieval and notes.** Keeping references (paths, queries) in context and loading content on demand, plus a persistent notes file, is Anthropic's recommended pattern ([Anthropic 2025b](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)); the support is practice and examples, not controlled comparison. The memory tool plus clearing gave 39% on the same internal evaluation as above. Bounded, paginated file viewing as an interface design choice goes back to [SWE-agent](https://arxiv.org/abs/2405.15793).

**Per token, for small models:** bounded tool output, masking of old observations, a short recited plan, and a working context far below the window have the best support. LLM summarization is the most expensive option per token here because it is slow, cannot use the cache, and evicts it.

### 3.3 Long-term memory across sessions

**The systems.** [MemGPT](https://arxiv.org/abs/2310.08560) pages information between context and external stores under model control. [Generative Agents](https://arxiv.org/abs/2304.03442) adds periodic reflection that turns raw records into higher-level notes. [A-MEM](https://arxiv.org/abs/2502.12110) (NeurIPS 2025) writes linked, tagged notes and revises old ones; its authors report gains with 1B to 3B models served through Ollama, at about 1,200 tokens per memory operation (authors' evaluation on LoCoMo). [Mem0](https://arxiv.org/abs/2504.19413) extracts and consolidates facts, with a graph variant. [Zep](https://arxiv.org/abs/2501.13956) builds a time-aware knowledge graph. [HippoRAG 2](https://arxiv.org/abs/2502.14802) (ICML 2025) uses graph ranking over passages. [RAPTOR](https://arxiv.org/abs/2401.18059) retrieves from a tree of summaries. [MemoryOS](https://arxiv.org/abs/2506.06326) uses three tiers. [LightMem](https://arxiv.org/abs/2510.18866) (ICLR 2026) filters cheaply online and consolidates offline, reporting large token savings on GPT and Qwen backbones. [Sleep-time compute](https://arxiv.org/abs/2504.13171) shows that reasoning about a context before queries arrive cuts query-time compute about 5x at equal accuracy on its benchmarks.

**What the benchmarks show about simple baselines.**
- LoCoMo conversations fit in a modern context window. Zep's team measured a full-context baseline at about 73% against Mem0's best 68%, and restated its own score from the 65.99% in Mem0's paper to 75.14% ([Zep 2025](https://www.getzep.com/blog/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/), vendor, party to the dispute).
- A plain agent with file tools scored 74.0% on LoCoMo with a small hosted model, above Mem0's reported 68.5% graph result ([Letta 2025](https://www.letta.com/blog/benchmarking-ai-agent-memory), vendor).
- An independent audit found 6.4% of LoCoMo's answer key wrong and the usual LLM judge accepting 62.81% of deliberately wrong but on-topic answers ([Penfield Labs 2026](https://dev.to/penfieldlabs/we-audited-locomo-64-of-the-answer-key-is-wrong-and-the-judge-accepts-up-to-63-of-intentionally-33lg), blog with published scripts). Differences of a few points between systems on LoCoMo are not meaningful.
- Across twelve baselines and five scenarios, an unindexed agent that greps raw text was among the strongest; the authors conclude that agent control over retrieval matters more than the store ([Chen et al. 2026](https://aclanthology.org/2026.aacl-long.211/), AACL).
- A controlled comparison of eleven memory methods found no substrate that wins everywhere, and that retrieving too much harms sequential decision tasks ([Huang et al. 2026](https://arxiv.org/abs/2608.15008), NeurIPS 2026).
- Graph-augmented retrieval falls "considerably below standard RAG" on basic factual recall, per the HippoRAG 2 authors' own abstract.
- [LongMemEval](https://arxiv.org/abs/2410.10813) (ICLR 2025): storing individual rounds beats whole sessions; replacing text with extracted facts loses information, but using facts as extra index keys raised recall 9.4% and answer accuracy 5.4%; time-range filtering helped only when a strong model extracted the range, and an 8B model struggled at it.
- Newer benchmarks expose what none of this solves: systems near saturation on LoCoMo fail on interdependent multi-session tasks ([MemoryArena](https://arxiv.org/abs/2602.16313), ICML 2026); six systems averaged 3% on propagating an update to dependent facts, and the only partial fix was a file-based agent on a frontier model at about 23x cost ([MEME](https://arxiv.org/abs/2605.12477)); no method covers retrieval, test-time learning, long-range understanding and forgetting together ([MemoryAgentBench](https://arxiv.org/abs/2507.05257)).
- Cost: a fact store becomes cheaper than re-sending a 100K-token history after about ten turns, but the long-context model recalled facts better ([Pollertlam and Kornsuwannawit 2026](https://arxiv.org/abs/2603.04814)).

**Reading for this setup.** The current markdown-plus-embeddings memory is close to what the evidence supports. The cheap improvements are retrieval the agent controls (text search as well as semantic search), raw sessions kept searchable, dated entries, and small retrieved amounts. Elaborate stores add LLM write-time work that a small model does less reliably, for gains that the benchmark disputes make hard to trust.

### 3.4 An evolving harness

**Evidence that it can work.** [Reflexion](https://arxiv.org/abs/2303.11366) stores verbal lessons after failures; [ExpeL](https://arxiv.org/abs/2308.10144) (AAAI 2024) distils insights across tasks; [Voyager](https://arxiv.org/abs/2305.16291) grows a library of verified code skills; [Agent Workflow Memory](https://arxiv.org/abs/2409.07429) induces reusable routines (24.6% and 51.1% relative gains on two web benchmarks); [Dynamic Cheatsheet](https://arxiv.org/abs/2504.07952) keeps an evolving notes block at inference time. [ACE](https://arxiv.org/abs/2510.04618) (Zhang et al., ICLR 2026) structures the playbook as itemized bullets with helpful/harmful counters, adds small deltas merged by non-LLM code, and deduplicates by embedding. With an open model it gained 14.8 to 17.1 points on an agent benchmark using only execution feedback. Curated skill files raised pass rates from 33.9% to 50.5% across 18 model and harness pairs, focused skills beat exhaustive ones, and smaller models with skills matched larger ones without ([SkillsBench](https://arxiv.org/abs/2602.12670)).

**Failure modes, measured.**
- *Context collapse:* when an LLM rewrote the whole playbook, it shrank from 18,282 tokens to 122 in one step and accuracy fell from 66.7 to 57.1, below the 63.7 no-playbook baseline (ACE paper).
- *Brevity bias:* optimizers drift toward short generic prompts (ACE paper).
- *Bad feedback:* without ground truth on a finance task, online adaptation made one task 3.4 points worse; ACE "depends on a reasonably strong Reflector" (ACE paper, limitations).
- *Error accumulation:* agents copy retrieved past experience closely, so stored mistakes propagate; later task outcomes can serve as quality labels for stored items ([Xiong et al. 2025](https://arxiv.org/abs/2505.16067)).
- *Context files that do not help:* repository context files did not generally improve success and raised cost over 20%; overviews were unhelpful, specific non-standard instructions were followed and useful ([Gloaguen et al. 2026](https://arxiv.org/abs/2602.11988)).
- *Poisoning:* an agent that stores its own outputs can be led to store harmful records through ordinary queries ([MINJA](https://arxiv.org/abs/2503.03704)).
- *Self-modifying code agents* improved from 17% to 53% and from 20% to 50% on coding benchmark subsets; the second paper states that all runs were sandboxed and under human oversight, and both select changes by benchmark score, which a personal harness does not have ([Robeyns et al. 2025](https://arxiv.org/abs/2504.15228); [Darwin Gödel Machine](https://arxiv.org/abs/2505.22954)).

**Safe for a small local model unattended:** appending raw episode logs; proposing candidate bullets to a quarantine file; updating counters from objective signals (exit codes, tests, explicit user accept or reject); embedding-based duplicate detection. **Not safe unattended:** rewriting or summarizing the playbook, deleting memory, editing its own prompts, tools or extension code, and auto-loading skills it wrote itself.

### 3.5 Small and local models specifically

Direct evidence is thin but points one way. The 32B open model in the masking study solved 15 to 25% of tasks where a 480B model solved about 54%, and the choice of context strategy moved it by one or two points, less than switching thinking on ([Lindenbauer et al. 2025](https://arxiv.org/abs/2508.21433)). An 8B model was the only one in Chroma's study to stop attempting a simple copying task (4.21% of cases) and produced random output from about 5,000 words ([Chroma 2025](https://www.trychroma.com/research/context-rot)). Small models benefit from compaction earlier than large ones, and pay for it in wall-clock time ([Bud ContextCompact](https://arxiv.org/abs/2610.25516)). Open models benefited less than frontier models from context tools they must operate themselves ([LOCA-bench](https://arxiv.org/abs/2602.07962)). An 8B model was poor at a memory sub-task needing precise extraction ([LongMemEval](https://arxiv.org/abs/2410.10813)). The implication: prefer mechanisms the harness applies deterministically (proxy masking, caps, pinned notes) over mechanisms the model must choose to use (memory tools, self-directed compaction, self-written skills).

## 4. Proposed design, in stages

**Stage 0: instrument.** In ctx-proxy, attach to each Langfuse generation: prompt tokens, cached prompt tokens, prompt-evaluation seconds, output tokens, context fill as a fraction of the window, and flags for "proxy rewrote history this turn" and "compaction". Build a replay set of 10 to 20 of your own tasks with checkable end states. Headline metrics: cache-hit ratio, reprocessing seconds per turn, turns per task, tokens and minutes per solved task, success rate. Every later stage is an A/B on these.

**Stage 1: protect the prefix.** Remove dates from the system prompt; fix tool order and serialization; choose one thinking configuration per session and test `preserve_thinking` on versus thinking off for cache-hit ratio and context growth; route any auxiliary request away from the working slot or defer it. Success: reprocessed tokens per turn approximately equal to new tokens. If the hybrid model still reprocesses fully, compare against llama-server run directly with verbose logging, and against the 9B model.

**Stage 2: bound and mask.** Lower the per-result cap and paginate at insertion with an explicit note of what was omitted and how to fetch it. Then sweep the masking keep-window (4, 8, 10) and batch size. Make stubs restorable: keep the command or path. Measure cache cost per masking event; on the hybrid model it may exceed the tokens after the edit point.

**Stage 3: make compaction rare and lossless for constraints.** Pi's documented defaults reserve 16,384 tokens and keep 20,000 recent tokens ([Pi compaction docs](https://docs.pi.dev/latest/compaction)); on a 32K window that triggers at half the window with a keep budget larger than the trigger point, so set both explicitly (I did not test Pi's behaviour here). Use `session_before_compact` to append the user's constraints and the notes file verbatim to the summary ([Pi extension docs](https://docs.pi.dev/latest/extensions)). Measure: constraint survival on replay tasks, compactions per task.

**Stage 4: working notes.** A per-task notes/todo file the agent updates, with its current content placed at the tail of the prompt, not in the system prompt (so it does not break the prefix).

**Stage 5: memory retrieval as tools.** Add text search over notes and past session files beside the embedding search; date every entry; return a few short hits with paths. Do not pre-load memory into the system prompt beyond a short stable core. Measure: retrieval calls per task, whether retrieved text was used, success on tasks that depend on earlier sessions.

**Stage 6: idle-time consolidation.** When no session is active, a job reads new session files and writes candidate notes and candidate playbook bullets to a review folder. Nothing it writes is loaded automatically.

**Stage 7: playbook.** Itemized bullets with identifiers and counters; deterministic merge and dedup; promotion on human approval or repeated objective confirmation; changes take effect at session start only. Keep it short and specific to non-obvious practices. Evaluate each promoted batch on the replay set and revert on regression.

**Avoid:** LLM rewrites of memory or playbook; generated repository overviews; knowledge-graph memory; changing the system prompt or tool list mid-session; swapping models mid-task (unload destroys the cache); parallel writing sub-agents; 4-bit cache quantization.

## 5. Open questions

- **Does prefix reuse work reliably for this hybrid model in Ollama 0.40?** The llama.cpp reports conflict and concern llama-server, not Ollama's runner. Only measurement on the server settles it.
- **Is masking still a net win on a hybrid model**, where an edit may force a rewind to a distant checkpoint? The masking literature measured API cost, not local recompute.
- **Thinking preserved or stripped?** Preserved helps the cache and, per the model card, agent quality; it also fills a 32K window faster. No published measurement at this window size.
- **Keep-window size.** The one study that tuned it found 10 and 58 for two scaffolds; nothing exists for Pi or for 32K windows.
- **Tool-result clearing: large effect or small?** The SWE-bench and LOCA-bench results differ; the user's workload decides.
- **Can a 35B local model act as ACE's reflector?** ACE used much larger open models; its limitations section says quality depends on the reflector.
- **Self-written skills.** A search result attributed to an earlier SkillsBench abstract the claim that model-authored skills give no average benefit; the version I opened does not state it, so I treat it as unverified.
- **Memory benchmarks do not test coding-agent memory.** Almost all are conversational. The newer agent-oriented ones ([MemoryArena](https://arxiv.org/abs/2602.16313), [Huang et al. 2026](https://arxiv.org/abs/2608.15008)) show that conversational scores do not transfer, but none evaluates a coding agent's memory across sessions on a small model.
- **The Mem0/Zep dispute is unresolved.** Each side's numbers come from its own harness; a counter-claim by Mem0 appeared in search results but I did not open it.
- **Quality effect of 8-bit cache quantization on this model** is documented only as a vendor statement.

## 6. Sources

All URLs were opened on 2026-12-09. Labels as defined at the top.

**Serving and caching**
- Gim et al., "Prompt Cache", MLSys 2024, arXiv:2311.04934. https://arxiv.org/abs/2311.04934 [paper]
- Yao et al., "CacheBlend", arXiv:2405.16444, 2024. https://arxiv.org/abs/2405.16444 [paper]
- Liu et al., "CacheGen", SIGCOMM 2024, arXiv:2310.07240. https://arxiv.org/abs/2310.07240 [paper]
- Jin et al., "RAGCache", arXiv:2404.12457, 2024. https://arxiv.org/abs/2404.12457 [paper]
- Liu et al., "KIVI", ICML 2024, arXiv:2402.02750. https://arxiv.org/abs/2402.02750 [paper]
- Zhang et al., "H2O", arXiv:2306.14048, 2023. https://arxiv.org/abs/2306.14048 [paper]
- Yuan et al., "KV Cache Compression, But What Must We Give in Return?", arXiv:2407.01527, 2024. https://arxiv.org/abs/2407.01527 [paper]
- Lumer et al., "Don't Break the Cache", arXiv:2601.06007, 2026. https://arxiv.org/abs/2601.06007 [paper]
- Zhang et al., "Silent and Costly", ICSE 2027, arXiv:2610.34817. https://arxiv.org/abs/2610.34817 [paper]
- Kumar, "Prefix Stability for Prompt Caching in LLM Agents", NeurIPS 2026. https://neurips.cc/virtual/2026/162685 [paper]
- llama.cpp server README. https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md [vendor docs]
- llama.cpp PR 16391, host-memory prompt caching, 2025. https://github.com/ggml-org/llama.cpp/pull/16391 [vendor docs]
- llama.cpp discussion 13606, KV cache reuse tutorial, 2025. https://github.com/ggml-org/llama.cpp/discussions/13606 [field report]
- llama.cpp issues 22384 and 24714, 2026. https://github.com/ggml-org/llama.cpp/issues/22384 , https://github.com/ggml-org/llama.cpp/issues/24714 [field report]
- Mondragon (Particula Tech), "Full Prompt Re-Processing", 2026. https://particula.tech/blog/prompt-reprocessing-swa-hybrid-models-kv-cache [field report]
- Schmalbach, "Why llama.cpp Reprocesses the Whole Prompt After a Tool Call", 2026. https://www.vincentschmalbach.com/why-llamacpp-reprocesses-the-whole-prompt-after-every-tool-call-and-how-to-keep-the-kv-cache-warm/ [field report]
- ai-muninn, KV cache disk restore, 2026. https://ai-muninn.com/en/blog/kv-cache-disk-restore-7x [field report]
- opencode PR 28352, 2026. https://github.com/anomalyco/opencode/pull/28352 [field report]
- Qwen3.6-35B-A3B model card. https://huggingface.co/Qwen/Qwen3.6-35B-A3B [vendor docs]
- Ollama FAQ, chat API reference, releases. https://docs.ollama.com/faq , https://docs.ollama.com/api/chat , https://github.com/ollama/ollama/releases [vendor docs]
- Ji (Manus), "Context Engineering for AI Agents", 2025. https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus [vendor]
- Hasan and Sareen (Together AI, Ollama), "Making open models work for long-horizon agentic workloads", 2026. https://www.together.ai/blog/making-open-models-work-for-long-horizon-agentic-workloads [vendor]

**In-session context management**
- Lindenbauer et al. (JetBrains Research), "The Complexity Trap", NeurIPS 2025 DL4C workshop, arXiv:2508.21433. https://arxiv.org/abs/2508.21433 [paper]
- Liu et al., "Lost in the Middle", TACL, arXiv:2307.03172. https://arxiv.org/abs/2307.03172 [paper]
- Modarressi et al., "NoLiMa", ICML 2025, arXiv:2502.05167. https://arxiv.org/abs/2502.05167 [paper]
- Du et al., "Context Length Alone Hurts LLM Performance Despite Perfect Retrieval", Findings of EMNLP 2025. https://aclanthology.org/2025.findings-emnlp.1264 [paper]
- Hong, Troynikov, Huber (Chroma), "Context Rot", 2025. https://www.trychroma.com/research/context-rot [vendor]
- Laban et al., "LLMs Get Lost in Multi-Turn Conversation", arXiv:2505.06120, 2025. https://arxiv.org/abs/2505.06120 [paper]
- Kate et al., "LongFuncEval", arXiv:2505.10570, 2025. https://arxiv.org/abs/2505.10570 [paper]
- Zeng, Huang, He, "LOCA-bench", arXiv:2602.07962, 2026. https://arxiv.org/abs/2602.07962 [paper]
- Salle et al., "Benchmarks Are Surprisingly Compaction-Friendly", arXiv:2610.31778, 2026. https://arxiv.org/abs/2610.31778 [paper]
- VG and PS, "Bud ContextCompact 2.0", arXiv:2610.25516, 2026. https://arxiv.org/abs/2610.25516 [paper, own product]
- Kang et al., "ACON", ICML 2026, arXiv:2510.00615. https://arxiv.org/abs/2510.00615 [paper]
- Zou, Wang, Hao, "Compress What You See, Not What You Say", arXiv:2609.31430, 2026. https://arxiv.org/abs/2609.31430 [paper]
- Sun et al., "Context-Folding", arXiv:2510.11967, 2025. https://arxiv.org/abs/2510.11967 [paper]
- Zhang, Kraska, Khattab, "Recursive Language Models", arXiv:2512.24601. https://arxiv.org/abs/2512.24601 [paper]
- Sandlund, "Trained Agentic Context Management", arXiv:2610.02404, 2026. https://arxiv.org/abs/2610.02404 [paper]
- Yang et al., "SWE-agent", arXiv:2405.15793, 2024. https://arxiv.org/abs/2405.15793 [paper]
- Anthropic, "Effective context engineering for AI agents", 2025. https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents [vendor]
- Anthropic, "Managing context on the Claude Developer Platform", 2025. https://claude.com/blog/context-management [vendor]
- Anthropic, context editing documentation. https://platform.claude.com/docs/en/build-with-claude/context-editing [vendor docs]
- Anthropic, "How we built our multi-agent research system", 2025. https://www.anthropic.com/engineering/multi-agent-research-system [vendor]
- Yan (Cognition), "Don't Build Multi-Agents", 2025. https://cognition.com/blog/dont-build-multi-agents [vendor, opinion]
- Pi documentation: compaction, extensions. https://docs.pi.dev/latest/compaction , https://docs.pi.dev/latest/extensions [vendor docs]

**Long-term memory**
- Packer et al., "MemGPT", arXiv:2310.08560, 2023. https://arxiv.org/abs/2310.08560 [paper]
- Park et al., "Generative Agents", arXiv:2304.03442, 2023. https://arxiv.org/abs/2304.03442 [paper]
- Xu et al., "A-MEM", NeurIPS 2025, arXiv:2502.12110. https://arxiv.org/abs/2502.12110 [paper]
- Chhikara et al., "Mem0", arXiv:2504.19413, 2025. https://arxiv.org/abs/2504.19413 [paper, own product]
- Rasmussen et al., "Zep", arXiv:2501.13956, 2025. https://arxiv.org/abs/2501.13956 [paper, own product]
- Gutiérrez et al., "From RAG to Memory" (HippoRAG 2), ICML 2025, arXiv:2502.14802. https://arxiv.org/abs/2502.14802 [paper]
- Sarthi et al., "RAPTOR", arXiv:2401.18059, 2024. https://arxiv.org/abs/2401.18059 [paper]
- Fang et al., "LightMem", ICLR 2026, arXiv:2510.18866. https://arxiv.org/abs/2510.18866 [paper]
- Kang et al., "MemoryOS", arXiv:2506.06326, 2025. https://arxiv.org/abs/2506.06326 [paper]
- Lin et al., "Sleep-time Compute", arXiv:2504.13171, 2025. https://arxiv.org/abs/2504.13171 [paper]
- Maharana et al., "LoCoMo", arXiv:2402.17753, 2024. https://arxiv.org/abs/2402.17753 [paper]
- Wu et al., "LongMemEval", ICLR 2025, arXiv:2410.10813. https://arxiv.org/abs/2410.10813 [paper]
- Hu, Wang, McAuley, "MemoryAgentBench", arXiv:2507.05257, 2025. https://arxiv.org/abs/2507.05257 [paper]
- He et al., "MemoryArena", ICML 2026, arXiv:2602.16313. https://arxiv.org/abs/2602.16313 [paper]
- Jung et al., "MEME", arXiv:2605.12477, 2026. https://arxiv.org/abs/2605.12477 [paper]
- Huang et al., "Harness the Memory", NeurIPS 2026, arXiv:2608.15008. https://arxiv.org/abs/2608.15008 [paper]
- Chen et al., "Exploring Cross-Scenario Generality of Agentic Memory Systems", AACL-IJCNLP 2026. https://aclanthology.org/2026.aacl-long.211/ [paper]
- Pollertlam and Kornsuwannawit, "Beyond the Context Window", arXiv:2603.04814, 2026. https://arxiv.org/abs/2603.04814 [paper]
- Letta, "Benchmarking AI Agent Memory: Is a Filesystem All You Need?", 2025. https://www.letta.com/blog/benchmarking-ai-agent-memory [vendor]
- Chalef and Rasmussen (Zep), "Is Mem0 Really SOTA in Agent Memory?", 2025. https://www.getzep.com/blog/lies-damn-lies-statistics-is-mem0-really-sota-in-agent-memory/ [vendor]
- Penfield Labs, LoCoMo audit, 2026. https://dev.to/penfieldlabs/we-audited-locomo-64-of-the-answer-key-is-wrong-and-the-judge-accepts-up-to-63-of-intentionally-33lg [field report]

**Evolving harness**
- Zhang et al., "Agentic Context Engineering", ICLR 2026, arXiv:2510.04618. https://arxiv.org/abs/2510.04618 [paper]
- Suzgun et al., "Dynamic Cheatsheet", arXiv:2504.07952, 2025. https://arxiv.org/abs/2504.07952 [paper]
- Shinn et al., "Reflexion", arXiv:2303.11366, 2023. https://arxiv.org/abs/2303.11366 [paper]
- Zhao et al., "ExpeL", AAAI 2024, arXiv:2308.10144. https://arxiv.org/abs/2308.10144 [paper]
- Wang et al., "Voyager", arXiv:2305.16291, 2023. https://arxiv.org/abs/2305.16291 [paper]
- Wang et al., "Agent Workflow Memory", arXiv:2409.07429, 2024. https://arxiv.org/abs/2409.07429 [paper]
- Xiong et al., "How Memory Management Impacts LLM Agents", arXiv:2505.16067, 2025. https://arxiv.org/abs/2505.16067 [paper]
- Gloaguen et al., "Evaluating AGENTS.md", arXiv:2602.11988, 2026. https://arxiv.org/abs/2602.11988 [paper]
- Li et al., "SkillsBench", NeurIPS 2026, arXiv:2602.12670. https://arxiv.org/abs/2602.12670 [paper]
- Dong et al., "Memory Injection Attacks on LLM Agents via Query-Only Interaction" (MINJA), arXiv:2503.03704. https://arxiv.org/abs/2503.03704 [paper]
- Robeyns, Szummer, Aitchison, "A Self-Improving Coding Agent", arXiv:2504.15228, 2025. https://arxiv.org/abs/2504.15228 [paper]
- Zhang et al., "Darwin Gödel Machine", arXiv:2505.22954, 2025. https://arxiv.org/abs/2505.22954 [paper]
