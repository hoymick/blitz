// Blitz for VS Code: missed mutants as diagnostics, a CodeLens that writes the verified test,
// and the mutation score in the status bar. All the work is done by the `blitz` CLI.
import * as cp from "child_process";
import * as fs from "fs";
import * as os from "os";
import * as path from "path";
import * as vscode from "vscode";
import { CheckResult, checkArgs, diagnosticsByFile, fixArgs, fixSummary, parseCheckOutput, statusText, statusTooltip } from "./core";

const LANGS = new Set(["python", "typescript", "javascript", "typescriptreact", "javascriptreact"]);
let diagnostics: vscode.DiagnosticCollection;
let status: vscode.StatusBarItem;
let output: vscode.OutputChannel;
const timers = new Map<string, NodeJS.Timeout>();
const lensEmitter = new vscode.EventEmitter<void>();

function cfg() {
  const c = vscode.workspace.getConfiguration("blitz");
  return {
    command: c.get<string>("command", "blitz"),
    checkOnSave: c.get<boolean>("checkOnSave", true),
    debounceMs: c.get<number>("debounceMs", 1500),
    swarm: c.get<number>("swarm", 3),
    sandbox: c.get<string>("sandbox", "off"),
  };
}

function runBlitz(args: string[], cwd: string): Promise<{ code: number; stdout: string; stderr: string }> {
  return new Promise((resolve) => {
    output.appendLine(`$ ${cfg().command} ${args.join(" ")}`);
    cp.execFile(cfg().command, args, { cwd, maxBuffer: 64 * 1024 * 1024, env: { ...process.env, NO_COLOR: "1" } },
      (err, stdout, stderr) => {
        const code = err ? (typeof (err as any).code === "number" ? (err as any).code : 127) : 0;
        if (stderr) output.appendLine(stderr.trim());
        resolve({ code, stdout: stdout || "", stderr: stderr || "" });
      });
  });
}

function rootFor(uri: vscode.Uri): string | undefined {
  return vscode.workspace.getWorkspaceFolder(uri)?.uri.fsPath;
}

function apply(root: string, result: CheckResult, clearFiles: string[] | "all") {
  if (clearFiles === "all") diagnostics.clear();
  else for (const f of clearFiles) diagnostics.delete(vscode.Uri.file(path.join(root, f)));
  for (const [rel, specs] of diagnosticsByFile(result)) {
    const uri = vscode.Uri.file(path.join(root, rel));
    diagnostics.set(uri, specs.map((s) => {
      const d = new vscode.Diagnostic(new vscode.Range(s.line, s.startChar, s.line, s.endChar), s.message,
        vscode.DiagnosticSeverity.Warning);
      d.source = "Blitz";
      d.code = `mutant #${s.mutantId}`;
      return d;
    }));
  }
  lensEmitter.fire();
}

async function check(uri: vscode.Uri, scope: "file" | "changes") {
  const root = rootFor(uri);
  if (!root) return;
  const rel = path.relative(root, uri.fsPath).split(path.sep).join("/");
  status.text = "$(sync~spin) Blitz…";
  const res = await runBlitz(checkArgs(root, { relFile: scope === "file" ? rel : undefined, diff: scope === "changes",
    sandbox: cfg().sandbox }), root);
  const result = parseCheckOutput(res.stdout);
  if (!result) {
    const msg = (res.stdout + res.stderr).trim().split(/\r?\n/).pop() || "no output";
    if (/No source files to mutate|No mutants could be generated/.test(res.stdout + res.stderr)) {
      if (scope === "changes") diagnostics.clear(); else diagnostics.delete(uri);
      status.text = "$(beaker) Blitz: nothing to check";
      status.tooltip = scope === "changes" ? "No changed Python/JS/TS lines vs HEAD." : msg;
    } else {
      status.text = "$(warning) Blitz";
      status.tooltip = `Blitz couldn't check: ${msg}`;
      output.appendLine(res.stdout);
    }
    lensEmitter.fire();
    return;
  }
  apply(root, result, scope === "changes" ? "all" : [rel]);
  status.text = statusText(result, scope);
  status.tooltip = statusTooltip(result, scope);
}

async function writeTest(uri: vscode.Uri, line: number) {
  const root = rootFor(uri);
  if (!root) return;
  const rel = path.relative(root, uri.fsPath).split(path.sep).join("/");
  const jsonPath = path.join(os.tmpdir(), `blitz-fix-${Date.now()}.json`);
  await vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, cancellable: false,
    title: `Blitz: writing and verifying a test for line ${line}…` }, async () => {
    const res = await runBlitz(fixArgs(root, rel, line, cfg().swarm, jsonPath, cfg().sandbox), root);
    let summary = { files: [] as string[], verified: 0 } as ReturnType<typeof fixSummary>;
    try { summary = fixSummary(JSON.parse(fs.readFileSync(jsonPath, "utf8"))); } catch { /* no json */ }
    fs.rmSync(jsonPath, { force: true });
    if (res.code !== 0 && res.code !== 1) {
      vscode.window.showErrorMessage(`Blitz fix failed: ${(res.stdout + res.stderr).trim().split(/\r?\n/).pop()}`);
      return;
    }
    if (/FIREWORKS_API_KEY/.test(res.stdout + res.stderr)) {
      vscode.window.showErrorMessage("Blitz needs FIREWORKS_API_KEY to write tests: set it in your environment, " +
        "in the project's .env, or in ~/.blitz/.env.");
      return;
    }
    if (!summary.verified || !summary.files.length) {
      vscode.window.showWarningMessage("Blitz couldn't verify a test for this line (it may be an equivalent mutant).");
      return;
    }
    const target = vscode.Uri.file(path.join(root, summary.files[0]));
    const doc = await vscode.workspace.openTextDocument(target);
    const editor = await vscode.window.showTextDocument(doc, { viewColumn: vscode.ViewColumn.Beside, preview: false });
    const end = doc.lineAt(doc.lineCount - 1).range.end;
    editor.revealRange(new vscode.Range(end, end), vscode.TextEditorRevealType.InCenter);
    vscode.window.showInformationMessage(`Blitz wrote ${summary.verified} verified test(s) to ${summary.files[0]}` +
      (summary.scoreBefore != null ? ` (score ${summary.scoreBefore}% → ${summary.scoreAfter}%).` : "."));
  });
  await check(uri, "file");
}

class LensProvider implements vscode.CodeLensProvider {
  onDidChangeCodeLenses = lensEmitter.event;
  provideCodeLenses(doc: vscode.TextDocument): vscode.CodeLens[] {
    const seen = new Set<number>();
    const lenses: vscode.CodeLens[] = [];
    for (const d of diagnostics.get(doc.uri) || []) {
      const line = d.range.start.line;
      if (seen.has(line)) continue;
      seen.add(line);
      const n = (diagnostics.get(doc.uri) || []).filter((x) => x.range.start.line === line).length;
      lenses.push(new vscode.CodeLens(new vscode.Range(line, 0, line, 0), {
        title: `⚡ Write the missing test${n > 1 ? ` (${n} bugs on this line)` : ""}`,
        command: "blitz.writeTest", arguments: [doc.uri, line + 1],
      }));
    }
    return lenses;
  }
}

export function activate(context: vscode.ExtensionContext) {
  diagnostics = vscode.languages.createDiagnosticCollection("blitz");
  output = vscode.window.createOutputChannel("Blitz");
  status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  status.text = "$(beaker) Blitz";
  status.tooltip = "Blitz: click to check this file";
  status.command = "blitz.checkFile";
  status.show();

  context.subscriptions.push(
    diagnostics, output, status,
    vscode.commands.registerCommand("blitz.checkFile", async (uri?: vscode.Uri) => {
      const target = uri || vscode.window.activeTextEditor?.document.uri;
      if (target) await check(target, "file");
    }),
    vscode.commands.registerCommand("blitz.checkChanges", async () => {
      const target = vscode.window.activeTextEditor?.document.uri || vscode.workspace.workspaceFolders?.[0]?.uri;
      if (target) await check(target, "changes");
    }),
    vscode.commands.registerCommand("blitz.writeTest", (uri: vscode.Uri, line: number) => writeTest(uri, line)),
    vscode.commands.registerCommand("blitz.clear", () => { diagnostics.clear(); lensEmitter.fire(); }),
    vscode.languages.registerCodeLensProvider([...LANGS].map((language) => ({ language, scheme: "file" })), new LensProvider()),
    vscode.workspace.onDidSaveTextDocument((doc) => {
      if (!cfg().checkOnSave || !LANGS.has(doc.languageId)) return;
      const root = rootFor(doc.uri);
      if (!root) return;
      clearTimeout(timers.get(root));
      timers.set(root, setTimeout(() => check(doc.uri, "changes"), cfg().debounceMs));
    }),
  );
  return { check, diagnostics: () => diagnostics };  // for the integration test
}

export function deactivate() {
  for (const t of timers.values()) clearTimeout(t);
}
