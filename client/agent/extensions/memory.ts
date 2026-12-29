// memory - long-term memory as dated plain files, searched by words. No vector store, no graph.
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
			const words = [...new Set(params.query.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length >= 3))];
			const scored = visible(load(), ctx.cwd)
				.map((m) => ({ m, hits: words.filter((w) => (m.title + " " + m.text).toLowerCase().includes(w)).length }))
				.filter((x) => x.hits > 0)
				.sort((a, b) => b.hits - a.hits)
				.slice(0, 6);
			if (!scored.length) return { content: [{ type: "text", text: `Nothing stored matches "${params.query}".` }], details: { found: 0 } };
			const text = scored.map(({ m }) => `${m.date} ${m.scope === "global" ? "(global) " : ""}${m.title} [${m.source}, ${m.file}]\n${oneLine(m.text, 1500)}`).join("\n\n");
			return { content: [{ type: "text", text }], details: { found: scored.length } };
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
