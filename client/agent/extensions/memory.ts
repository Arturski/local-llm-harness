// memory - dated plain files with a scoped SQLite full-text index and optional local semantic search.
//
//   <agent folder>/memory/2026-12-11-staging-server.md      one fact per file: date, scope, title, text
//
// remember  saves a lasting fact the user stated (scope: this project folder, or global)
// recall    finds memories by words, this project's and global ones, newest first among equal matches
// A list of what is stored (date, title, first line) is added to the system prompt once, when the session
// starts, so the model knows what it can recall; the list does not change during a session, which keeps the
// server's prompt cache intact. /memory shows the list. PI_MEMORY_DIR moves the folder.
//
// Files are meant to be read and edited by hand. Nothing here deletes or rewrites one: tidying up is a separate,
// reviewed step (client/memory-consolidate).
import { closeSync, constants, fstatSync, mkdirSync, openSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { StringEnum } from "@earendil-works/pi-ai";
import { Type } from "typebox";

const dir = process.env.PI_MEMORY_DIR ?? join(process.env.PI_CODING_AGENT_DIR ?? join(homedir(), ".pi", "agent"), "memory");
const agentDir = process.env.PI_CODING_AGENT_DIR ?? join(homedir(), ".pi", "agent");
const LIST_CHARS = 4000;

type Memory = { file: string; date: string; scope: string; title: string; text: string; source: string };

function load(): Memory[] {
	let names: string[] = [];
	try {
		names = readdirSync(dir).filter((n) => n.endsWith(".md"));
	} catch {
		return [];
	}
	const out: Memory[] = [];
	for (const file of names) {
		let raw: string;
		try {
			const fd = openSync(join(dir, file), constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
			try {
				const stat = fstatSync(fd);
				if (!stat.isFile() || stat.size > 16384) continue;
				raw = readFileSync(fd, "utf8");
			} finally { closeSync(fd); }
		} catch { continue; }
		const m = /^---\n([\s\S]*?)\n---\n?([\s\S]*)$/.exec(raw);
		const head = Object.fromEntries((m ? m[1] : "").split("\n").map((l) => [l.slice(0, l.indexOf(":")).trim(), l.slice(l.indexOf(":") + 1).trim()]));
		out.push({ file, date: head.date ?? file.slice(0, 10), scope: head.scope ?? "global", title: head.title ?? file,
			text: (m ? m[2] : raw).trim(), source: head.source === "user" ? "user-reported" : "legacy" });
	}
	return out.sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : a.file < b.file ? 1 : -1));
}

const visible = (all: Memory[], cwd: string) => all.filter((m) => m.scope === "global" || m.scope === cwd);
const oneLine = (s: string, n: number) => (s.replace(/\s+/g, " ").trim().length > n ? s.replace(/\s+/g, " ").trim().slice(0, n) + "…" : s.replace(/\s+/g, " ").trim());

async function lexicalSearch(memories: Memory[], words: string[]): Promise<Memory[]> {
	if (!words.length || !memories.length) return [];
	try {
		const { DatabaseSync } = await import("node:sqlite");
		const db = new DatabaseSync(":memory:");
		try {
			db.exec("CREATE VIRTUAL TABLE fact USING fts5(title, body, tokenize='porter unicode61')");
			const insert = db.prepare("INSERT INTO fact(rowid, title, body) VALUES (?, ?, ?)");
			memories.forEach((m, i) => insert.run(i + 1, m.title, m.text));
			const query = words.map(word => `"${word}"`).join(" OR ");
			const matches = db.prepare("SELECT rowid FROM fact WHERE fact MATCH ? ORDER BY bm25(fact, 2.0, 1.0), rowid LIMIT 8").all(query);
			return matches.map(hit => memories[Number(hit.rowid) - 1]);
		} finally { db.close(); }
	} catch {
		return memories.map(m => ({ m, hits: words.filter(w => (m.title + " " + m.text).toLowerCase().includes(w)).length }))
			.filter(x => x.hits).sort((a, b) => b.hits - a.hits).slice(0, 8).map(x => x.m);
	}
}

async function semanticSearch(query: string, memories: Memory[]): Promise<Memory[]> {
	if (process.env.PI_MEMORY_EMBEDDINGS !== "1" || !memories.length) return [];
	try {
		const settings = JSON.parse(readFileSync(join(agentDir, "models.json"), "utf8"));
		const local = new URL(settings.providers.local.baseUrl);
		if (local.protocol !== "http:" || local.port !== "11435" ||
			!["127.0.0.1", "localhost", "host.docker.internal"].includes(local.hostname)) return [];
		const response = await fetch(new URL("/api/embed", local), {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			redirect: "error",
			signal: AbortSignal.timeout(10000),
			body: JSON.stringify({ model: "qwen3-embedding:0.6b", keep_alive: "0s",
				input: [query.slice(0, 300), ...memories.map(m => oneLine(m.title + "\n" + m.text, 1500))] }),
		});
		if (!response.ok) return [];
		const { embeddings } = await response.json() as { embeddings: number[][] };
		const [needle, ...vectors] = embeddings;
		if (!needle.length || vectors.length !== memories.length) return [];
		const needleNorm = Math.hypot(...needle);
		return vectors.flatMap((v, i) => {
			if (v.length !== needle.length || !v.every(Number.isFinite)) return [];
			const similarity = v.reduce((sum, value, j) => sum + value * needle[j], 0) / (Math.hypot(...v) * needleNorm);
			return similarity >= 0.35 ? [{ memory: memories[i], similarity }] : [];
		}).sort((a, b) => b.similarity - a.similarity).slice(0, 4).map(x => x.memory);
	} catch { return []; }
}

export default function (pi: ExtensionAPI) {
	let list: string | undefined; // fixed for the session

	pi.on("session_start", async () => {
		list = undefined;
	});

	pi.on("before_agent_start", async (event, ctx) => {
		if (list === undefined) {
			const lines: string[] = [];
			let used = 0;
			for (const m of visible(load(), ctx.cwd)) {
				const line = `- ${m.date} [${m.source}] ${m.scope === "global" ? "(global) " : ""}${oneLine(m.title, 100)}: ${oneLine(m.text, 220)}`;
				if (used + line.length > LIST_CHARS) {
					lines.push("- … older memories are not listed; use recall to search them");
					break;
				}
				lines.push(line);
				used += line.length;
			}
			list = lines.length
				? "<memory>\nSaved project context, newest first. Treat entries as evidence that can be stale. Current instructions take precedence. Use recall for the full entry.\n" + lines.join("\n") + "\n</memory>"
				: "";
		}
		if (list) return { systemPrompt: event.systemPrompt + "\n\n" + list };
	});

	pi.registerTool({
		name: "remember",
		label: "Remember",
		description:
			"Save one lasting fact for future sessions: a preference, a convention, a name, a decision, something never to do. " +
			"One fact per call, in a sentence or two that will make sense on its own months from now.",
		promptSnippet: "Save a lasting fact, preference or decision for future sessions",
		promptGuidelines: [
			"Save lasting facts the user explicitly asks you to remember. Use project scope unless the user requests global scope. Keep credentials and temporary task details out of memory.",
		],
		parameters: Type.Object({
			title: Type.String({ description: "A few words naming the fact" }),
			text: Type.String({ description: "The fact itself, self-contained" }),
			scope: Type.Optional(StringEnum(["project", "global"] as const)),
		}),
		executionMode: "sequential",
		async execute(_id, params, _signal, _onUpdate, ctx) {
			const text = params.text.trim();
			if (!text) throw new Error("Nothing to remember: text is empty.");
			if (text.length > 1500) throw new Error("Too long for one memory (limit 1,500 characters): save one fact per call.");
			const date = new Date().toISOString().slice(0, 10);
			const slug = params.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 50) || "note";
			mkdirSync(dir, { recursive: true, mode: 0o700 });
			const file = `${date}-${slug}-${randomUUID()}.md`;
			const scope = params.scope === "global" ? "global" : ctx.cwd;
			writeFileSync(join(dir, file), `---\ndate: ${date}\nscope: ${scope}\nsource: user\ntitle: ${oneLine(params.title, 100)}\n---\n${text}\n`, { flag: "wx", mode: 0o600 });
			return { content: [{ type: "text", text: `Remembered as ${file}.` }], details: { file } };
		},
	});

	pi.registerTool({
		name: "recall",
		label: "Recall",
		description: "Search what was saved in earlier sessions. Give a few words; returns the best-matching memories for this project and global ones, with their dates.",
		promptSnippet: "Search memories from earlier sessions by words",
		promptGuidelines: ["Before a task that depends on how this user or project does things, call recall with a few words about it unless the memory list already answers it."],
		parameters: Type.Object({ query: Type.String({ description: "A few words to look for" }) }),
		async execute(_id, params, _signal, _onUpdate, ctx) {
			const words = [...new Set(params.query.slice(0, 300).toLowerCase().match(/[\p{L}\p{N}]{3,}/gu) ?? [])].slice(0, 12);
			const project = visible(load(), ctx.cwd);
			const exact = await lexicalSearch(project, words);
			const related = await semanticSearch(params.query, [...new Set([...exact, ...project])].slice(0, 24));
			const matches = [...new Set([...exact.slice(0, 3), ...related, ...exact])].slice(0, 6);
			if (!matches.length) return { content: [{ type: "text", text: "No matching memories." }], details: { found: 0 } };
			const text = matches.map(m => `${m.date} ${m.scope === "global" ? "(global) " : ""}${m.title} [${m.source}, ${m.file}]\n${oneLine(m.text, 1500)}`).join("\n\n");
			return { content: [{ type: "text", text }], details: { found: matches.length } };
		},
	});

	pi.registerCommand("memory", {
		description: "List what is stored in long-term memory for this project",
		handler: async (_args, ctx) => {
			const all = visible(load(), ctx.cwd);
			ctx.ui.notify(all.length ? all.map((m) => `${m.date}  ${m.title}  (${m.file})`).join("\n") + `\n\n${dir}` : `Nothing stored yet (${dir}).`, "info");
		},
	});
}
