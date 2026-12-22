import { delimiter, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const bin = fileURLToPath(new URL("../../bin", import.meta.url));
const direct = new Set(["doctor", "version"]);
const modes = [
	"run", "status", "next", "continue", "review", "improve", "investigate", "retrospective", "init", ...direct,
];

export default function (pi: ExtensionAPI) {
	// Shell commands and subagents inherit this, so skills can call `factory` by name.
	const path = (process.env.PATH ?? "").split(delimiter).filter((entry) => entry !== bin);
	process.env.PATH = [bin, ...path].join(delimiter);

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
