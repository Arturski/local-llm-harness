// small-writes - stops one write from being bigger than the model can afford.
//
// Why: with a 32k context a local model that writes a 600-line file in one call, then writes it again to change it,
// fills its context with copies of the file and its next reply is cut off mid-call. Measured on a multi-file build:
// three whole-file writes of one 25 KB module ended the run after 10 minutes. This blocks a write that is too long
// and a rewrite of a file that already has real content, and says what to do instead (modules, edit). A shell command
// that deletes or overwrites such a file (rm, cat > file) is refused the same way; appending with >> is allowed.
//
// SMALL_WRITES_LINES changes the cap (default 300 lines); SMALL_WRITES_REWRITE the size from which an existing file
// must be changed with edit (default 120 lines).
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const MAX = Number(process.env.SMALL_WRITES_LINES) || 300;
const REWRITE = Number(process.env.SMALL_WRITES_REWRITE) || 120;
const lines = (s: string) => (s ? s.split("\n").length : 0);

// The file (of REWRITE lines or more) that a shell command would delete or overwrite, if any.
export function bigFileLost(cmd: string, cwd = process.cwd()): { path: string; n: number } | null {
	const names: string[] = [];
	for (const m of cmd.matchAll(/(?:^|[;&|\n]\s*)rm\s+((?:-\w+\s+)*)([^;&|\n<>]+)/g)) names.push(...m[2].trim().split(/\s+/));
	for (const m of cmd.matchAll(/(?:^|[^>&\d])>\s*([\w./-]+)/g)) names.push(m[1]);
	for (const name of names) {
		if (!/\.(js|mjs|ts|py|html|css|go|rs|java|c|cpp|rb|php|sh|json|md)$/.test(name)) continue;
		try {
			const full = resolve(cwd, name.replace(/^["']|["']$/g, ""));
			if (!existsSync(full)) continue;
			const n = lines(readFileSync(full, "utf8"));
			if (n >= REWRITE) return { path: name, n };
		} catch {}
	}
	return null;
}

export default function (pi: ExtensionAPI) {
	pi.on("tool_call", async (event) => {
		if (event.toolName === "bash") {
			// The same rule for the shell: a model that is refused a rewrite deletes the file, or overwrites it with
			// `cat > file`, and starts the module again from nothing (seen twice in one 90-minute run).
			const hit = bigFileLost(String((event.input as any).command ?? ""));
			if (hit)
				return {
					block: true,
					reason: `Not run: this would throw away ${hit.path} (${hit.n} lines of work). Change it with edit, one part at a time. If a part is wrong, replace that part only.`,
				};
			return;
		}
		if (event.toolName !== "write") return;
		const input = event.input as any;
		const content = String(input.content ?? "");
		const path = String(input.path ?? input.file_path ?? "");
		const n = lines(content);
		if (n > MAX)
			return {
				block: true,
				reason: `Not written: ${path} would be ${n} lines, and one write holds at most ${MAX}. Split the code into modules of under ${MAX} lines each, one write per module, each tested before the next.`,
			};
		let old = 0;
		try {
			const full = resolve(process.cwd(), path);
			if (existsSync(full)) old = lines(readFileSync(full, "utf8"));
		} catch {}
		if (old >= REWRITE && n >= REWRITE)
			return {
				block: true,
				reason: `Not written: ${path} already exists (${old} lines). Change it with edit, one part at a time, instead of writing the whole file again. To restructure it, move parts into new, smaller files.`,
			};
	});
}
