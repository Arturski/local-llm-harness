// check_page - lets the model open a web page it has built and see what a person would see:
// script errors, files that failed to load, what is on screen, whether it reacts to keys, and a screenshot.
// It runs the `pagecheck` command (client/pagecheck); without that command on the PATH the tool is not offered.
// Set PAGECHECK_IMAGE=0 to keep the screenshot out of the conversation (the text report still names the file).
import { execFile } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, join, resolve } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

function findPagecheck(): string | undefined {
	const dirs = (process.env.PATH ?? "").split(delimiter).concat(join(process.env.HOME ?? "", ".local", "bin"));
	return [process.env.PAGECHECK, ...dirs.map((d) => join(d, "pagecheck"))].find((p) => p && existsSync(p));
}

export default function (pi: ExtensionAPI) {
	const bin = findPagecheck();
	if (!bin) return;

	pi.registerTool({
		name: "check_page",
		label: "Check page",
		description:
			"Open a web page in a headless browser and report what a person would see: script errors, files that failed to load, " +
			"the canvases and text on screen, whether the picture moves, and whether it reacts to keys. Returns a screenshot. " +
			"Give an .html file (it is served from the current folder by a temporary local web server) or an http(s) URL.",
		promptSnippet: "Open a web page in a headless browser: script errors, missing files, what is on screen, a screenshot",
		promptGuidelines: [
			"After creating or changing a web page, run check_page on it and fix every problem it reports before telling the user the page works.",
			"For a game or anything interactive, pass check_page the keys the page uses (for example keys \"w:3 ArrowUp:2\") and confirm the screen changes.",
		],
		parameters: Type.Object({
			path: Type.String({ description: "The .html file or http(s) URL to open" }),
			keys: Type.Optional(
				Type.String({
					description:
						'Keys to hold after the page loads, as name:seconds groups run one after another, e.g. "w:3 ArrowUp:2". ' +
						"Join names with + to hold them together (Shift+w:2). Names: letters, digits, ArrowUp/Down/Left/Right, Space, Shift, Control, Enter, Escape.",
				}),
			),
			click: Type.Optional(Type.Boolean({ description: "Click the middle of the page before the keys (for pages that start on a click)" })),
			wait: Type.Optional(Type.Number({ description: "Seconds to wait after the page loads before looking (default 2)" })),
		}),

		async execute(_toolCallId, params, signal, _onUpdate, ctx) {
			const target = params.path.replace(/^@/, "");
			const shot = join(mkdtempSync(join(tmpdir(), "check-page-")), "screenshot.jpg");
			const args = [/^(https?|file):\/\//i.test(target) ? target : resolve(ctx.cwd, target), "--shot", shot];
			if (params.keys) args.push("--keys", params.keys);
			if (params.click) args.push("--click");
			if (typeof params.wait === "number") args.push("--wait", String(params.wait));

			const { code, out, err } = await new Promise<{ code: number; out: string; err: string }>((done) => {
				execFile(bin, args, { cwd: ctx.cwd, timeout: 120_000, maxBuffer: 4_000_000, signal }, (error, stdout, stderr) =>
					done({ code: error ? (typeof (error as any).code === "number" ? (error as any).code : 2) : 0, out: String(stdout), err: String(stderr) }),
				);
			});
			if (code === 2 || !out.trim()) throw new Error((err || out || "pagecheck failed").trim());

			const content: any[] = [{ type: "text", text: out.trim() }];
			const wantsImage = process.env.PAGECHECK_IMAGE !== "0" && (ctx.model?.input ?? []).includes("image");
			if (wantsImage && existsSync(shot)) content.push({ type: "image", data: readFileSync(shot).toString("base64"), mimeType: "image/jpeg" });
			return { content, details: { screenshot: shot, clean: code === 0 }, isError: false };
		},
	});
}
