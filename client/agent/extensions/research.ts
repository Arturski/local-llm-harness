// research tools for the researcher profile: web_search, read_page, find_in_page, save_finding.
// Each one runs team/bin/research, which keeps what was searched, read and noted in .research/ in the current
// folder, so findings can be checked afterwards (`research check`) and survive a context reset (`research state`).
import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

export default function (pi: ExtensionAPI) {
	const agent = process.env.PI_CODING_AGENT_DIR ?? join(homedir(), ".pi", "agent");
	const bin = [process.env.RESEARCH_BIN, join(agent, "team", "bin", "research")].find((p) => p && existsSync(p));
	if (!bin) return;

	const run = (args: string[], cwd: string, signal?: AbortSignal) =>
		new Promise<string>((done) => {
			execFile("python3", [bin, ...args], { cwd, timeout: 60_000, maxBuffer: 2_000_000, signal }, (_error, stdout, stderr) =>
				done((String(stdout) + String(stderr)).trim() || "(no output)"),
			);
		});
	const text = (t: string) => ({ content: [{ type: "text" as const, text: t }], details: {} });

	pi.registerTool({
		name: "web_search",
		label: "Search",
		description: "Search for pages. Returns title, address, date, kind of source and a short snippet for the best matches. A query that was already run is refused.",
		promptSnippet: "Search for pages (snippets only; read a page before relying on it)",
		parameters: Type.Object({
			query: Type.String({ description: "A few key words, not a sentence" }),
			papers: Type.Optional(Type.Boolean({ description: "Search scholarly papers instead of the web" })),
		}),
		async execute(_id, p, signal, _u, ctx) {
			return text(await run(["search", p.query, ...(p.papers ? ["--papers"] : [])], ctx.cwd, signal));
		},
	});

	pi.registerTool({
		name: "read_page",
		label: "Read page",
		description: "Read one page from the search results. The full text is kept on disk; you get the paragraphs that match your goal.",
		promptSnippet: "Read a page; say what you are looking for and get the matching paragraphs",
		parameters: Type.Object({
			url: Type.String({ description: "The page address, exactly as the search gave it" }),
			goal: Type.Optional(Type.String({ description: "What you need from this page, in a few words" })),
		}),
		async execute(_id, p, signal, _u, ctx) {
			return text(await run(["read", p.url, "--goal", p.goal ?? ""], ctx.cwd, signal));
		},
	});

	pi.registerTool({
		name: "find_in_page",
		label: "Find in page",
		description: "Search the full text of a page for words (all must occur in a paragraph) or a /regular expression/.",
		promptSnippet: "Find words or a /regex/ in the full text of a page",
		parameters: Type.Object({ url: Type.String(), pattern: Type.String({ description: 'Words, or /regex/' }) }),
		async execute(_id, p, signal, _u, ctx) {
			return text(await run(["find", p.url, p.pattern], ctx.cwd, signal));
		},
	});

	pi.registerTool({
		name: "save_finding",
		label: "Save finding",
		description: "Store one finding with its proof: the claim in your words and a quote copied word for word from a page you have read. The quote is checked against the page; a finding that is not saved cannot be cited.",
		promptSnippet: "Store a finding with a word-for-word quote from a page you read; returns its citation id",
		parameters: Type.Object({
			url: Type.String(),
			quote: Type.String({ description: "A sentence or clause copied exactly from the page" }),
			claim: Type.String({ description: "What this shows, in one sentence" }),
		}),
		async execute(_id, p, signal, _u, ctx) {
			return text(await run(["note", "--url", p.url, "--quote", p.quote, "--claim", p.claim], ctx.cwd, signal));
		},
	});
}
