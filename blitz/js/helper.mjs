// Blitz JS/TS helper: one JSON request on stdin -> one JSON reply on stdout.
//
// Commands
//   {"cmd": "mutants", "code", "filename"}          -> {"mutants": [{id, line, before, after, code}]}
//   {"cmd": "parse", "code", "filename"}            -> {"ok", "error", "normalized"}
//   {"cmd": "exports", "code", "filename"}          -> {"names": [...]}
//   {"cmd": "imports", "code", "filename"}          -> {"sources": [...]}   (import/require specifiers)
//   {"cmd": "breaking", "code", "filename", "names"}-> {"setup", "call", "display"} | {}
//
// Mutants follow the Python engine's rules: exactly one change each, applied as a text splice
// on the original source (formatting is kept), deduplicated, never inside TypeScript types.
import { parse } from "@babel/parser";

const CMP = { ">": ">=", ">=": ">", "<": "<=", "<=": "<", "===": "!==", "!==": "===", "==": "!=", "!=": "==" };
const ARITH = { "+": "-", "-": "+" };
const ASSIGN = { "+=": "-=", "-=": "+=" };
const LOGIC = { "&&": "||", "||": "&&" };

function plugins(filename) {
  const f = (filename || "").toLowerCase();
  if (f.endsWith(".tsx")) return ["typescript", "jsx"];
  if (f.endsWith(".ts") || f.endsWith(".mts") || f.endsWith(".cts")) return ["typescript"];
  return ["jsx"];
}

function parseCode(code, filename) {
  return parse(code, {
    sourceType: "unambiguous", plugins: plugins(filename), tokens: true,
    allowReturnOutsideFunction: true, errorRecovery: false,
  });
}

// Walk every node; skip TypeScript type positions (TS* nodes) entirely.
function walk(node, visit, parent = null) {
  if (!node || typeof node.type !== "string") return;
  if (node.type.startsWith("TS") && node.type !== "TSAsExpression" && node.type !== "TSNonNullExpression"
      && node.type !== "TSSatisfiesExpression" && node.type !== "TSEnumDeclaration") return;
  visit(node, parent);
  for (const key of Object.keys(node)) {
    if (key === "loc" || key === "leadingComments" || key === "trailingComments" || key === "extra"
        || key === "typeAnnotation" || key === "returnType" || key === "typeParameters") continue;
    const v = node[key];
    if (Array.isArray(v)) v.forEach((c) => c && typeof c.type === "string" && walk(c, visit, node));
    else if (v && typeof v.type === "string") walk(v, visit, node);
  }
}

// Find the operator token between two child nodes (e.g. `a >= b`).
function operatorToken(tokens, from, to, op) {
  for (const t of tokens) {
    if (t.start >= from && t.end <= to) {
      const v = t.value ?? (t.type && t.type.label);
      if (v === op) return t;
    }
  }
  return null;
}

function isStringy(n) {
  return n && (n.type === "StringLiteral" || n.type === "TemplateLiteral");
}

function sites(ast, code) {
  const tokens = ast.tokens || [];
  const out = [];
  walk(ast.program, (n) => {
    if (n.type === "BinaryExpression" || n.type === "LogicalExpression") {
      const table = n.type === "LogicalExpression" ? LOGIC : (CMP[n.operator] ? CMP : ARITH);
      const repl = table[n.operator];
      if (!repl) return;
      if (table === ARITH && n.operator === "+" && (isStringy(n.left) || isStringy(n.right))) return;
      const tok = operatorToken(tokens, n.left.end, n.right.start, n.operator);
      if (tok) out.push({ start: tok.start, end: tok.end, text: repl, at: tok.start });
    } else if (n.type === "AssignmentExpression" && ASSIGN[n.operator]) {
      const tok = operatorToken(tokens, n.left.end, n.right.start, n.operator);
      if (tok) out.push({ start: tok.start, end: tok.end, text: ASSIGN[n.operator], at: tok.start });
    } else if (n.type === "BooleanLiteral") {
      out.push({ start: n.start, end: n.end, text: n.value ? "false" : "true", at: n.start });
    } else if (n.type === "NumericLiteral" && Number.isInteger(n.value) && /^[0-9_]+$/.test(code.slice(n.start, n.end))) {
      out.push({ start: n.start, end: n.end, text: String(n.value + 1), at: n.start });
    } else if (n.type === "UnaryExpression" && n.operator === "!" && n.prefix) {
      out.push({ start: n.start, end: n.end, text: code.slice(n.argument.start, n.argument.end), at: n.start });
    }
  });
  return out.sort((a, b) => a.at - b.at || a.start - b.start);
}

function lineOf(code, offset) {
  let line = 1;
  for (let i = 0; i < offset && i < code.length; i++) if (code.charCodeAt(i) === 10) line++;
  return line;
}

function mutants(code, filename) {
  const ast = parseCode(code, filename);
  const lines = code.split("\n");
  const seen = new Set([code]);
  const result = [];
  for (const s of sites(ast, code)) {
    const mutated = code.slice(0, s.start) + s.text + code.slice(s.end);
    if (seen.has(mutated)) continue;
    seen.add(mutated);
    const line = lineOf(code, s.start);
    const mlines = mutated.split("\n");
    // the splice may span lines only for `!(multi-line)`; show the first changed line
    let i = line - 1;
    while (i < lines.length && lines[i] === mlines[i]) i++;
    result.push({ id: result.length, line, before: lines[i] ?? "", after: mlines[i] ?? "", code: mutated });
  }
  return result;
}

function normalized(ast) {
  return (ast.tokens || []).filter((t) => t.type !== "CommentLine" && t.type !== "CommentBlock")
    .map((t) => String(t.value ?? (t.type && t.type.label) ?? "")).join(" ");
}

// --- noise classification: comment-only and TypeScript type-only mutants -----------------
// A mutant that only changes comments/whitespace (same tokens) or only TypeScript type
// syntax (same runtime AST: every pure type position erased) cannot change runtime behaviour.
const SHAPE_SKIP = new Set(["loc", "start", "end", "range", "leadingComments", "trailingComments",
  "innerComments", "extra", "typeAnnotation", "typeParameters", "typeArguments", "returnType",
  "superTypeParameters", "implements", "predicate", "variance", "accessibility", "optional",
  "definite", "declare", "abstract", "override", "readonly", "asserts"]);
const TS_RUNTIME = new Set(["TSAsExpression", "TSNonNullExpression", "TSSatisfiesExpression",
  "TSInstantiationExpression"]);

function runtimeShape(node) {
  if (node === null || typeof node !== "object") return node;
  if (Array.isArray(node)) return node.map(runtimeShape);
  const t = node.type;
  if (typeof t === "string") {
    if (t.startsWith("TS")) {
      if (TS_RUNTIME.has(t)) return runtimeShape(node.expression);          // erased wrapper
      if ((t === "TSEnumDeclaration" || t === "TSModuleDeclaration" || t === "TSExportAssignment"
           || t === "TSImportEquals") && !node.declare) {
        // runtime constructs: fall through and keep their shape
      } else {
        return null;                                                       // pure type syntax: erased
      }
    }
    if (t === "ImportDeclaration" && node.importKind === "type") return null;
    if (t === "ExportNamedDeclaration" && node.exportKind === "type") return null;
    if (t === "ExportAllDeclaration" && node.exportKind === "type") return null;
    if (t === "ImportSpecifier" && node.importKind === "type") return null;
    if (t === "ExportSpecifier" && node.exportKind === "type") return null;
  }
  const o = {};
  if (typeof t === "string") o.type = t;
  for (const k of Object.keys(node)) {
    if (k === "type" && typeof t === "string") continue;
    if (SHAPE_SKIP.has(k)) continue;
    o[k] = runtimeShape(node[k]);
  }
  return o;
}

function classify(code, filename, codes) {
  let base;
  try { base = parseCode(code, filename); } catch (e) { return { labels: codes.map(() => null) }; }
  const baseNorm = normalized(base);
  const baseShape = JSON.stringify(runtimeShape(base.program));
  return {
    labels: codes.map((c) => {
      if (typeof c !== "string" || c === code) return null;
      let ast;
      try { ast = parseCode(c, filename); } catch (e) { return null; }
      if (normalized(ast) === baseNorm) return "docstring-only";          // comment/whitespace-only
      if (JSON.stringify(runtimeShape(ast.program)) === baseShape) return "type-only";
      return null;
    }),
  };
}

function exportsOf(code, filename) {
  const ast = parseCode(code, filename);
  const names = new Set();
  const add = (d) => {
    if (!d) return;
    if (d.id && d.id.name) names.add(d.id.name);
    if (d.declarations) d.declarations.forEach((x) => x.id && x.id.name && names.add(x.id.name));
  };
  for (const s of ast.program.body) {
    if (s.type === "ExportNamedDeclaration") {
      add(s.declaration);
      (s.specifiers || []).forEach((sp) => sp.exported && names.add(sp.exported.name ?? sp.exported.value));
    } else if (s.type === "ExportDefaultDeclaration") {
      add(s.declaration);
    } else if (s.type === "FunctionDeclaration" || s.type === "ClassDeclaration" || s.type === "VariableDeclaration") {
      add(s);
    }
  }
  return [...names];
}

function importsOf(code, filename) {
  const ast = parseCode(code, filename);
  const sources = [];
  walk(ast.program, (n) => {
    if ((n.type === "ImportDeclaration" || n.type === "ExportNamedDeclaration" || n.type === "ExportAllDeclaration")
        && n.source) sources.push(n.source.value);
    if (n.type === "CallExpression" && n.arguments.length && n.arguments[0].type === "StringLiteral"
        && ((n.callee.type === "Identifier" && n.callee.name === "require") || n.callee.type === "Import"))
      sources.push(n.arguments[0].value);
  });
  return sources;
}

// The first `expect(<call into the module>)` (or `expect(() => <call>)`) in a blitz test.
function breaking(code, filename, names) {
  const ast = parseCode(code, filename);
  const want = new Set(names || []);
  const isRequire = (s) => s.type === "VariableDeclaration" && s.declarations.some((d) => d.init
    && d.init.type === "CallExpression" && d.init.callee.type === "Identifier" && d.init.callee.name === "require");
  const imports = ast.program.body.filter((s) => (s.type === "ImportDeclaration"
    && !/^(vitest|@jest\/globals)$/.test(s.source.value)) || isRequire(s));
  let test = null;
  walk(ast.program, (n) => {
    if (test || n.type !== "CallExpression") return;
    const c = n.callee;
    const name = c.type === "Identifier" ? c.name : (c.type === "MemberExpression" && c.object.type === "Identifier" ? c.object.name : "");
    if ((name === "test" || name === "it") && n.arguments[0] && /blitz_/.test(code.slice(n.arguments[0].start, n.arguments[0].end)))
      test = n;
  });
  if (!test) return {};
  const fn = test.arguments.find((a) => a.type === "ArrowFunctionExpression" || a.type === "FunctionExpression");
  if (!fn || fn.body.type !== "BlockStatement") return {};
  const consts = {};
  const before = [];
  for (const stmt of fn.body.body) {
    let found = null;
    walk(stmt, (n) => {
      if (found || n.type !== "CallExpression" || n.callee.type !== "Identifier" || n.callee.name !== "expect") return;
      let arg = n.arguments[0];
      if (!arg) return;
      if (arg.type === "ArrowFunctionExpression" || arg.type === "FunctionExpression")
        arg = arg.body.type === "BlockStatement" ? null : arg.body;
      if (arg && arg.type === "AwaitExpression") arg = arg.argument;
      if (!arg) return;
      let call = null;
      walk(arg, (m) => {
        if (call || (m.type !== "CallExpression" && m.type !== "NewExpression")) return;
        let root = m.callee;
        while (root && root.type === "MemberExpression") root = root.object;
        if (root && root.type === "Identifier" && (want.has(root.name) || m.type === "NewExpression" && want.has(root.name))) call = m;
      });
      if (call) found = call;
    });
    if (found) {
      const callText = code.slice(found.start, found.end);
      let display = callText;
      for (const [k, v] of Object.entries(consts)) display = display.replace(new RegExp(`\\b${k}\\b`, "g"), v);
      const setup = [...imports.map((s) => code.slice(s.start, s.end)), ...before].join("\n");
      return { setup, call: callText, display };
    }
    before.push(code.slice(stmt.start, stmt.end));
    if (stmt.type === "VariableDeclaration" && stmt.kind === "const") {
      for (const d of stmt.declarations) {
        const init = d.init;
        if (d.id.type === "Identifier" && init && /Literal$/.test(init.type) && init.type !== "TemplateLiteral")
          consts[d.id.name] = code.slice(init.start, init.end);
        if (d.id.type === "Identifier" && init && (init.type === "ArrayExpression" || init.type === "ObjectExpression")
            && init.end - init.start < 120)
          consts[d.id.name] = code.slice(init.start, init.end);
      }
    }
  }
  return {};
}

// ---- 🛡 security candidates ---------------------------------------------------------------
const SECRET = /^(token|accessToken|access_token|password|passwd|pwd|secret|apiKey|api_key|pin|otp|cardNumber|cvv|privateKey|sessionId)$/i;

function fnName(n, parent) {
  if (n.id && n.id.name) return n.id.name;
  if (n.key && (n.key.name || n.key.value)) return n.key.name || n.key.value;
  if (parent && parent.type === "VariableDeclarator" && parent.id.name) return parent.id.name;
  if (parent && (parent.type === "ObjectProperty" || parent.type === "ClassProperty") && parent.key) return parent.key.name || "";
  return "";
}

function securityCandidates(code, filename) {
  const ast = parseCode(code, filename);
  const lines = code.split("\n");
  const out = [];
  const isFn = (n) => /Function|Method/.test(n.type);
  const emit = (start, end, text, extra) => {
    const mutated = code.slice(0, start) + text + code.slice(end);
    try { parseCode(mutated, filename); } catch (e) { return; }
    const line = lineOf(code, start);
    const mlines = mutated.split("\n");
    out.push({ line, before: lines[line - 1] ?? "", after: text === "" ? `// 🛡 check removed: ${(lines[line - 1] || "").trim()}` : (mlines[line - 1] ?? ""), code: mutated, ...extra });
  };
  function visit(node, parent, fn, secrets) {
    if (!node || typeof node.type !== "string") return;
    if (node.type.startsWith("TS") && !/^TS(AsExpression|NonNullExpression|SatisfiesExpression)$/.test(node.type)) return;
    if (isFn(node)) {
      fn = fnName(node, parent);
      secrets = (node.params || []).map((p) => (p.type === "AssignmentPattern" ? p.left : p))
        .filter((p) => p.type === "Identifier" && SECRET.test(p.name)).map((p) => p.name);
    }
    if (node.type === "IfStatement" && !node.alternate) {
      const c = node.consequent;
      const stmts = c.type === "BlockStatement" ? c.body : [c];
      const last = stmts[stmts.length - 1];
      if (stmts.length >= 1 && stmts.length <= 2 && last && (last.type === "ThrowStatement" || last.type === "ReturnStatement")) {
        // remove whole lines when the if owns them
        let s = node.start, e = node.end;
        const ls = code.lastIndexOf("\n", s - 1) + 1;
        const le = code.indexOf("\n", e);
        if (code.slice(ls, s).trim() === "" && code.slice(e, le === -1 ? code.length : le).trim() === "") {
          s = ls; e = le === -1 ? code.length : le + 1;
        }
        emit(s, e, "", { op: "guard", cond: code.slice(node.test.start, node.test.end), fn });
      }
    }
    if (node.type === "CallExpression" && node.callee.type === "MemberExpression" && !node.callee.computed
        && node.callee.object.type === "Identifier" && node.callee.object.name === "Math"
        && node.callee.property.name === "round") {
      emit(node.callee.property.start, node.callee.property.end, "trunc", { op: "rounding", fn });
    }
    if (secrets && secrets.length) {
      let call = null;
      if (node.type === "ThrowStatement" && node.argument && /Expression$/.test(node.argument.type)
          && node.argument.arguments) call = node.argument;
      if (node.type === "CallExpression" && node.callee.type === "MemberExpression"
          && node.callee.object.type === "Identifier" && /^(console|logger|log)$/.test(node.callee.object.name)) call = node;
      if (call && call.arguments && call.arguments[0] && call.arguments[0].type === "StringLiteral") {
        const a = call.arguments[0];
        emit(a.start, a.end, `${code.slice(a.start, a.end)} + " " + String(${secrets[0]})`, { op: "secret_leak", fn, secret: secrets[0] });
      }
    }
    for (const key of Object.keys(node)) {
      if (key === "loc" || key === "leadingComments" || key === "trailingComments" || key === "extra"
          || key === "typeAnnotation" || key === "returnType" || key === "typeParameters") continue;
      const v = node[key];
      if (Array.isArray(v)) v.forEach((ch) => ch && typeof ch.type === "string" && visit(ch, node, fn, secrets));
      else if (v && typeof v.type === "string") visit(v, node, fn, secrets);
    }
  }
  visit(ast.program, null, "", []);
  return out;
}

let input = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (d) => (input += d));
process.stdin.on("end", () => {
  let req;
  try {
    req = JSON.parse(input);
  } catch (e) {
    process.stdout.write(JSON.stringify({ error: "bad request" }));
    return;
  }
  try {
    let out;
    if (req.cmd === "mutants") out = { mutants: mutants(req.code, req.filename) };
    else if (req.cmd === "parse") {
      try {
        out = { ok: true, error: null, normalized: normalized(parseCode(req.code, req.filename)) };
      } catch (e) {
        out = { ok: false, error: String(e.message || e), normalized: null };
      }
    } else if (req.cmd === "classify") {
      out = classify(req.code, req.filename, req.codes || []);
    } else if (req.cmd === "normalize_many") {
      out = { normalized: req.codes.map((c) => { try { return normalized(parseCode(c, req.filename)); } catch (e) { return null; } }) };
    } else if (req.cmd === "security") {
      out = { candidates: securityCandidates(req.code, req.filename) };
    } else if (req.cmd === "exports") out = { names: exportsOf(req.code, req.filename) };
    else if (req.cmd === "imports") out = { sources: importsOf(req.code, req.filename) };
    else if (req.cmd === "breaking") out = breaking(req.code, req.filename, req.names);
    else out = { error: `unknown cmd ${req.cmd}` };
    process.stdout.write(JSON.stringify(out));
  } catch (e) {
    process.stdout.write(JSON.stringify({ error: String(e.message || e) }));
  }
});
