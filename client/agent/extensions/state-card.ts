// state-card: when the window fills, replace Pi's written summary with a short card built from the disk.
//
// Why. Pi's own compaction asks the model to write a summary, and each summary builds on the last. Measured on a
// one-hour build: the summary grew from 4,000 to 21,000 characters, each one took up to three minutes to write, and
// by mid-run the window was 80% full straight after a compaction, so the next one came three steps later. About 23
// of 60 minutes went to writing summaries. The summary is also where the model lost its place and re-read its files.
//
// What. The card costs no model call and has a fixed size. It holds the original request word for word, the plan
// file as it is on disk, the list of files with their line counts, and the last few things the model did and said.
// The files are the state; the card only says where to look.
//
// Settings: STATE_CARD_PLAN (characters of the plan file kept, 3000), STATE_CARD_FILES (files listed, 40).
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const PLAN = Number(process.env.STATE_CARD_PLAN ?? 3000);
const FILES = Number(process.env.STATE_CARD_FILES ?? 40);
const PLAN_FILES = ["PLAN.md", "CHECKLIST.md", "TODO.md"];
const SKIP = new Set(["node_modules", ".git", ".team", "dist", "build", "__pycache__"]);

const textOf = (c: any): string => (typeof c === "string" ? c : Array.isArray(c) ? c.filter((b) => b?.type === "text").map((b) => b.text ?? "").join("\n") : "");
const clip = (s: string, n: number) => (s.length > n ? s.slice(0, n) + `\n[... ${s.length - n} more characters in the file]` : s);

function listFiles(root: string): string[] {
	const out: { p: string; lines: number; m: number }[] = [];
	const walk = (dir: string, depth: number) => {
		if (depth > 3) return;
		let names: string[] = [];
		try { names = readdirSync(dir); } catch { return; }
		for (const n of names) {
			if (SKIP.has(n) || n.startsWith(".")) continue;
			const p = join(dir, n);
			let st; try { st = statSync(p); } catch { continue; }
			if (st.isDirectory()) walk(p, depth + 1);
			else if (st.size < 400_000) {
				let lines = 0;
				try { lines = readFileSync(p, "utf8").split("\n").length; } catch {}
				out.push({ p: relative(root, p), lines, m: st.mtimeMs });
			}
		}
	};
	walk(root, 0);
	out.sort((a, b) => b.m - a.m); // most recently changed first
	const shown = out.slice(0, FILES).map((f) => `- ${f.p} (${f.lines} lines)`);
	if (out.length > FILES) shown.push(`- ... and ${out.length - FILES} older files`);
	return shown;
}

export function buildCard(cwd: string, entries: any[]): string {
	const msgs = entries.filter((e) => e?.type === "message" && e.message).map((e) => e.message);
	const request = textOf(msgs.find((m) => m.role === "user")?.content);
	const did: string[] = [], said: string[] = [];
	for (const m of msgs) {
		if (m.role !== "assistant") continue;
		const t = textOf(m.content).trim();
		if (t) said.push(t.length > 300 ? t.slice(0, 300) + " ..." : t);
		for (const b of m.content ?? [])
			if (b?.type === "toolCall") {
				const a = b.arguments ?? {};
				did.push(`${b.name} ${String(a.path ?? a.command ?? "").replace(/\s+/g, " ").slice(0, 110)}`);
			}
	}
	const plans = PLAN_FILES.filter((f) => existsSync(join(cwd, f))).map((f) => `### ${f}\n${clip(readFileSync(join(cwd, f), "utf8"), PLAN)}`);
	return [
		"The earlier part of this session was cleared to free the window. Nothing is lost: the files on disk are the state.",
		"## The request, word for word\n" + clip(request, 7000),
		plans.length ? "## The plan on disk\n" + plans.join("\n\n") : "## The plan on disk\nThere is no plan file yet. Write one before anything else.",
		"## Files, most recently changed first\n" + (listFiles(cwd).join("\n") || "(none)"),
		"## Your last steps before the window was cleared\n" + (did.slice(-8).map((d) => "- " + d).join("\n") || "(none)"),
		"## The last things you said\n" + (said.slice(-3).map((s) => "- " + s).join("\n") || "(none)"),
		"Carry on from here. Do not re-read files to get your bearings: open a file only when you are about to change it. If the plan file is behind what the files show, bring it up to date first, in one edit.",
	].join("\n\n");
}

export default function (pi: ExtensionAPI) {
	pi.on("session_before_compact", async (event: any, ctx: any) => {
		const { preparation, branchEntries } = event;
		if (!preparation?.firstKeptEntryId) return; // nothing we can anchor on: let Pi do its own
		return { compaction: { summary: buildCard(ctx?.cwd ?? process.cwd(), branchEntries ?? []), firstKeptEntryId: preparation.firstKeptEntryId, tokensBefore: preparation.tokensBefore } };
	});
}
