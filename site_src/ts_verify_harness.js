/*
 * Run a small real TypeScript project's Vitest tests in the browser (the TypeScript Real bug
 * example): each .ts file is transpiled to CommonJS with the real TypeScript compiler
 * (ts.transpileModule — types stripped, no type checking), loaded by a tiny module loader
 * (relative imports, ".ts" / "/index.ts" resolution, circular imports via a module cache), and
 * the test file runs against a minimal Vitest shim: describe / it / test (+ .skip / .only),
 * beforeEach / afterEach, and expect(...) with the matchers listed in MATCHERS (+ .not).
 *
 * A failed expect(...) throws AssertionError, so the strict rule (a catch = an ASSERTION
 * failure on the buggy code) can tell it apart from a crash (any other exception).
 *
 * Shared by site_src/ts-verify.js (browser worker) and tests/js/ts_verify.test.mjs (node), so
 * the tested code is the shipped code. UMD: a global BlitzTsHarness, or module.exports.
 */
(function (root) {
  "use strict";

  class AssertionError extends Error {
    constructor(message) { super(message); this.name = "AssertionError"; }
  }

  const fmt = (v) => {
    if (typeof v === "string") return JSON.stringify(v);
    if (typeof v === "function") return `[Function ${v.name || "anonymous"}]`;
    try {
      const s = JSON.stringify(v, (_k, x) => (typeof x === "function" ? `[Function ${x.name || "anonymous"}]` : x));
      return s === undefined ? String(v) : s;
    } catch (_) { return String(v); }
  };

  // deep equality (toEqual: undefined properties ignored; toStrictEqual: also prototypes + undefined keys)
  function equals(a, b, strict) {
    if (Object.is(a, b)) return true;
    if (typeof a !== "object" || typeof b !== "object" || a === null || b === null) return false;
    if (Array.isArray(a) !== Array.isArray(b)) return false;
    if (strict && Object.getPrototypeOf(a) !== Object.getPrototypeOf(b)) return false;
    if (a instanceof Date && b instanceof Date) return a.getTime() === b.getTime();
    const keys = (o) => Object.keys(o).filter((k) => strict || o[k] !== undefined);
    const ka = keys(a), kb = keys(b);
    if (ka.length !== kb.length) return false;
    return ka.every((k) => Object.prototype.hasOwnProperty.call(b, k) && equals(a[k], b[k], strict));
  }
  // toMatchObject: every property of `expected` is in `actual` (recursively); arrays match element-wise
  function matches(actual, expected) {
    if (Object.is(actual, expected)) return true;
    if (typeof expected !== "object" || expected === null) return equals(actual, expected, false);
    if (typeof actual !== "object" || actual === null) return false;
    if (Array.isArray(expected)) {
      return Array.isArray(actual) && actual.length === expected.length && expected.every((e, i) => matches(actual[i], e));
    }
    return Object.keys(expected).every((k) => k in actual && matches(actual[k], expected[k]));
  }

  const MATCHERS = {
    toBe: (a, e) => [Object.is(a, e), `expected ${fmt(a)} to be ${fmt(e)}`],
    toEqual: (a, e) => [equals(a, e, false), `expected ${fmt(a)} to deeply equal ${fmt(e)}`],
    toStrictEqual: (a, e) => [equals(a, e, true), `expected ${fmt(a)} to strictly equal ${fmt(e)}`],
    toMatchObject: (a, e) => [matches(a, e), `expected ${fmt(a)} to match object ${fmt(e)}`],
    toBeTruthy: (a) => [!!a, `expected ${fmt(a)} to be truthy`],
    toBeFalsy: (a) => [!a, `expected ${fmt(a)} to be falsy`],
    toBeNull: (a) => [a === null, `expected ${fmt(a)} to be null`],
    toBeUndefined: (a) => [a === undefined, `expected ${fmt(a)} to be undefined`],
    toBeDefined: (a) => [a !== undefined, `expected ${fmt(a)} to be defined`],
    toContain: (a, e) => [a != null && typeof a.includes === "function" && a.includes(e), `expected ${fmt(a)} to contain ${fmt(e)}`],
    toHaveLength: (a, n) => [a != null && a.length === n, `expected ${fmt(a)} to have length ${n}`],
    toHaveProperty: (a, k) => [a != null && k in Object(a), `expected ${fmt(a)} to have property ${fmt(k)}`],
    toBeInstanceOf: (a, C) => [a instanceof C, `expected ${fmt(a)} to be an instance of ${C && C.name}`],
    toBeGreaterThan: (a, n) => [a > n, `expected ${fmt(a)} to be greater than ${n}`],
    toBeLessThan: (a, n) => [a < n, `expected ${fmt(a)} to be less than ${n}`],
    toThrow: (fn, msg) => {
      let threw = false, err = null;
      try { fn(); } catch (e) { threw = true; err = e; }
      const ok = threw && (msg == null || (msg instanceof RegExp ? msg.test(String(err && err.message)) : String(err && err.message).includes(msg)));
      return [ok, `expected function to throw${msg != null ? " " + fmt(String(msg)) : ""}`];
    },
  };

  function makeExpect() {
    return function expect(actual) {
      const build = (negate) => {
        const api = {};
        for (const [name, m] of Object.entries(MATCHERS)) {
          api[name] = (...args) => {
            const [ok, msg] = m(actual, ...args);
            if (ok === negate) throw new AssertionError((negate ? msg.replace(" to ", " not to ") : msg));
          };
        }
        return api;
      };
      const api = build(false);
      api.not = build(true);
      return api;
    };
  }

  function makeVitest(registry) {
    const prefix = [];
    const add = (name, fn, mode) => registry.tests.push({ name: [...prefix, name].join(" > "), fn, mode });
    const describe = (name, fn) => { prefix.push(name); try { fn(); } finally { prefix.pop(); } };
    describe.skip = () => {};
    describe.only = describe;
    const test = (name, fn) => add(name, fn, "run");
    test.skip = (name, fn) => add(name, fn, "skip");
    test.only = (name, fn) => add(name, fn, "only");
    test.todo = () => {};
    return {
      describe, test, it: test, expect: makeExpect(),
      beforeEach: (fn) => registry.before.push(fn), afterEach: (fn) => registry.after.push(fn),
      beforeAll: (fn) => registry.beforeAll.push(fn), afterAll: () => {},
    };
  }

  function dirname(p) { const i = p.lastIndexOf("/"); return i === -1 ? "" : p.slice(0, i); }
  function join(dir, rel) {
    const out = dir ? dir.split("/") : [];
    for (const part of rel.split("/")) {
      if (part === "" || part === ".") continue;
      if (part === "..") out.pop(); else out.push(part);
    }
    return out.join("/");
  }

  // transpile every file once (TypeScript -> CommonJS); returns {path: js}
  function transpileAll(ts, files) {
    const out = {};
    for (const [path, code] of Object.entries(files)) {
      out[path] = ts.transpileModule(code, {
        fileName: path,
        compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, esModuleInterop: true,
                           isolatedModules: true },
      }).outputText;
    }
    return out;
  }

  // run ONE test file against the project's files; returns {total, passed, failed, errors, skipped, results, output}
  async function runTests(ts, files, testPath, testCode) {
    const all = { ...files, [testPath]: testCode };
    const js = transpileAll(ts, all);
    const registry = { tests: [], before: [], after: [], beforeAll: [] };
    const vitest = makeVitest(registry);
    const cache = {};
    const resolve = (from, spec) => {
      const base = join(dirname(from), spec);
      for (const cand of [base, base + ".ts", base + "/index.ts", base.replace(/\.js$/, ".ts")]) if (cand in js) return cand;
      throw new Error(`Cannot find module '${spec}' from '${from}'`);
    };
    const load = (path) => {
      if (cache[path]) return cache[path].exports;
      const module = (cache[path] = { exports: {} });
      const req = (spec) => (spec === "vitest" ? vitest : load(resolve(path, spec)));
      // eslint-disable-next-line no-new-func
      new Function("require", "module", "exports", js[path])(req, module, module.exports);
      return module.exports;
    };
    const lines = [];
    try {
      load(testPath);
    } catch (e) {
      return { total: 0, passed: 0, failed: 0, errors: 1, skipped: 0, import_error: true,
               results: [], output: `Error while loading ${testPath}: ${e && e.name}: ${e && e.message}` };
    }
    const only = registry.tests.some((t) => t.mode === "only");
    let passed = 0, failed = 0, errors = 0, skipped = 0;
    const results = [];
    for (const f of registry.beforeAll) await f();
    for (const t of registry.tests) {
      if (t.mode === "skip" || (only && t.mode !== "only")) { skipped++; continue; }
      try {
        for (const f of registry.before) await f();
        await t.fn();
        for (const f of registry.after) await f();
        passed++;
        results.push({ name: t.name, status: "pass" });
        lines.push(` ✓ ${t.name}`);
      } catch (e) {
        if (e && e.name === "AssertionError") {
          failed++;
          results.push({ name: t.name, status: "fail", message: e.message });
          lines.push(` × ${t.name}\n   AssertionError: ${e.message}`);
        } else {
          errors++;
          results.push({ name: t.name, status: "error", message: `${e && e.name}: ${e && e.message}` });
          lines.push(` × ${t.name}\n   ${e && e.name}: ${e && e.message}`);
        }
      }
    }
    const total = passed + failed + errors;
    lines.push("", ` Tests  ${failed + errors ? `${failed + errors} failed | ` : ""}${passed} passed (${total})`);
    return { total, passed, failed, errors, skipped, results, output: lines.join("\n") };
  }

  const api = { runTests, transpileAll, AssertionError, matches, equals };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.BlitzTsHarness = api;
})(typeof self !== "undefined" ? self : globalThis);
