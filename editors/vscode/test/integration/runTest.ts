// Downloads VS Code (cached in .vscode-test/) and runs suite.ts inside it.
import * as path from "path";
import { runTests } from "@vscode/test-electron";

async function main() {
  const workspace = process.argv[2];
  await runTests({
    extensionDevelopmentPath: path.resolve(__dirname, "../../.."),
    extensionTestsPath: path.resolve(__dirname, "suite.js"),
    launchArgs: [workspace, "--disable-extensions", "--skip-welcome", "--skip-release-notes", "--disable-workspace-trust"],
    extensionTestsEnv: { BLITZ_CMD: process.env.BLITZ_CMD!, BLITZ_REPORT: process.env.BLITZ_REPORT!,
                         BLITZ_WRITE_TEST: process.env.BLITZ_WRITE_TEST || "0",
                         ...(process.env.BLITZ_ENV_FILE ? { BLITZ_ENV_FILE: process.env.BLITZ_ENV_FILE } : {}) },
  });
}
main().catch((err) => { console.error(err); process.exit(1); });
