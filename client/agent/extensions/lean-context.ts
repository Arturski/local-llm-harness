// lean-context - keeps a small context window for the work in hand instead of for old tool output.
//
// Why: with a 32k window, three long builds were measured spending their context on tool output (a whole-file read is
// about 2,000 characters, and 80 to 90% of what a turn carries is old output). The window filled every few steps, Pi
// summarised it, and the model's first calls after each summary were re-reads of the same files (19 of 27 calls after
// compaction in one run). Two changes, both from published agent harnesses:
//   1. one tool result is capped: the head and tail are kept and the model is told how to get the rest;
//   2. only the most recent LEAN_RECENT characters of calls and results stay whole. Older results are replaced by a
//      one-line note (observation masking), and so are the model's own old calls: the file contents it wrote and
//      long inline scripts. Reasoning from earlier replies is never sent back. The limit is a size, not a count:
//      with a count of 8, eleven writes filled the window before anything was old enough to clear. Measured, the
//      calls were as large as the results (in one run 208,000 characters of writes against 184,000 of reads), and the
//      proxy on the server only clears results. The boundary moves in steps, not every call, so the server's prompt
//      cache is broken once per step and not on every turn.
//   3. a file read for the third time without a change in between gets a note: write what you need into NOTES.md.
//      NOTES.md and PLAN.md are never hidden or cut down. Measured: on an existing 1,474-line codebase a reasoning model
//      read the same four files 18 times in 33 minutes, never edited, and was stopped as a loop. The hidden-output note
//      used to say "run it again if you need it", which is what it did.
// LEAN_RECENT (characters kept whole, default 16000), LEAN_STEP (messages the boundary moves by, default 8),
// LEAN_BASH and LEAN_READ (character caps on one result).
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const RECENT = Number(process.env.LEAN_RECENT) || 16000;
const STEP = Number(process.env.LEAN_STEP) || 8;
const CAP: Record<string, number> = { bash: Number(process.env.LEAN_BASH) || 3500, read: Number(process.env.LEAN_READ) || 7000 };
const SMALL = 500; // results this short are never masked
const KEEP = /(^|\/)(NOTES|PLAN|REQUEST)\.md$/; // the model's own memory: never hidden
const reads = new Map<string, number>();
// the files a call reads: the read tool, or cat / sed / head / tail / nl on a named file
function readTargets(name: string, args: any): string[] {
	if (name === "read") return [String(args?.path ?? args?.file_path ?? "")].filter(Boolean);
	if (name !== "bash") return [];
	// Only a command whose own verb is a reader counts, and only the files named in that command. Measured: running the
	// tests ("python3 -m py_compile parser.py && ... | tail -5") was counted as reading parser.py, and the note sent a
	// model to write NOTES.md 15 times in 20 minutes instead of fixing the bug it had found.
	let cmd = String(args?.command ?? "");
	const doc = cmd.indexOf("<<");
	const nl = doc >= 0 ? cmd.indexOf("\n", doc) : -1;
	if (nl >= 0) cmd = cmd.slice(0, nl); // a heredoc body is data, not commands
	const out: string[] = [];
	for (const seg of cmd.split(/&&|\|\||[;|\n]/)) {
		const words = seg.trim().split(/\s+/);
		if (!/^(cat|sed|head|tail|nl)$/.test(words[0] ?? "")) continue;
		if (words[0] === "sed" && words.some((w) => /^-i/.test(w))) continue; // sed -i edits
		if (/[^>]>[^>&]|>>/.test(seg)) continue; // writes a file
		for (const m of seg.matchAll(/([\w./-]+\.(py|js|ts|mjs|go|rs|java|c|h|json|md|txt|toml|ini|yaml|yml))\b/g)) out.push(m[1]);
	}
	return out;
}
// A file changed on disk since it was last counted starts over: edits made with sed -i or a python script count too.
const lastText = new Map<string, string>();
function changedOnDisk(path: string): boolean {
	let text = "";
	try { text = readFileSync(resolve(process.cwd(), path), "utf8"); } catch { return false; }
	const key = base(path), before = lastText.get(key);
	lastText.set(key, text);
	return before !== undefined && before !== text;
}
const base = (f: string) => f.replace(/^.*\//, "");

const textOf = (content: any[]) => (content ?? []).filter((c) => c?.type === "text").map((c) => c.text ?? "").join("");

function describe(name: string, args: any): string {
	if (!args) return name;
	if (name === "bash") return "bash: " + String(args.command ?? "").replace(/\s+/g, " ").slice(0, 100);
	return name + " " + String(args.path ?? args.file_path ?? "");
}

// An old call's arguments, cut down: file contents and long scripts are replaced by a note saying where they went.
function slimArgs(name: string, args: any): any {
	if (!args || typeof args !== "object" || KEEP.test(String(args.path ?? ""))) return args;
	const cut = (v: any, what: string) => (typeof v === "string" && v.length > SMALL ? `[${what}: ${v.split("\n").length} lines, left out to save context]` : v);
	if (name === "write") return { ...args, content: cut(args.content, "file content, now on disk") };
	if (name === "edit")
		return { ...args, edits: Array.isArray(args.edits) ? args.edits.map((e: any) => ({ ...e, oldText: cut(e?.oldText, "replaced text"), newText: cut(e?.newText, "new text, now on disk") })) : args.edits, oldText: cut(args.oldText, "replaced text"), newText: cut(args.newText, "new text, now on disk") };
	if (name === "bash") return { ...args, command: typeof args.command === "string" && args.command.length > SMALL ? args.command.slice(0, 200) + ` [... ${args.command.length - 200} more characters of this command left out]` : args.command };
	return args;
}

export default function (pi: ExtensionAPI) {
	let trimmed = false;
	pi.on("tool_result", async (event: any) => {
		// a change to a file resets its count: reading it again after an edit is checking, not forgetting
		if ((event.toolName === "edit" || event.toolName === "write") && !event.isError) reads.delete(base(String(event.input?.path ?? "")));
		const targets = event.isError ? [] : readTargets(event.toolName, event.input);
		for (const t of targets) if (changedOnDisk(t)) reads.delete(base(t));
		const again = targets.map(base).filter((f) => !KEEP.test(f) && (reads.set(f, (reads.get(f) ?? 0) + 1), [3, 6].includes(reads.get(f)!)));  // said twice per file, not on every read after (it fired 165 times in one hour)
		// The second note asks for the change, not more notes: one model answered the first note by appending to NOTES.md
		// on every turn for 20 minutes while the fix it had already found stayed unmade.
		const note = !again.length
			? ""
			: reads.get(again[0])! < 6
				? `\n\n[You have now read ${again.join(", ")} ${reads.get(again[0])} times without changing it. Old output is hidden to save room, so before you go on, write what you need from it (names, line numbers, what is wrong and where) into NOTES.md, then work from NOTES.md. NOTES.md is never hidden.]`
				: `\n\n[You have now read ${again.join(", ")} ${reads.get(again[0])} times without changing it. Reading it again will not tell you more. Make the change you have in NOTES.md now and run the test; if you cannot, write the item in NOTES.md as open and go on with the next one.]`;
		const cap = CAP[event.toolName];
		if (note && (!cap || textOf(event.content).length <= cap)) return { content: [...(event.content ?? []), { type: "text", text: note }] };
		if (!cap || event.isError) return;
		const text = textOf(event.content);
		if (text.length <= cap) return;
		const head = text.slice(0, Math.floor(cap * 0.6));
		const tail = text.slice(-Math.floor(cap * 0.3));
		const how =
			event.toolName === "read"
				? "Read a line range (offset, limit) or search with grep for the part you need."
				: "Send long output to a file and look at the part you need (grep, head, tail), or print less.";
		return {
			content: [{ type: "text", text: `${head}\n\n[... ${text.length - head.length - tail.length} characters left out. ${how}]\n\n${tail}${note}` }],
		};
	});

	pi.on("context", async (event: any) => {
		const messages: any[] = event.messages;
		trimmed = false;
		const calls = new Map<string, { name: string; args: any }>();
		for (const m of messages)
			if (m.role === "assistant")
				for (const b of m.content ?? []) if (b?.type === "toolCall") calls.set(b.id, { name: b.name, args: b.arguments });
		// Walk back from the newest message until RECENT characters of calls and results are covered: that part stays whole.
		let seen = 0, boundary = 0, results = 0;
		for (let i = messages.length - 1; i >= 0; i--) {
			const m = messages[i];
			if (m.role === "toolResult") { seen += textOf(m.content).length; results++; }
			else if (m.role === "assistant") for (const b of m.content ?? []) if (b?.type === "toolCall") seen += JSON.stringify(b.arguments ?? {}).length;
			if (seen > RECENT && results >= 2) { boundary = i; break; }
		}
		boundary = Math.floor(boundary / STEP) * STEP; // moves in steps, so the server's prompt cache survives between moves
		const oldCalls = new Set<string>();
		for (let i = 0; i < boundary; i++) if (messages[i].role === "toolResult") oldCalls.add(messages[i].toolCallId);
		return {
			messages: messages.map((m, i) => {
				if (m.role === "assistant") {
					// Old reasoning has done its job: it is never sent back. Old calls keep their shape but not their bulk.
					const content = (m.content ?? [])
						.filter((b: any) => b?.type !== "thinking")
						.map((b: any) => (b?.type === "toolCall" && oldCalls.has(b.id) ? { ...b, arguments: slimArgs(b.name, b.arguments) } : b));
					if (content.length && JSON.stringify(content).length < JSON.stringify(m.content).length) trimmed = true;
					return content.length ? { ...m, content } : m;
				}
				if (m.role !== "toolResult" || i >= boundary || m.isError) return m;
				const text = textOf(m.content);
				if (text.length <= SMALL) return m;
				const c = calls.get(m.toolCallId);
				if (readTargets(c?.name ?? "", c?.args).some((f) => KEEP.test(f))) return m;
				const lines = text.split("\n").length;
				trimmed = true;
				return { ...m, content: [{ type: "text", text: `[Old output hidden to save context: ${describe(c?.name ?? m.toolName, c?.args)} (${lines} lines). If you need it again, read only the lines you need (offset and limit, or grep), or use what you wrote in NOTES.md.]` }] };
			}),
		};
	});

	pi.on("before_provider_request", async (event: any, ctx) => {
		if (!trimmed || ctx.model?.provider !== "local" || ctx.model.maxTokens < 256) return;
		const payload = event.payload;
		if (!payload || !Array.isArray(payload.messages)) return;
		const field = "max_completion_tokens" in payload ? "max_completion_tokens" : "max_tokens";
		if (payload[field] !== 1) return;
		const bytes = Buffer.byteLength(JSON.stringify([payload.messages, payload.tools ?? []]));
		const window = Math.min(ctx.model.contextWindow, 32768);
		const room = window - Math.ceil(bytes * 0.6) - 2048;
		const limit = Math.min(room, 8192, ctx.model.maxTokens);
		if (limit >= 256) return { ...payload, [field]: limit };
	});
}
