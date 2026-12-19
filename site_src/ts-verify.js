/*
 * Blitz TypeScript verifier (a classic Web Worker): the real TypeScript compiler (pinned, from
 * jsDelivr, ~1.5 MB compressed, cached by the browser) transpiles a small real project and its
 * Vitest tests to JavaScript, and ts_verify_harness.js runs them against a minimal Vitest shim.
 * Used by the TypeScript Real bug example (live.html?example=realbug-ts). No AI, no network
 * besides the compiler download.
 *
 * Messages: {id, fn: "ready"|"run", args} -> {id, ok, result|error}.
 *   run: args = [files {path: source}, tests {path: source}] -> {per_file: {path: result}}
 */
/* global ts, BlitzTsHarness */
const TS_URL = "https://cdn.jsdelivr.net/npm/typescript@5.9.3/lib/typescript.js";
let loaded = null;
function load() {
  if (!loaded) {
    importScripts(TS_URL, "ts_verify_harness.js");
    loaded = { version: ts.version };
  }
  return loaded;
}

self.onmessage = async (e) => {
  const { id, fn, args } = e.data;
  try {
    const info = load();
    if (fn === "ready") return self.postMessage({ id, ok: true, result: info });
    if (fn === "run") {
      const [files, tests] = args;
      const per_file = {};
      for (const [path, code] of Object.entries(tests)) {
        const t0 = performance.now();
        per_file[path] = await BlitzTsHarness.runTests(ts, files, path, code);
        per_file[path].ms = Math.round(performance.now() - t0);
      }
      return self.postMessage({ id, ok: true, result: { per_file, typescript: info.version } });
    }
    self.postMessage({ id, ok: false, error: "unknown fn " + fn });
  } catch (err) {
    self.postMessage({ id, ok: false, error: String((err && err.message) || err).slice(-800) });
  }
};
