// Pure logic (no `vscode` import), unit-tested with plain Node: parsing `blitz check --json`
// output and turning missed mutants into per-file diagnostics.

export interface Missed {
  id: number;
  file: string;
  line: number;
  before: string;
  after: string;
  why?: string | null;
  smart?: boolean | null;
}

export interface CheckResult {
  score: number;
  caught: number;
  missed: number;
  total: number;
  missed_mutants: Missed[];
}

export interface DiagnosticSpec {
  line: number; // 0-based
  startChar: number;
  endChar: number;
  message: string;
  mutantId: number;
}

/** The JSON object printed by `blitz check --json` (other output may surround it). */
export function parseCheckOutput(stdout: string): CheckResult | null {
  const lines = stdout.split(/\r?\n/).filter((l) => l.trim().startsWith("{"));
  for (let i = lines.length - 1; i >= 0; i--) {
    try {
      const data = JSON.parse(lines[i]);
      if (data && typeof data.score === "number" && Array.isArray(data.missed_mutants)) return data as CheckResult;
    } catch {
      /* not the result line */
    }
  }
  return null;
}

/** A one-line, human message for a missed mutant. */
export function messageFor(m: Missed): string {
  const msg = `Your tests still pass if this line reads \`${m.after.trim()}\` (instead of \`${m.before.trim()}\`).`;
  return m.why ? `${msg} ${m.smart ? "🧠 " : ""}${m.why}` : msg;
}

/** Group missed mutants by file and compute the highlighted range (the changed text). */
export function diagnosticsByFile(result: CheckResult): Map<string, DiagnosticSpec[]> {
  const out = new Map<string, DiagnosticSpec[]>();
  for (const m of result.missed_mutants) {
    const before = m.before ?? "";
    const after = m.after ?? "";
    let start = 0;
    while (start < before.length && start < after.length && before[start] === after[start]) start++;
    let endB = before.length, endA = after.length;
    while (endB > start && endA > start && before[endB - 1] === after[endA - 1]) { endB--; endA--; }
    // widen to whole tokens (`>` rather than the gap after it, `15` rather than `5`)
    const tok = /[A-Za-z0-9_<>=!&|+\-*/%.]/;
    while (start > 0 && tok.test(before[start - 1])) start--;
    while (endB < before.length && tok.test(before[endB])) endB++;
    const indent = before.length - before.trimStart().length;
    const startChar = Math.max(start, indent);
    const endChar = Math.max(endB, startChar + 1);
    const list = out.get(m.file) ?? [];
    list.push({ line: Math.max(0, m.line - 1), startChar, endChar, message: messageFor(m), mutantId: m.id });
    out.set(m.file, list);
  }
  return out;
}

export function statusText(result: CheckResult | null, scope: "file" | "changes"): string {
  if (!result) return "$(beaker) Blitz";
  return `$(beaker) Blitz ${result.score}%`;
}

export function statusTooltip(result: CheckResult | null, scope: "file" | "changes"): string {
  if (!result) return "Blitz: click to check this file";
  const where = scope === "changes" ? "on your changed lines" : "in this file";
  return `Blitz: your tests catch ${result.caught}/${result.total} planted bugs ${where} (${result.missed} missed). Click to re-check this file.`;
}

/** argv for `blitz check` / `blitz fix`. */
export function checkArgs(root: string, opts: { relFile?: string; diff?: boolean; sandbox?: string }): string[] {
  const args = ["check", root, "--json"];
  if (opts.diff) args.push("--diff", "HEAD");
  if (opts.relFile) args.push("--include", opts.relFile);
  if (opts.sandbox && opts.sandbox !== "off") args.push("--sandbox", opts.sandbox);
  return args;
}

export function fixArgs(root: string, relFile: string, line: number, swarm: number, jsonPath: string, sandbox?: string): string[] {
  const args = ["fix", root, "--include", relFile, "--line", `${relFile}:${line}`, "--swarm", String(swarm),
    "--yes", "-q", "--json", jsonPath];
  if (sandbox && sandbox !== "off") args.push("--sandbox", sandbox);
  return args;
}

/** From `blitz fix --json` output: written test files and how many tests were verified. */
export function fixSummary(json: any): { files: string[]; verified: number; scoreBefore?: number; scoreAfter?: number } {
  const fix = json && json.fix;
  if (!fix) return { files: [], verified: 0 };
  const verified = (fix.results || []).filter((r: any) => r.verified).length;
  return { files: Object.keys(fix.new_test_files || {}), verified, scoreBefore: fix.score_before, scoreAfter: fix.score_after };
}
