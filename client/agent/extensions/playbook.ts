// playbook - a short list of lessons from earlier work, each with a count of how often it was used and helped.
//
//   <agent folder>/playbook.md               - [L3] (used 4, helped 3) Load three.js as an ES module ...
//   <agent folder>/playbook-proposals.md     lessons the model suggested, waiting for you
//
// The model reads the playbook at the start of a session, reports when a lesson applied (which only moves the
// counters), and can propose a new lesson. It cannot add, change or remove a lesson: that is `client/playbook
// approve|reject|retire`, one item at a time, by you. /playbook shows both files.
import { appendFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const home = process.env.PI_CODING_AGENT_DIR ?? join(homedir(), ".pi", "agent");
const BOOK = join(home, "playbook.md");
const PROPOSALS = join(home, "playbook-proposals.md");
const ITEM = /^- \[(L\d+)\] \(used (\d+), helped (\d+)\) (.+)$/;

const read = (p: string) => {
	try {
		return readFileSync(p, "utf8");
	} catch {
		return "";
	}
};
const items = () =>
	read(BOOK)
		.split("\n")
		.map((l) => ITEM.exec(l))
		.filter(Boolean)
		.map((m) => ({ id: m![1], used: +m![2], helped: +m![3], text: m![4] }));

export default function (pi: ExtensionAPI) {
	let shown: string | undefined; // fixed for the session, so the prompt prefix stays cached

	pi.on("session_start", async () => {
		shown = undefined;
	});

	pi.on("before_agent_start", async (event) => {
		if (shown === undefined) {
			const list = items();
			shown = list.length
				? "<playbook>\nLessons from earlier work on this machine. Apply the ones that fit the task.\n" + list.map((i) => `- [${i.id}] ${i.text}`).join("\n") + "\n</playbook>"
				: "";
		}
		if (shown) return { systemPrompt: event.systemPrompt + "\n\n" + shown };
	});

	pi.registerTool({
		name: "lesson_feedback",
		label: "Lesson feedback",
		description: "Report that a playbook lesson applied to this task, and whether following it helped. Only the lesson's counters change.",
		promptGuidelines: ["When a playbook lesson applied to what you just did, call lesson_feedback once with its id and whether it helped."],
		parameters: Type.Object({
			id: Type.String({ description: "The lesson's id, e.g. L3" }),
			helped: Type.Boolean({ description: "true if following it avoided a problem or saved work; false if it was wrong or got in the way" }),
		}),
		executionMode: "sequential",
		async execute(_id, params) {
			const id = params.id.replace(/[\[\]]/g, "").toUpperCase();
			let found = false;
			const next = read(BOOK)
				.split("\n")
				.map((l) => {
					const m = ITEM.exec(l);
					if (!m || m[1] !== id) return l;
					found = true;
					return `- [${m[1]}] (used ${+m[2] + 1}, helped ${+m[3] + (params.helped ? 1 : 0)}) ${m[4]}`;
				})
				.join("\n");
			if (!found) throw new Error(`No lesson ${id} in the playbook.`);
			writeFileSync(BOOK, next);
			return { content: [{ type: "text", text: `Noted for ${id}.` }], details: { id, helped: params.helped } };
		},
	});

	pi.registerTool({
		name: "propose_lesson",
		label: "Propose lesson",
		description:
			"Suggest a one-line lesson for the playbook, after a mistake that cost real time and that a short rule would have prevented. " +
			"It is saved for the user to review; it does not join the playbook unless they approve it.",
		promptGuidelines: ["After losing real time to a mistake a one-line rule would have prevented, call propose_lesson with the rule and what happened. Propose rarely: one good lesson, not a list."],
		parameters: Type.Object({
			lesson: Type.String({ description: "The rule, one or two sentences, general enough to apply again" }),
			evidence: Type.String({ description: "What went wrong this time, briefly" }),
		}),
		executionMode: "sequential",
		async execute(_id, params, _signal, _onUpdate, ctx) {
			mkdirSync(home, { recursive: true });
			const line = (s: string) => s.replace(/\s+/g, " ").trim();
			appendFileSync(PROPOSALS, `- ${new Date().toISOString().slice(0, 10)} | ${line(params.lesson)} | evidence: ${line(params.evidence)} | from: ${ctx.cwd}\n`);
			return { content: [{ type: "text", text: "Proposed. The user decides whether it joins the playbook." }], details: {} };
		},
	});

	pi.registerCommand("playbook", {
		description: "Show the playbook and the lessons waiting for approval",
		handler: async (_args, ctx) => {
			ctx.ui.notify(`${read(BOOK).trim() || "The playbook is empty."}\n\nWaiting for approval:\n${read(PROPOSALS).trim() || "(nothing)"}\n\nApprove or reject with: client/playbook`, "info");
		},
	});
}
