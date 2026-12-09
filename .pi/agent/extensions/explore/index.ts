import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";
import { EXPLORE_ENV_FLAG, EXPLORE_TOOL_NAME, runExploreSubagent } from "./runner.ts";

const exploreSchema = Type.Object({
	task: Type.String({
		description: "Focused read-only exploration question or search goal to investigate in an isolated subagent.",
	}),
	path: Type.Optional(
		Type.String({
			description: "Optional subdirectory to scope the exploration working directory (defaults to current cwd).",
		}),
	),
});

export default function (pi: ExtensionAPI): void {
	if (process.env[EXPLORE_ENV_FLAG] === "1") return;

	pi.registerTool({
		name: EXPLORE_TOOL_NAME,
		label: "explore",
		description: "Read-only subagent for broad discovery in large repos (30+ files / 10+ reads); use find/grep/read/lsp first for small repos or focused tasks.",
		promptSnippet: "Survey large codebases without filling main context",
		promptGuidelines: [
			"Unless asked to use explore, check repo size with find/grep before calling it. Reserve explore for large repos (30+ files) or broad cross-subsystem surveys needing 10+ file reads; use read/grep/find/lsp directly for small repos or tracing a specific bug, symbol, or refactor.",
		],
		parameters: exploreSchema,
		async execute(_toolCallId, params, signal, onUpdate, ctx) {
			const result = await runExploreSubagent({
				baseCwd: ctx.cwd,
				subPath: params.path,
				task: params.task,
				currentModel: ctx.model,
				availableModels: ctx.modelRegistry.getAvailable(),
				signal,
				onProgress: (toolCalls, toolName, modelLabel) => {
					onUpdate?.({
						content: [
							{
								type: "text",
								text: `Exploring (${toolCalls} tool call${toolCalls === 1 ? "" : "s"}: ${toolName})...`,
							},
						],
						details: { model: modelLabel, toolCalls },
					});
				},
			});

			return {
				isError: result.isError,
				content: [{ type: "text", text: result.text }],
				details: result.details,
			};
		},
	});
}
