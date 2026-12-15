// Runs INSIDE a real VS Code (via @vscode/test-electron). Drives the extension like a user.
import * as assert from "assert";
import * as fs from "fs";
import * as path from "path";
import * as vscode from "vscode";

async function waitFor<T>(fn: () => T | undefined, ms: number, what: string): Promise<T> {
  const t0 = Date.now();
  while (Date.now() - t0 < ms) {
    const v = fn();
    if (v) return v;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`timed out waiting for ${what}`);
}

export async function run(): Promise<void> {
  const report: any = { steps: [] };
  const root = vscode.workspace.workspaceFolders![0].uri.fsPath;
  const file = vscode.Uri.file(path.join(root, "src", "fees.ts"));
  await vscode.workspace.getConfiguration("blitz").update("command", process.env.BLITZ_CMD, vscode.ConfigurationTarget.Workspace);
  await vscode.workspace.getConfiguration("blitz").update("checkOnSave", false, vscode.ConfigurationTarget.Workspace);
  const ext = vscode.extensions.all.find((e) => e.packageJSON.name === "blitz-mutation-testing")!;
  await ext.activate();
  const doc = await vscode.workspace.openTextDocument(file);
  await vscode.window.showTextDocument(doc);

  let t0 = Date.now();
  await vscode.commands.executeCommand("blitz.checkFile", file);
  const diags = await waitFor(() => { const d = vscode.languages.getDiagnostics(file).filter((x) => x.source === "Blitz"); return d.length ? d : undefined; }, 120000, "diagnostics");
  report.steps.push({ step: "Blitz: Check this file", ms: Date.now() - t0, diagnostics: diags.map((d) => ({
    line: d.range.start.line + 1, range: [d.range.start.character, d.range.end.character], message: d.message, code: d.code })) });
  assert.ok(diags.length >= 5, `expected missed mutants, got ${diags.length}`);

  const lenses = (await vscode.commands.executeCommand<vscode.CodeLens[]>("vscode.executeCodeLensProvider", file)) || [];
  const blitzLenses = lenses.filter((l) => l.command && l.command.command === "blitz.writeTest");
  report.steps.push({ step: "CodeLens", lenses: blitzLenses.map((l) => ({ line: l.range.start.line + 1, title: l.command!.title })) });
  assert.ok(blitzLenses.length >= 1);

  if (process.env.BLITZ_WRITE_TEST === "1") {
    const lens = blitzLenses.find((l) => l.range.start.line === 3) || blitzLenses[0];   // `if (weightKg > 20) fee += 15;`
    t0 = Date.now();
    await vscode.commands.executeCommand(lens.command!.command, ...(lens.command!.arguments || []));
    const testFile = path.join(root, "test", "blitz_fees.test.ts");
    await waitFor(() => fs.existsSync(testFile) || undefined, 300000, "the written test file");
    const after = vscode.languages.getDiagnostics(file).filter((x) => x.source === "Blitz");
    report.steps.push({ step: lens.command!.title, line: lens.range.start.line + 1, ms: Date.now() - t0,
      written: "test/blitz_fees.test.ts", test_file: fs.readFileSync(testFile, "utf8"),
      diagnostics_after: after.length, open_editors: vscode.window.visibleTextEditors.map((e) => path.relative(root, e.document.uri.fsPath)) });
    assert.ok(after.length < diags.length, "fixed line should lose its squiggles");
  }
  fs.writeFileSync(process.env.BLITZ_REPORT!, JSON.stringify(report, null, 1));
}
