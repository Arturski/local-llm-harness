// steer: one short status line at the end of every request, built from facts the model cannot see for itself.
//
// Why. Measured on one-hour builds with the same settings, one run wrote its command-line runner at minute 15 and
// passed 16 of 25 hidden tests; another never wrote it, spent 40 minutes running inline scripts on one bug, and
// passed none. The profile already says "thin version first" and "park a bug after three attempts"; a small model
// follows that at the start and forgets it. The model also has no clock.
//
// What. Three facts, each shown only while it is true, added to the last message of the outgoing request (not stored
// in the session, so it never accumulates and the earlier text stays identical for the server's prompt cache):
//   missing   files the request names in backticks that are not on disk yet
//   stuck     commands run since the last file was written or edited, at STEER_STUCK (8) or more. Notes files
//             (NOTES.md, PLAN.md, REQUEST.md, CHANGES.md) do not count as a change: found by the challenge suite, a
//             model that wrote NOTES.md between reads reset this counter for 40 minutes without changing any code
//   no code   no code changed yet after STEER_FIRST_EDIT (20%) of the time: on an existing codebase one model
//             read for 40 of 60 minutes before its first edit and never reached half the tickets
//   clock     minutes used of the budget (and, in the last eighth, a line to leave the program working), when pi-team wrote steer.json (start, deadline) next to this file
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const here = dirname(fileURLToPath(import.meta.url));
const STUCK = Number(process.env.STEER_STUCK ?? 8);
const FIRST_EDIT = Number(process.env.STEER_FIRST_EDIT ?? 0.2);
const DRAFT = Number(process.env.STEER_DRAFT ?? 0.6);
const PLAN_FILES = ["PLAN.md", "CHECKLIST.md"];
export const NOTE_FILE = /(^|\/)(NOTES|PLAN|REQUEST|CHANGES|CHECKLIST|TODO)\.md$/;
const textOf = (c: any): string => (typeof c === "string" ? c : Array.isArray(c) ? c.filter((b) => b?.type === "text").map((b) => b.text ?? "").join("\n") : "");

const SKIP = new Set(["node_modules", ".git", ".team", "dist", "build", "__pycache__", "data"]);
// Newest change time of any file that is not a notes file. Read from the disk, so a change made with sed or a patch
// script in the shell counts the same as one made with the edit tool.
export function codeStamp(root: string): number {
	let newest = 0;
	const walk = (dir: string, depth: number) => {
		if (depth > 4) return;
		let names: string[] = [];
		try { names = readdirSync(dir); } catch { return; }
		for (const n of names) {
			if (SKIP.has(n) || n.startsWith(".")) continue;
			const p = join(dir, n);
			let st; try { st = statSync(p); } catch { continue; }
			if (st.isDirectory()) walk(p, depth + 1);
			else if (!NOTE_FILE.test(n) && st.mtimeMs > newest) newest = st.mtimeMs;
		}
	};
	walk(root, 0);
	return newest;
}

export function namedFiles(text: string): string[] {
	const out: string[] = [];
	for (const m of text.matchAll(/`([\w./-]+\.(?:js|mjs|ts|py|html|css|md|json|sh|go|rs))`/g))
		if (!out.includes(m[1]) && !m[1].includes("*") && out.length < 12) out.push(m[1]);
	return out;
}

export function statusLine(cwd: string, requestText: string, sinceChange: number, now = Date.now(), codeChanged = true): string {
	const parts: string[] = [];
	const planned = PLAN_FILES.some((f) => existsSync(join(cwd, f)));
	const missing = namedFiles(requestText).filter((f) => !existsSync(join(cwd, f)));
	if (planned && missing.length)
		parts.push(`Not on disk yet: ${missing.join(", ")}. Make the smallest working version of each before improving anything else.`);
	if (sinceChange >= STUCK)
		parts.push(`${sinceChange} commands since you last changed a file. Make the change now, or write this bug in the plan as open and go on with the next part.`);
	try {
		const c = JSON.parse(readFileSync(join(here, "steer.json"), "utf8"));
		const used = Math.round((now / 1000 - c.start) / 60), total = Math.round((c.deadline - c.start) / 60);
		if (total > 0 && used >= 0) parts.push(`${used} of ${total} minutes used.`);
		if (!codeChanged && total > 0 && used >= Math.max(5, total * FIRST_EDIT))
			parts.push("No code has been changed yet. Take the first item of your plan and change the code for it now; read only what that item needs, and note the rest in NOTES.md.");
		// Two of ten round-1 runs read until the clock ran out and wrote no report (scored 0); in round 2 the reports
		// written in the last minutes were thinner than the notes behind them. A draft by 60% of the time fixes both.
		if (total > 0 && used >= total * DRAFT && /REPORT\.md/.test(requestText) && !existsSync(join(cwd, "REPORT.md")))
			parts.push("Write a first REPORT.md now from what you know so far (and FINDINGS.md), with the numbers you measured; then go on with the work and update the report at the end.");
		// One run was stopped by the clock a few minutes after an edit left a syntax error, and scored 1 of 25 for it.
		if (total > 0 && total - used <= Math.max(5, Math.round(total * 0.12)))
			parts.push("Time is nearly up: stop adding or restructuring. Run the program now, fix only what stops it from running, and leave it working.");
	} catch {}
	return parts.length ? "[Status from the harness] " + parts.join(" ") : "";
}

export default function (pi: ExtensionAPI) {
	let sinceChange = 0, codeChanged = false, stamp = codeStamp(process.cwd());
	pi.on("tool_result", async () => {
		const now = codeStamp(process.cwd());
		if (now > stamp) { stamp = now; sinceChange = 0; codeChanged = true; }
		else sinceChange++;
	});
	pi.on("context", async (event: any) => {
		const messages: any[] = event.messages;
		if (!messages?.length) return;
		const request = messages.filter((m) => m.role !== "assistant" && m.role !== "toolResult").map((m) => textOf(m.content ?? m.summary ?? "")).join("\n");
		const line = statusLine(process.cwd(), request, sinceChange, Date.now(), codeChanged);
		if (!line) return;
		const last = messages[messages.length - 1];
		if (last.role !== "toolResult" && last.role !== "user") return;
		const content = typeof last.content === "string" ? [{ type: "text", text: last.content }] : [...(last.content ?? [])];
		content.push({ type: "text", text: "\n" + line });
		return { messages: [...messages.slice(0, -1), { ...last, content }] };
	});
}
