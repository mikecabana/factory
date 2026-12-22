import { type ChildProcess, spawn } from "node:child_process";
import { delimiter, join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const bin = fileURLToPath(new URL("../../bin", import.meta.url));
const direct = new Set(["doctor", "version"]);
const modes = [
	"run", "status", "next", "continue", "review", "improve", "investigate", "retrospective", "init", "dashboard", ...direct,
];

export default function (pi: ExtensionAPI) {
	// Shell commands and subagents inherit this, so skills can call `factory` by name.
	const path = (process.env.PATH ?? "").split(delimiter).filter((entry) => entry !== bin);
	process.env.PATH = [bin, ...path].join(delimiter);

	let dashboard: { process: ChildProcess; url: Promise<string> } | undefined;

	function openDashboard(cwd: string) {
		if (dashboard) return dashboard.url;
		const child = spawn(join(bin, "factory"), ["dashboard"], { cwd, stdio: ["ignore", "pipe", "pipe"] });
		const url = new Promise<string>((resolve, reject) => {
			let errors = "";
			child.stderr.on("data", (chunk) => (errors += chunk));
			createInterface({ input: child.stdout }).once("line", (line) => resolve(JSON.parse(line).url));
			child.once("error", reject);
			child.once("close", () => {
				if (dashboard?.process === child) dashboard = undefined;
				reject(new Error(errors.trim() || "The dashboard stopped."));
			});
		});
		dashboard = { process: child, url };
		return url;
	}

	pi.on("session_shutdown", () => {
		dashboard?.process.kill();
		dashboard = undefined;
	});

	let onStart: (() => void) | undefined;
	pi.on("agent_start", () => onStart?.());

	pi.registerCommand("factory", {
		description: "Run the software factory: " + modes.join(", "),
		getArgumentCompletions: (prefix) => {
			const items = modes.filter((mode) => mode.startsWith(prefix)).map((mode) => ({ value: mode, label: mode }));
			return items.length ? items : null;
		},
		handler: async (args, ctx) => {
			const request = args.trim() || "run";
			if (direct.has(request)) {
				const result = await pi.exec(join(bin, "factory"), [request], { cwd: ctx.cwd, timeout: 60_000 });
				const message = (result.stdout || result.stderr).trim();
				if (ctx.hasUI) ctx.ui.notify(message, result.code ? "error" : "info");
				else console.log(message);
				return;
			}
			if (request === "dashboard") {
				if (!ctx.hasUI) return console.log("Run `factory dashboard` instead: this session ends right away.");
				try {
					ctx.ui.notify(`Factory dashboard: ${await openDashboard(ctx.cwd)}\nIt closes with this session.`, "info");
				} catch (error) {
					ctx.ui.notify(String(error instanceof Error ? error.message : error), "error");
				}
				return;
			}
			const started = new Promise<void>((resolve) => {
				onStart = resolve;
			});
			pi.sendUserMessage(
				`Run \`factory guide\` and follow that operating contract. Factory request: ${request}`,
				ctx.isIdle() ? undefined : { deliverAs: "followUp" },
			);
			// Print and JSON modes exit when the handler returns, so stay until the turn is done.
			if (!ctx.hasUI) {
				await started;
				await ctx.waitForIdle();
			}
		},
	});
}
