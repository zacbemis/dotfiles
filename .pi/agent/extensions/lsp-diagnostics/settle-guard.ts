import { resolve } from "node:path";
import { LSP_DIAGNOSTICS_DISABLE_ENV, type LspCheckResult } from "./manager.ts";

export const LSP_SETTLE_GUARD_DISABLE_ENV = "PI_LSP_SETTLE_GUARD";
export const LSP_SETTLE_CONTINUATION_TYPE = "lsp-settle-guard";

function normalizePath(cwd: string, rawPath: string): string {
	const cleaned = rawPath.startsWith("@") ? rawPath.slice(1) : rawPath;
	return resolve(cwd, cleaned);
}

export function createLspSettleGuard() {
	const unresolvedFiles = new Set<string>();
	let nudgedThisTurn = false;

	return {
		resetTurn(): void {
			unresolvedFiles.clear();
			nudgedThisTurn = false;
		},

		get unresolvedCount(): number {
			return unresolvedFiles.size;
		},

		recordCheckResult(
			cwd: string,
			deletedPaths: readonly string[],
			result: LspCheckResult,
		): void {
			for (const raw of deletedPaths) {
				unresolvedFiles.delete(normalizePath(cwd, raw));
			}
			for (const [abs, check] of result.byFile) {
				if (!check.ok) continue;
				if (check.items.length > 0) {
					unresolvedFiles.add(abs);
				} else {
					unresolvedFiles.delete(abs);
				}
			}
		},

		async buildSettleNudge(
			cwd: string,
			recheckFiles: (workspaceCwd: string, paths: readonly string[]) => Promise<LspCheckResult>,
		): Promise<string | undefined> {
			if (process.env[LSP_DIAGNOSTICS_DISABLE_ENV] === "0") return undefined;
			if (process.env[LSP_SETTLE_GUARD_DISABLE_ENV] === "0") return undefined;
			if (nudgedThisTurn || unresolvedFiles.size === 0) return undefined;

			const candidates = [...unresolvedFiles];
			let fresh: LspCheckResult;
			try {
				fresh = await recheckFiles(cwd, candidates);
			} catch {
				return undefined;
			}

			for (const absPath of candidates) {
				const check = fresh.byFile.get(absPath);
				if (check?.ok && check.items.length === 0) {
					unresolvedFiles.delete(absPath);
				}
			}

			if (unresolvedFiles.size === 0 || !fresh.block) {
				return undefined;
			}

			nudgedThisTurn = true;
			return `Before finishing, resolve the remaining LSP error(s) in files edited during this turn:\n\n${fresh.block}`;
		},
	};
}
