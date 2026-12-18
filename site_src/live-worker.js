// Blitz live worker (a module worker): Pyodide (Python in WebAssembly) + pytest + Blitz's own Python modules.
// One request at a time: {id, fn, args} -> {id, ok, result | error}. live.js terminates this
// worker if a call runs past its timeout (an infinite loop in user code) and starts a new one.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const MODULES = ["__init__", "mutator", "security", "smart_mutants", "fixer", "lang", "js_runtime", "runner",
                 "stats", "ai"];

let ready = null;

const progress = (text, extra = {}) => self.postMessage({ progress: text, ...extra });

// Count the bytes Pyodide downloads (wasm, stdlib, pytest wheels) so the page can show a real
// percentage. EXPECTED_BYTES is the measured total of a cold load (decompressed bytes as read).
const EXPECTED_BYTES = 15.05e6;   // measured cold load, Pyodide v314.0.8 + pytest (Dec 18)
let loaded = 0, phase = "Downloading Python", lastSent = 0;
const realFetch = self.fetch.bind(self);
self.fetch = async (input, init) => {
  const res = await realFetch(input, init);
  const url = String((input && (input.url || input.href)) || input || "");
  if (!res.body || !/jsdelivr|pyodide/.test(url)) return res;
  const reader = res.body.getReader();
  const stream = new ReadableStream({
    async pull(controller) {
      const { done, value } = await reader.read();
      if (done) { controller.close(); return; }
      loaded += value.byteLength;
      const now = Date.now();
      if (now - lastSent > 150) {
        lastSent = now;
        const pct = Math.min(99, Math.round((loaded / EXPECTED_BYTES) * 100));
        progress(`${phase}: ${(loaded / 1e6).toFixed(1)} MB (${pct}%)`, { bytes: loaded, pct });
      }
      controller.enqueue(value);
    },
    cancel(reason) { reader.cancel(reason); },
  });
  return new Response(stream, { status: res.status, statusText: res.statusText, headers: res.headers });
};

async function init() {
  progress("Downloading Python (Pyodide, cached after the first visit)…", { pct: 0 });
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");   // module worker
  const py = await loadPyodide({ indexURL: PYODIDE });
  phase = "Downloading pytest";
  progress("Loading pytest…");
  await py.loadPackage(["pytest"]);
  progress("Loading Blitz's engine…");
  py.FS.mkdirTree("/lib/blitzpkg/blitz");
  py.FS.mkdirTree("/work");
  const base = new URL("py/", self.location.href);
  for (const m of MODULES) {
    const text = await (await fetch(new URL(`blitz/${m}.py`, base))).text();
    py.FS.writeFile(`/lib/blitzpkg/blitz/${m}.py`, text);
  }
  py.FS.writeFile("/lib/blitzpkg/blitz_live.py", await (await fetch(new URL("blitz_live.py", base))).text());
  // blitz.ai loads .env files with python-dotenv; there are none in the browser
  py.FS.writeFile("/lib/blitzpkg/dotenv.py",
    "def find_dotenv(*a, **k):\n    return ''\n\ndef load_dotenv(*a, **k):\n    return False\n");
  py.runPython("import sys; sys.path.insert(0, '/lib/blitzpkg'); sys.dont_write_bytecode = True; import blitz_live");
  progress("Python ready ✓", { pct: 100, bytes: loaded, ready: true });
  return py;
}

self.onmessage = async (e) => {
  const { id, fn, args } = e.data;
  try {
    const py = await (ready ||= init());
    if (fn === "init") return self.postMessage({ id, ok: true, result: true });
    const live = py.globals.get("blitz_live");
    const pyArgs = (args || []).map((a) => py.toPy(a));
    const out = live[fn](...pyArgs);
    const result = out && out.toJs ? out.toJs({ dict_converter: Object.fromEntries, create_pyproxies: false }) : out;
    pyArgs.forEach((a) => a && a.destroy && a.destroy());
    if (out && out.destroy) out.destroy();
    self.postMessage({ id, ok: true, result });
  } catch (err) {
    self.postMessage({ id, ok: false, error: String(err && err.message ? err.message : err).slice(-1500) });
  }
};
