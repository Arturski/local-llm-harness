// notes - a short file the model keeps for itself during a session, shown back to it before every step.
//
// Why: the context proxy removes old tool output and Pi summarises long sessions, so what the model read or was
// told early can be gone by the time it matters. Notes are outside the conversation: nothing clears them, and
// they are appended to the end of each request, where they do not disturb the server's prompt cache.
//
// One file per session: <agent folder>/notes/<session id>.md. /notes shows it. NOTES_LIMIT changes the size cap.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { StringEnum } from "@earendil-works/pi-ai";
import { Type } from "typebox";

const LIMIT = Number(process.env.NOTES_LIMIT) || 6000;
const dir = join(process.env.PI_CODING_AGENT_DIR ?? join(homedir(), ".pi", "agent"), "notes");

export default function (pi: ExtensionAPI) {
	const file = (ctx: any) => join(dir, `${ctx.sessionManager.getSessionId() ?? "session"}.md`);
	const read = (ctx: any): string => {
		try {
			return readFileSync(file(ctx), "utf8");
		} catch {
			return "";
		}
	};

	pi.registerTool({
		name: "notes",
		label: "Notes",
		description:
			"Your own notes for this task. They are shown back to you before every step and are never cleared, unlike tool output " +
			`(removed from your context after a few steps) and the conversation (summarised when it gets long). Limit ${LIMIT} characters. ` +
			'mode "append" adds lines to the end; mode "replace" rewrites the whole note (use it to correct or shorten).',
		promptSnippet: "Keep notes that survive when old tool output is cleared and the conversation is summarised",
		promptGuidelines: [
			"At the start of a task with more than a few steps, call notes with the goal and every constraint or format the user gave, in the user's words.",
			"Whenever a tool result holds a fact you will need later, add it to notes before moving on: tool output is removed from your context after a few steps.",
			"Trust your notes over your memory of earlier steps, and keep in notes what is done and what is left.",
		],
		parameters: Type.Object({
			text: Type.String({ description: "The lines to add, or the whole new note" }),
			mode: Type.Optional(StringEnum(["append", "replace"] as const)),
		}),
		executionMode: "sequential",
		async execute(_id, params, _signal, _onUpdate, ctx) {
			const old = read(ctx);
			const next = params.mode === "replace" ? params.text.trim() : (old ? old.replace(/\s+$/, "") + "\n" : "") + params.text.trim();
			if (next.length > LIMIT)
				throw new Error(
					`Notes would be ${next.length} characters; the limit is ${LIMIT}. Nothing was saved. ` +
						'Rewrite them shorter with mode "replace": keep the goal, the constraints, the facts still needed and what is left to do.',
				);
			mkdirSync(dir, { recursive: true });
			writeFileSync(file(ctx), next + "\n");
			return { content: [{ type: "text", text: `Saved (${next.length} of ${LIMIT} characters).` }], details: { chars: next.length } };
		},
	});

	// Recite the notes at the end of every request. Not stored in the session: the file is the only copy.
	pi.on("context", async (event, ctx) => {
		const notes = read(ctx).trim();
		if (!notes) return;
		const text =
			`<notes>\n${notes}\n</notes>\n` +
			"(Your own notes, shown automatically before every step. This is not a new message from the user: carry on with the task.)";
		return { messages: [...event.messages, { role: "user", content: [{ type: "text", text }], timestamp: Date.now() } as any] };
	});

	pi.registerCommand("notes", {
		description: "Show the notes the model is keeping for this session",
		handler: async (_args, ctx) => {
			ctx.ui.notify(existsSync(file(ctx)) ? read(ctx) || "(empty)" : "No notes yet.", "info");
		},
	});
}
