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
// The request is also written to REQUEST.md in the folder, once, so it is on disk like everything else. Found by the
// challenge suite: the card used to cut the request at 7,000 characters, and every brief in the suite is 9,000 to
// 12,400. After a compaction one model read "tickets #9-#13 truncated", could not find them anywhere (the prompt
// goes in on standard input, so it is in no file) and planned them out: 10 of 28 tests lost to the harness.
//
// The card also lists what the model has changed since the session started (files, lines added and removed), from
// a copy of the folder taken when the extension loads. Found by the challenge suite: after a compaction one model
// lost track of its own fixes and spent its last 25 minutes re-reading files and re-applying patches that failed
// because they were already in place.
//
// Settings: STATE_CARD_PLAN (characters of the plan file kept, 3000), STATE_CARD_FILES (files listed, 40),
// STATE_CARD_REQUEST (characters of the request kept in the card, 16000; the rest is in REQUEST.md).
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { existsSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";

const PLAN = Number(process.env.STATE_CARD_PLAN ?? 3000);
const FILES = Number(process.env.STATE_CARD_FILES ?? 40);
const REQ = Number(process.env.STATE_CARD_REQUEST ?? 16000);
export const REQUEST_FILE = "REQUEST.md";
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

const NOTES = /(^|\/)(NOTES|PLAN|REQUEST|CHANGES|CHECKLIST|TODO)\.md$/;

export function snapshot(root: string): Map<string, string> {
	const out = new Map<string, string>();
	const walk = (dir: string, depth: number) => {
		if (depth > 4 || out.size > 2000) return;
		let names: string[] = [];
		try { names = readdirSync(dir); } catch { return; }
		for (const n of names) {
			if (SKIP.has(n) || n.startsWith(".")) continue;
			const p = join(dir, n);
			let st; try { st = statSync(p); } catch { continue; }
			if (st.isDirectory()) walk(p, depth + 1);
			else if (st.size < 200_000) { try { out.set(relative(root, p), readFileSync(p, "utf8")); } catch {} }
		}
	};
	walk(root, 0);
	return out;
}

// Lines added and removed, counted as multisets: enough to say "changed, about this much", no diff needed.
function delta(a: string, b: string): [number, number] {
	const count = (s: string) => { const m = new Map<string, number>(); for (const l of s.split("\n")) m.set(l, (m.get(l) ?? 0) + 1); return m; };
	const ma = count(a), mb = count(b);
	let add = 0, del = 0;
	for (const [l, n] of mb) add += Math.max(0, n - (ma.get(l) ?? 0));
	for (const [l, n] of ma) del += Math.max(0, n - (mb.get(l) ?? 0));
	return [add, del];
}

export function changesSince(root: string, base: Map<string, string> | null): string[] {
	if (!base) return [];
	const now = snapshot(root), rows: string[] = [];
	for (const [p, text] of now) {
		if (NOTES.test(p)) continue;
		const old = base.get(p);
		if (old === undefined) rows.push(`- ${p}: new, ${text.split("\n").length} lines`);
		else if (old !== text) { const [a, d] = delta(old, text); rows.push(`- ${p}: +${a} -${d} lines`); }
	}
	for (const p of base.keys()) if (!now.has(p) && !NOTES.test(p)) rows.push(`- ${p}: deleted`);
	return rows.slice(0, 25).concat(rows.length > 25 ? [`- ... and ${rows.length - 25} more`] : []);
}

let BASE: Map<string, string> | null = null;

export function buildCard(cwd: string, entries: any[], base: Map<string, string> | null = BASE): string {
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
	let saved = false;
	try {
		const p = join(cwd, REQUEST_FILE);
		if (request && !existsSync(p)) writeFileSync(p, request);
		saved = existsSync(p);
	} catch {}
	const reqText = request.length > REQ
		? request.slice(0, REQ) + `\n[... ${request.length - REQ} more characters: the whole request is in ${REQUEST_FILE}. Read the rest of it from there before you plan.]`
		: request;
	const plans = PLAN_FILES.filter((f) => existsSync(join(cwd, f))).map((f) => `### ${f}\n${clip(readFileSync(join(cwd, f), "utf8"), PLAN)}`);
	return [
		"The earlier part of this session was cleared to free the window. Nothing is lost: the files on disk are the state.",
		"## The request, word for word" + (saved ? ` (also on disk as ${REQUEST_FILE})` : "") + "\n" + reqText,
		plans.length ? "## The plan on disk\n" + plans.join("\n\n") : "## The plan on disk\nThere is no plan file yet. Write one before anything else.",
		"## What you have changed in this session (already done: do not apply it again; check the file before re-doing a fix)\n" + (changesSince(cwd, base).join("\n") || "(nothing yet)"),
		"## Files, most recently changed first\n" + (listFiles(cwd).join("\n") || "(none)"),
		"## Your last steps before the window was cleared\n" + (did.slice(-8).map((d) => "- " + d).join("\n") || "(none)"),
		"## The last things you said\n" + (said.slice(-3).map((s) => "- " + s).join("\n") || "(none)"),
		"Carry on from here. Do not re-read files to get your bearings: open a file only when you are about to change it. If the plan file is behind what the files show, bring it up to date first, in one edit.",
	].join("\n\n");
}

export default function (pi: ExtensionAPI) {
	try { BASE = snapshot(process.cwd()); } catch { BASE = null; }
	pi.on("session_before_compact", async (event: any, ctx: any) => {
		const { preparation, branchEntries } = event;
		if (!preparation?.firstKeptEntryId) return; // nothing we can anchor on: let Pi do its own
		return { compaction: { summary: buildCard(ctx?.cwd ?? process.cwd(), branchEntries ?? []), firstKeptEntryId: preparation.firstKeptEntryId, tokensBefore: preparation.tokensBefore } };
	});
}
