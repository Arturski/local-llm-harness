import { spawnSync } from "node:child_process";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

export default function (pi: ExtensionAPI) {
	pi.registerTool({
		name: "code_lookup",
		label: "Code lookup",
		description: "Find an exact symbol and references in this project. Returns bounded file:line results, with likely declarations first.",
		parameters: Type.Object({ symbol: Type.String({ minLength: 1, maxLength: 100 }) }),
		async execute(_id, { symbol }, _signal, _update, ctx) {
			if (!/^[\p{L}_$][\p{L}\p{N}_$]*$/u.test(symbol)) throw new Error("Provide one symbol name.");
			const run = spawnSync("rg", ["--no-config", "--json", "--fixed-strings", "--word-regexp",
				"--max-count", "6", "--max-columns", "240", "--max-filesize", "512K", "-g", "!.git",
				"-g", "!node_modules", "-g", "!vendor", "--", symbol, "."],
				{ cwd: ctx.cwd, encoding: "utf8", timeout: 4000, maxBuffer: 256_000 });
			if (run.error) throw new Error("Search exceeded its time or output budget, or rg is unavailable.");
			if (run.status !== 0 && run.status !== 1) throw new Error("rg could not search this project.");
			const hits = [];
			const declaration = new RegExp(
				`\\b(?:def|class|function|const|let|interface|type|struct|enum|fn|func|trait)\\s+${symbol.replaceAll("$", "\\$")}(?![\\w$])`, "u");
			for (const line of run.stdout.split("\n").filter(Boolean)) {
				const event = JSON.parse(line);
				if (event.type !== "match") continue;
				const { path, line_number, lines } = event.data;
				if (typeof path.text !== "string" || typeof lines.text !== "string") continue;
				const code = lines.text.trim().slice(0, 240);
				hits.push({ likelyDefinition: declaration.test(code), text: `${path.text}:${line_number}  ${code}` });
			}
			hits.sort((a, b) => Number(b.likelyDefinition) - Number(a.likelyDefinition));
			const text = hits.slice(0, 16).map(h => (h.likelyDefinition ? "definition? " : "") + h.text).join("\n");
			return { content: [{ type: "text", text: text || "No matches in searchable project files." }],
				details: { returned: Math.min(hits.length, 16), truncated: hits.length > 16 } };
		},
	});
}
