// phase-effort - sets how much the model thinks, and how long one reply may be, by the phase of the job.
//
// Why: measured on three long builds, 45 to 89% of everything the models generated was thinking, and one model spent
// about 60% of three hours in replies that hit the length limit while still thinking. Planning is where thinking pays;
// routine edits and tool calls are not. Also: Pi's "off" level sends no reasoning field, and the server then uses the
// model's default (often "high"), so this extension always sends an explicit value.
//   plan   until a plan file exists in the working folder (PLAN.md, CHECKLIST.md)   -> plan effort, plan cap
//   build  afterwards                                                               -> build effort, build cap
//   debug  while `fails` of the last `window` runs of code failed (looking at files does not count) -> debug effort, debug cap
// Plan effort is "medium", not "high": at high the first reply of one run was 8,192 tokens of thinking and no plan.
// Fallback: some models ignore "low" and think until the reply is cut off (one wrote 21,000 characters of thinking and
// no file, nine times in a row). `pi-team run` counts such replies in phase-effort-state.json; each one lowers every
// phase one step (medium -> low -> none) for the rest of the job. "none" switches thinking off.
// Second fallback: a reply cut off in the middle of a tool call (a whole file in one write) is lost whole, because
// Ollama does not stream a tool call's arguments: it sends the call only once it is complete, so nothing reaches the
// client to rescue (checked: a cut-off write arrives as an empty reply). Some models then try the same write again and
// again (one: 8 tries of about five minutes, 0 lines saved). `pi-team run` counts these as "bigs"; each doubles the
// length of a build or debug reply, up to bigCap, so the write fits. Thinking is already off by then.
// Plan ends early: the plan phase used to last until a plan file existed, and in 10 of 13 one-hour jobs Inkling never
// wrote one, so it thought at plan effort for the whole hour (83-94% of output thinking); its six worst runs (no code
// changed, 10-17 hidden tests) were all of that kind. The plan phase now also ends at the first edit of a non-note
// file, or once `planShare` of the time on steer.json's clock has passed, whichever comes first.
// Settings: phase-effort.json next to this file, e.g. {"plan":"medium","build":"low","debug":"medium",
// "planCap":8192,"buildCap":6144,"debugCap":8192,"fails":3}. Every request is appended to phase-effort.log there.
import { appendFileSync, existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const here = dirname(fileURLToPath(import.meta.url));
const cfg = { planShare: 0.2, plan: "medium", build: "low", debug: "medium", planCap: 8192, buildCap: 6144, debugCap: 8192, fails: 3, window: 5, bigCap: 16384, planFiles: ["PLAN.md", "CHECKLIST.md"] };
try { Object.assign(cfg, JSON.parse(readFileSync(join(here, "phase-effort.json"), "utf8"))); } catch {}

const LEVELS = ["high", "medium", "low", "none"];

export default function (pi: ExtensionAPI) {
	let recent: boolean[] = []; // the last few test or run commands: did each fail?
	let edited = false; // a file other than a note (.md) has been written or edited
	let n = 0;

	pi.on("tool_result", async (event: any) => {
		if ((event.toolName === "edit" || event.toolName === "write") && !event.isError && !/\.md$/i.test(String(event.input?.path ?? ""))) edited = true;
		if (event.toolName !== "bash") return;
		const wcmd = String(event.input?.command ?? "");
		// Some models write files through the shell (cat > f <<EOF, tee, sed -i, python -c open(...,"w")), never with
		// edit or write; a written file that is not a note ends the plan phase too.
		if (!event.isError && (/(^|[^>&0-9])>>?\s*["']?(?!\/dev\/)[\w./-]+(?<!\.md)["']?(\s|$|;|&)/.test(wcmd) || /\btee\s+(-a\s+)?(?!\/dev\/)[\w./-]+(?<!\.md)\b|\bsed\s+-i|open\([^)]*["'][wa]["']/.test(wcmd))) edited = true;
		const text = (event.content ?? []).map((c: any) => c?.text ?? "").join("");
		const cmd = String(event.input?.command ?? "");
		// Looking at files (sed, grep, cat, ls) says nothing about whether the code works: only runs count.
		if (cmd && !/\b(node|python3?|pytest|npm|make|cargo|go|deno|bun|sh|bash)\b/.test(cmd)) return;
		const failed = event.isError || /\b(Error|FAIL|failed|AssertionError|Traceback|not ok)\b/.test(text.slice(-2000));
		recent = [...recent, !!failed].slice(-cfg.window);
	});

	pi.on("before_provider_request", async (event: any) => {
		const p = event.payload as any;
		if (!p || typeof p !== "object" || !Array.isArray(p.messages)) return;
		const planned = cfg.planFiles.some((f) => existsSync(join(process.cwd(), f)));
		let late = false;
		try {
			const c = JSON.parse(readFileSync(join(here, "steer.json"), "utf8"));
			late = c.deadline > c.start && Date.now() / 1000 - c.start >= cfg.planShare * (c.deadline - c.start);
		} catch {}
		const planDone = planned || edited || late;
		let phase = planDone ? "build" : "plan";
		if (planDone && recent.filter(Boolean).length >= cfg.fails) phase = "debug"; // stays until the runs start passing
		let cutoffs = 0, bigs = 0;
		try {
			const st = JSON.parse(readFileSync(join(here, "phase-effort-state.json"), "utf8"));
			cutoffs = Number(st.cutoffs) || 0; bigs = Number(st.bigs) || 0;
		} catch {}
		const at = LEVELS.indexOf((cfg as any)[phase]);
		const effort = at < 0 ? ((cfg as any)[phase] as string) : LEVELS[Math.min(at + cutoffs, LEVELS.length - 1)];
		const base = (cfg as any)[phase + "Cap"] as number;
		const cap = bigs && phase !== "plan" ? Math.min(base * 2 ** bigs, cfg.bigCap) : base;
		const out = { ...p, reasoning_effort: effort };
		const field = "max_completion_tokens" in p ? "max_completion_tokens" : "max_tokens";
		out[field] = cap > base ? cap : Math.min(Number(p[field]) || cap, cap); // a raised cap also lifts Pi's own reply limit
		try { appendFileSync(join(here, "phase-effort.log"), JSON.stringify({ n: ++n, t: Date.now(), phase, effort, cutoffs, bigs, cap: out[field], messages: p.messages.length }) + "\n"); } catch {}
		return out;
	});
}
