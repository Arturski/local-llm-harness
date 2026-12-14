// tasks - the model breaks a task into steps, works through them one at a time and checks them off; for bigger
// or unclear work it first goes into a read-only planning mode and comes back with a concrete plan to approve.
//
// What it adds:
// - `tasks`: the model's own checklist (plan, start, done with what was checked, add, drop). Shown above the
//   input box and recited to the model before every step, so it survives cleared tool output and summaries.
// - If a run ends with steps still open, the model is sent back to finish them (twice at most per message),
//   unless it stopped to ask you something.
// - A message you type while it works is answered first, then it carries on.
// - Planning mode: `/plan` (or `/plan <what>`), `--plan`, asking for "a plan" in your message, or the model
//   calling `plan_mode` for big or unclear work. Writing tools are blocked and bash is limited to commands that
//   only read. The model explores, asks what only you can decide, and calls `submit_plan`: goal, findings,
//   approach, steps that each say how they will be checked, risks. You approve, change or cancel it; approved
//   steps become the task list. Without a screen (team run --json) a plan is approved as submitted.
// - `/tasks` shows the list. Plans are kept in <agent folder>/plans/.
import { mkdirSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { StringEnum } from "@earendil-works/pi-ai";
import { Type } from "typebox";

type Status = "pending" | "active" | "done" | "dropped";
interface Step { id: number; text: string; status: Status; note?: string }
interface State { goal: string; steps: Step[]; planning: boolean; planningReason?: string; awaiting?: boolean }

const MAX_NUDGES = 2;
const plansDir = join(process.env.PI_CODING_AGENT_DIR ?? join(homedir(), ".pi", "agent"), "plans");
const WRITE_TOOLS = new Set(["edit", "write"]);

// Bash in planning mode: commands that only read. Anything that writes, installs, moves or kills is refused.
const UNSAFE = [/\b(rm|rmdir|mv|cp|mkdir|touch|chmod|chown|ln|tee|truncate|dd|shred|sudo|su|kill|pkill|killall|reboot|shutdown)\b/,
	/(^|[^<0-9&])>(?!&)/, />>/, /\b(npm|yarn|pnpm)\s+(install|add|remove|uninstall|update|ci|publish|link)\b/, /\bpip3?\s+(install|uninstall)\b/,
	/\bapt(-get)?\s+(install|remove|purge|upgrade)\b/, /\bbrew\s+(install|uninstall|upgrade)\b/, /\bsed\s+(-[a-zA-Z]*i|--in-place)/,
	/\bgit\s+(add|commit|push|pull|merge|rebase|reset|checkout|switch|stash|cherry-pick|revert|tag|init|clone|clean|rm|mv)\b/,
	/\bsystemctl\s+(start|stop|restart|enable|disable)\b/, /\b(docker|podman)\s+(run|rm|rmi|stop|kill|exec|compose)\b/, /\bcurl\b.*\s-(X\s*(POST|PUT|DELETE|PATCH)|d\b|-data)/];
const readOnly = (cmd: string) => !UNSAFE.some((re) => re.test(cmd));

// A message that asks for work with several parts (two action words, or one in a long message), not a question.
const ACTIONS = /\b(fix|add|build|create|make|write|implement|refactor|set ?up|install|configure|update|change|rename|move|migrate|deploy|test|debug|convert|generate|clean|remove|delete|port|upgrade|research|compare|analy[sz]e|review|document|organi[sz]e|prepare|draft|check|find|replace|improve|optimi[sz]e|benchmark)\b/gi;
function looksLikeTask(text: string): boolean {
	const t = text.trim();
	if (t.length < 25) return false;
	const verbs = new Set((t.match(ACTIONS) ?? []).map((v) => v.toLowerCase())).size;
	const question = /\?\s*$/.test(t) || /^(what|why|how|who|when|where|which|is|are|does|do|did|can|could|should|would|will|explain|tell me|describe)\b/i.test(t);
	return question ? verbs >= 3 : verbs >= 2 || (verbs >= 1 && t.length > 140);
}

const PLAN_WORDS = /\b(make|build|create|write|draft|give me|come up with|put together|need)\s+(me\s+)?(a|an|the)\s+((detailed|concrete|full|step[- ]by[- ]step|proper|good)\s+)?plan\b|\bplan (out|for|how)\b|^\s*plan\b/i;

// Opt-in by default: the list and planning mode start only when the user asks (a plan, a checklist, steps,
// /plan). In a 60-run benchmark the automatic version cost 40-60% more time and 30-40% more tokens for no gain
// in passes. PI_TASKS_AUTO=1 brings back the automatic hints, the first-change gate and the plan_mode advice.
const AUTO = process.env.PI_TASKS_AUTO === "1";
const ASKED_FOR_LIST = /\b(check ?list|to-?do list|task list|step[- ]by[- ]step|break (it|this|that) down|in steps|steps? (for|to)|track (the|your) (steps|progress))\b/i;

const GUIDELINES_OPT_IN = [
	"Use the tasks list only when the user asks for one (a checklist, steps, a plan to follow) or after they approve a plan from submit_plan. Otherwise just do the work.",
	"With a list: work one step at a time, then call tasks with action done and what you checked (the next step starts by itself). Do not finish while a step is open: finish it, drop it with the reason, or ask the user.",
	"Use plan_mode only when the user asks for a plan before the work.",
];

const GUIDELINES_AUTO = [
	"First decide what the user's message is. A question or conversation: answer it directly, without a task list. A task that needs more than two actions: before anything else call tasks with action plan, the goal in the user's words and detailed steps, each one concrete action and how you will check it.",
	"Work one step at a time: do it, check it, then call tasks with action done and what you checked (the next step starts by itself). Add steps you discover, drop steps that turn out to be unneeded with the reason. Do not finish while a step is open: finish it, drop it, or ask the user.",
	"If the work is large, unclear or could be done several ways (a new feature, a redesign, a migration, a setup with many parts, more than about 8 steps), call plan_mode before changing anything.",
	"When the user writes while you are working, answer them first in a sentence or two, change the task list if it changes the work, then carry on.",
];
const GUIDELINES = AUTO ? GUIDELINES_AUTO : GUIDELINES_OPT_IN;

const PLANNING = `[PLANNING MODE] You are making a plan, not doing the work. Files cannot be written, and bash only runs commands that read.
1. Understand: restate the goal and every constraint the user gave. Read the files, configs and docs that matter; note facts with their file and line.
2. Ask: if something only the user can decide is unclear, ask at most 3 short questions, each with the options you see and the one you recommend, then stop and wait.
3. Choose: name two ways to do it, pick one and say why.
4. Steps: 3 to 15 steps in order. Each is one concrete action small enough to check: what to do, where (files, commands), and how to verify it (a test, a command and its expected output, something to look at).
5. Risks: what could go wrong, how to undo it, and what is out of scope.
Then call submit_plan. Do not start the work until the plan is approved.`;

export default function (pi: ExtensionAPI) {
	let st: State = { goal: "", steps: [], planning: false };
	let nudges = 0;
	let lastText = "";
	let submitted = false;
	let needList = false;   // this message looks like a task and no list has been made for it yet
	let gated = false;      // the first change without a list has been refused once already

	const open = () => (st.awaiting ? [] : st.steps.filter((s) => s.status === "pending" || s.status === "active"));
	const mark = (s: Step) => (s.status === "done" ? "[x]" : s.status === "dropped" ? "[-]" : s.status === "active" ? "[>]" : "[ ]");
	const listText = () =>
		(st.goal ? `Goal: ${st.goal}\n` : "") +
		st.steps.map((s) => `${mark(s)} ${s.id}. ${s.text}${s.note ? `  (${s.status === "dropped" ? "dropped: " : "checked: "}${s.note})` : ""}`).join("\n");

	function show(ctx: any) {
		if (!ctx?.hasUI) return;
		const t = ctx.ui.theme;
		if (st.planning) ctx.ui.setStatus("tasks", t.fg("warning", "⏸ planning (read-only)"));
		else if (st.steps.length) ctx.ui.setStatus("tasks", t.fg("accent", `☑ ${st.steps.filter((s) => s.status === "done").length}/${st.steps.filter((s) => s.status !== "dropped").length}`));
		else ctx.ui.setStatus("tasks", undefined);
		if (!st.steps.length || !open().length) return ctx.ui.setWidget("tasks", undefined);
		ctx.ui.setWidget("tasks", st.steps.map((s) => {
			const text = s.text.length > 90 ? s.text.slice(0, 87) + "..." : s.text;
			if (s.status === "done") return t.fg("success", "☑ ") + t.fg("muted", t.strikethrough(text));
			if (s.status === "dropped") return t.fg("dim", "☒ " + t.strikethrough(text));
			if (s.status === "active") return t.fg("accent", "▶ " + text);
			return t.fg("muted", "☐ ") + text;
		}));
	}
	const save = (ctx: any) => { pi.appendEntry("tasks-state", st); show(ctx); };

	function setPlanning(on: boolean, ctx: any, reason = "") {
		st.planning = on; st.planningReason = reason; submitted = false; nudges = 0;
		save(ctx);
		if (ctx?.hasUI) ctx.ui.notify(on ? "Planning mode: read-only until you approve a plan. /plan again to leave." : "Planning mode off.", "info");
	}

	pi.registerFlag("plan", { description: "Start in planning mode (read-only until a plan is approved)", type: "boolean", default: false });

	pi.on("session_start", async (_e, ctx) => {
		const last = (ctx.sessionManager.getBranch() as any[]).filter((e) => e.type === "custom" && e.customType === "tasks-state").pop();
		if (last?.data) st = last.data;
		if (pi.getFlag("plan") === true) st.planning = true;
		show(ctx);
	});

	// ---- the checklist -------------------------------------------------------------------------------------
	pi.registerTool({
		name: "tasks",
		label: "Tasks",
		description:
			"Your checklist for the current task, shown to the user and to you before every step. Actions: " +
			"plan (goal, steps: replaces the list), done (id, default the active step; note: what you checked; the next step starts), start (id), " +
			"add (text, after?: id), drop (id, note: why), show.",
		promptSnippet: "Break a task into steps, work through them and check them off",
		promptGuidelines: GUIDELINES,
		parameters: Type.Object({
			action: StringEnum(["plan", "done", "start", "add", "drop", "show"] as const),
			goal: Type.Optional(Type.String({ description: "plan: the goal in the user's words" })),
			steps: Type.Optional(Type.Array(Type.String(), { description: "plan: the steps in order, each a concrete action and how to check it" })),
			id: Type.Optional(Type.Number({ description: "done, start, drop: the step number" })),
			text: Type.Optional(Type.String({ description: "add: the new step" })),
			after: Type.Optional(Type.Number({ description: "add: put the new step after this one (default: at the end)" })),
			note: Type.Optional(Type.String({ description: "done: what you ran or looked at to check it; drop: why" })),
		}),
		executionMode: "sequential",
		async execute(_id, p, _signal, _onUpdate, ctx) {
			const fail = (msg: string) => { throw new Error(msg); };
			const find = (id?: number) => st.steps.find((s) => s.id === id) ?? fail(`No step ${id}. The list:\n${listText() || "(empty)"}`);
			let extra = "";
			switch (p.action) {
				case "plan": {
					const steps = (p.steps ?? []).map((s) => s.trim()).filter(Boolean);
					if (steps.length < 2) fail("Give at least 2 steps. For a one-step job, just do it without a list.");
					st.goal = (p.goal ?? "").trim(); st.steps = steps.map((text, i) => ({ id: i + 1, text, status: i ? "pending" : "active" }));
					nudges = 0; needList = false;
					extra = `Start with step 1.`;
					break;
				}
				case "done": {
					const s = p.id == null ? (st.steps.find((x) => x.status === "active") ?? fail("Say which step: id.")) : find(p.id);
					if (!p.note?.trim()) fail(`Say what you checked for step ${s.id} (a command and its result, a test, a file you read) in note.`);
					s.status = "done"; s.note = p.note!.trim();
					const next = st.steps.find((x) => x.status === "pending" || x.status === "active");
					if (next) { next.status = "active"; extra = `Next: step ${next.id}. ${next.text}`; }
					else extra = "All steps are done. Check the result against the goal once more, then give the user a short summary.";
					break;
				}
				case "start": { for (const x of st.steps) if (x.status === "active") x.status = "pending"; find(p.id).status = "active"; break; }
				case "add": {
					if (!p.text?.trim()) fail("Give the new step in text.");
					const id = Math.max(0, ...st.steps.map((s) => s.id)) + 1;
					const at = p.after != null ? st.steps.findIndex((s) => s.id === p.after) + 1 : st.steps.length;
					st.steps.splice(at > 0 ? at : st.steps.length, 0, { id, text: p.text.trim(), status: "pending" });
					extra = `Added as step ${id}.`;
					break;
				}
				case "drop": {
					const s = find(p.id);
					if (!p.note?.trim()) fail(`Say why step ${s.id} is not needed, in note.`);
					s.status = "dropped"; s.note = p.note!.trim();
					if (!st.steps.some((x) => x.status === "active")) { const n = st.steps.find((x) => x.status === "pending"); if (n) n.status = "active"; }
					break;
				}
			}
			save(ctx);
			return { content: [{ type: "text", text: (listText() || "No task list yet.") + (extra ? `\n\n${extra}` : "") }], details: { ...st } };
		},
	});

	// The list goes at the end of every request (not stored in the conversation), like notes.ts.
	pi.on("context", async (event) => {
		if (st.planning) {
			return { messages: [...event.messages, { role: "user", content: [{ type: "text", text: PLANNING + (st.planningReason ? `\n(Why: ${st.planningReason})` : "") }], timestamp: Date.now() } as any] };
		}
		if (!open().length) return;
		const text = `<tasks>\n${listText()}\n</tasks>\n(Your task list, shown automatically before every step. Not a new message from the user: carry on with the active step.)`;
		return { messages: [...event.messages, { role: "user", content: [{ type: "text", text }], timestamp: Date.now() } as any] };
	});

	// ---- talking while it works, and asking for a plan ---------------------------------------------------
	pi.on("input", async (event) => {
		if (event.source === "extension") return { action: "continue" };
		if (event.streamingBehavior === "steer")
			return { action: "transform", text: `(The user wrote this while you were working. Answer it first in a sentence or two, update the task list if it changes the work, then carry on.)\n\n${event.text}` };
		return { action: "continue" };
	});

	pi.on("before_agent_start", async (event: any, ctx) => {
		if (event.messageType !== "user") return;
		nudges = 0; gated = false; needList = false;
		const prompt = String(event.prompt ?? "");
		if (st.awaiting) {
			if (/^\s*(yes|yep|ok(ay)?|go( ahead)?|approved?|do it|start|build it|proceed|looks good|lgtm|sounds good)\b/i.test(prompt)) {
				st.awaiting = false; const first = st.steps.find((x) => x.status === "pending"); if (first) first.status = "active"; save(ctx);
				return { message: { customType: "tasks-hint", content: "(The user approved the plan. The steps are your task list now: start with step 1 and mark each done with what you checked.)", display: false } };
			}
			return;   // still waiting: the user may be asking about or changing the plan
		}
		if (!st.planning && PLAN_WORDS.test(prompt)) setPlanning(true, ctx, "the user asked for a plan");
		needList = !st.planning && !open().length && (AUTO ? looksLikeTask(prompt) : ASKED_FOR_LIST.test(prompt));
		if (needList)
			return { message: { customType: "tasks-hint", content: AUTO ? "(This looks like a task with several parts: start by calling tasks with action plan and detailed steps, then work through them.)" : "(The user asked for steps: start by calling tasks with action plan and detailed steps, then work through them.)", display: false } };
	});

	// ---- do not stop with steps open ---------------------------------------------------------------------
	pi.on("agent_end", async (event) => {
		const a = [...(event.messages as any[])].reverse().find((m) => m.role === "assistant" && Array.isArray(m.content));
		lastText = a ? a.content.filter((c: any) => c.type === "text").map((c: any) => c.text).join("\n").trim() : "";
	});

	pi.on("agent_before_settle", async (event: any) => {
		if (event.outcome !== "completed" || nudges >= MAX_NUDGES) return;
		if (/\?\s*(\*\*)?\s*$/.test(lastText)) return;                      // it stopped to ask the user something
		let content = "";
		if (st.planning && !submitted) content = "You are still in planning mode. Finish looking around and call submit_plan, or ask the user the questions only they can answer.";
		else if (!st.planning && open().length)
			content = `These steps are still open:\n${open().map((s) => `${s.id}. ${s.text}`).join("\n")}\nCarry on with them. If one is not needed, drop it with the reason; if you need the user, ask them and stop.`;
		if (!content) return;
		nudges++;
		return { entries: [...(event.entries ?? []), { type: "custom_message", customType: "tasks-reminder", content, display: false }], continue: true };
	});

	// ---- planning mode -----------------------------------------------------------------------------------
	pi.registerCommand("plan", {
		description: "Planning mode: read-only until you approve a plan. /plan <what> starts planning that.",
		handler: async (args, ctx) => {
			const what = (args ?? "").trim();
			if (what) { if (!st.planning) setPlanning(true, ctx, "the user asked for a plan"); pi.sendUserMessage(what); return; }
			setPlanning(!st.planning, ctx, st.planning ? "" : "the user turned on planning mode");
		},
	});
	pi.registerCommand("tasks", {
		description: "Show the task list",
		handler: async (_a, ctx) => ctx.ui.notify(st.steps.length ? listText() : "No task list.", "info"),
	});

	pi.registerTool({
		name: "plan_mode",
		label: "Plan mode",
		description: AUTO ? "Go into planning mode before large, unclear or many-sided work: read-only exploration, then a concrete plan (submit_plan) for the user to approve." : "Go into planning mode when the user asks for a plan first: read-only exploration, then a concrete plan (submit_plan) for the user to approve.",
		promptSnippet: "Switch to read-only planning before large or unclear work",
		parameters: Type.Object({ reason: Type.String({ description: "why this needs a plan first" }) }),
		async execute(_id, p, _s, _u, ctx) {
			if (!st.planning) setPlanning(true, ctx, p.reason);
			needList = false;
			return { content: [{ type: "text", text: PLANNING }], details: {} };
		},
	});

	pi.on("tool_call", async (event) => {
		const changes = WRITE_TOOLS.has(event.toolName) || (event.toolName === "bash" && !readOnly(String((event.input as any).command ?? "")));
		if (!st.planning) {
			if (needList && changes && !gated && !open().length) {
				gated = true;
				return { block: true, reason: "Before changing anything, make your task list: call tasks with action plan (the goal and detailed steps, each with how you will check it). Then do this again as part of the first step." };
			}
			return;
		}
		if (WRITE_TOOLS.has(event.toolName)) return { block: true, reason: "Planning mode is read-only: nothing can be written until the plan is approved. Call submit_plan with your plan." };
		if (event.toolName === "bash" && !readOnly(String((event.input as any).command ?? "")))
			return { block: true, reason: "Planning mode: only commands that read are allowed (this one could change something). Put it in the plan as a step instead." };
	});

	const PlanStep = Type.Object({
		do: Type.String({ description: "one concrete action" }),
		where: Type.Optional(Type.String({ description: "files, commands or places it touches" })),
		verify: Type.String({ description: "how to check it worked: a test, a command and its expected output, something to look at" }),
	});
	pi.registerTool({
		name: "submit_plan",
		label: "Submit plan",
		description: "Hand in the finished plan for the user to approve. Approved steps become your task list and planning mode ends.",
		promptSnippet: "Submit a concrete plan for approval",
		parameters: Type.Object({
			goal: Type.String({ description: "the goal and the user's constraints, in their words" }),
			findings: Type.Optional(Type.String({ description: "what you found while exploring, with files and lines" })),
			approach: Type.String({ description: "the way you chose, the alternative, and why" }),
			steps: Type.Array(PlanStep, { description: "3 to 15 steps in order" }),
			risks: Type.Optional(Type.String({ description: "what could go wrong, how to undo it, what is out of scope" })),
		}),
		async execute(_id, p, _s, _u, ctx) {
			const steps = (p.steps ?? []).filter((s) => s.do?.trim());
			if (steps.length < 2) throw new Error("A plan needs at least 2 steps (3 to 15 is usual).");
			const vague = steps.map((s, i) => (!s.verify?.trim() || s.verify.trim().length < 8 ? i + 1 : 0)).filter(Boolean);
			if (vague.length) throw new Error(`Steps ${vague.join(", ")} do not say how they will be checked. Give each a verify: a test, a command and its expected output, or something to look at.`);
			const md = [`# Plan: ${p.goal}`, "", p.findings ? `## What I found\n${p.findings}\n` : "", `## Approach\n${p.approach}\n`, "## Steps",
				...steps.map((s, i) => `${i + 1}. ${s.do}${s.where ? ` (${s.where})` : ""}\n   - check: ${s.verify}`), "", p.risks ? `## Risks\n${p.risks}` : ""].filter((x) => x !== "").join("\n");
			let file = "";
			try { mkdirSync(plansDir, { recursive: true }); file = join(plansDir, `${new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-")}-${p.goal.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 40).replace(/-$/, "")}.md`); writeFileSync(file, md + "\n"); } catch { file = ""; }

			let verdict = "approve", notes = "";
			if (ctx.hasUI) {
				ctx.ui.setWidget("tasks", md.split("\n"));
				const choice = await ctx.ui.select("Plan ready - what next?", ["Approve and start", "Approve with a note", "Change the plan", "Cancel"]);
				ctx.ui.setWidget("tasks", undefined);
				if (choice === "Approve with a note") notes = (await ctx.ui.input("Note for the work:", "")) ?? "";
				else if (choice === "Change the plan") { verdict = "change"; notes = (await ctx.ui.input("What should change?", "")) ?? ""; }
				else if (choice !== "Approve and start") verdict = "cancel";
			}
			submitted = true;
			if (verdict === "change")
				return { content: [{ type: "text", text: `The user wants changes before approving:\n${notes || "(no details: ask what to change)"}\nRevise the plan (still read-only) and call submit_plan again.` }], details: {} };
			if (verdict === "cancel") {
				setPlanning(false, ctx);
				return { content: [{ type: "text", text: "The user cancelled the plan. Do not start the work; ask what they want instead." }], details: {} };
			}
			const askedForPlan = st.planningReason === "the user asked for a plan";
			st.goal = p.goal; st.steps = steps.map((s, i) => ({ id: i + 1, text: `${s.do}${s.where ? ` (${s.where})` : ""} - check: ${s.verify}`, status: i ? "pending" : "active" }));
			if (!ctx.hasUI && askedForPlan) {
				// No screen to approve on and the user asked for a plan: show it and wait for their go-ahead.
				for (const x of st.steps) x.status = "pending";
				st.awaiting = true; setPlanning(false, ctx);
				return { content: [{ type: "text", text: `Plan saved${file ? ` to ${file}` : ""}. The user asked for a plan, so do not start the work. Give them the plan in full, readably, and end by asking whether to go ahead.` }], details: { plan: md } };
			}
			st.awaiting = false; setPlanning(false, ctx);
			return { content: [{ type: "text", text: `Plan approved${file ? ` (saved to ${file})` : ""}. Writing is allowed again and the steps are your task list.${notes ? `\nThe user's note: ${notes}` : ""}\n\n${listText()}\n\nStart with step 1 now, and mark each step done with what you checked.` }], details: { plan: md } };
		},
	});
}
