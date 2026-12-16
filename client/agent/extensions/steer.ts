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
//   stuck     commands run since the last file was written or edited, at STEER_STUCK (8) or more
//   clock     minutes used of the budget (and, in the last eighth, a line to leave the program working), when pi-team wrote steer.json (start, deadline) next to this file
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const here = dirname(fileURLToPath(import.meta.url));
const STUCK = Number(process.env.STEER_STUCK ?? 8);
const PLAN_FILES = ["PLAN.md", "CHECKLIST.md"];
const textOf = (c: any): string => (typeof c === "string" ? c : Array.isArray(c) ? c.filter((b) => b?.type === "text").map((b) => b.text ?? "").join("\n") : "");

export function namedFiles(text: string): string[] {
	const out: string[] = [];
	for (const m of text.matchAll(/`([\w./-]+\.(?:js|mjs|ts|py|html|css|md|json|sh|go|rs))`/g))
		if (!out.includes(m[1]) && !m[1].includes("*") && out.length < 12) out.push(m[1]);
	return out;
}

export function statusLine(cwd: string, requestText: string, sinceChange: number, now = Date.now()): string {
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
		// One run was stopped by the clock a few minutes after an edit left a syntax error, and scored 1 of 25 for it.
		if (total > 0 && total - used <= Math.max(5, Math.round(total * 0.12)))
			parts.push("Time is nearly up: stop adding or restructuring. Run the program now, fix only what stops it from running, and leave it working.");
	} catch {}
	return parts.length ? "[Status from the harness] " + parts.join(" ") : "";
}

export default function (pi: ExtensionAPI) {
	let sinceChange = 0;
	pi.on("tool_result", async (event: any) => {
		if ((event.toolName === "write" || event.toolName === "edit") && !event.isError) sinceChange = 0;
		else sinceChange++;
	});
	pi.on("context", async (event: any) => {
		const messages: any[] = event.messages;
		if (!messages?.length) return;
		const request = messages.filter((m) => m.role !== "assistant" && m.role !== "toolResult").map((m) => textOf(m.content ?? m.summary ?? "")).join("\n");
		const line = statusLine(process.cwd(), request, sinceChange);
		if (!line) return;
		const last = messages[messages.length - 1];
		if (last.role !== "toolResult" && last.role !== "user") return;
		const content = typeof last.content === "string" ? [{ type: "text", text: last.content }] : [...(last.content ?? [])];
		content.push({ type: "text", text: "\n" + line });
		return { messages: [...messages.slice(0, -1), { ...last, content }] };
	});
}
