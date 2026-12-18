// Cloudflare Pages Function for the live demo's TypeScript / Rust examples (site/live.html).
//
// Contract: POST {"example": "<id>"} with an allowlisted id only. No code, tests, paths or
// commands are accepted. Python runs in the visitor's browser (Pyodide) and is not served here.
//
// Hosting blocker: Cloudflare Pages Functions run on Workers, which cannot start Node.js
// (Vitest) or Cargo (cargo test) processes, so these two languages cannot run on this host.
// The endpoint validates the request and answers 503 with the exact reason; the demo UI shows
// it as an error state. The same contract is implemented by the local Blitz server
// (blitz/web.py: POST /api/live-run), where the examples really run.
export const ALLOWLIST = { checkout: "typescript", ratelimit: "rust" };

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });

export async function onRequestGet() {
  return json({ examples: Object.keys(ALLOWLIST), languages: { checkout: "typescript", ratelimit: "rust" } });
}

export async function onRequestPost({ request }) {
  let body;
  try { body = await request.json(); } catch { return json({ error: "Expected JSON: {\"example\": \"<id>\"}." }, 400); }
  if (!body || typeof body !== "object" || Array.isArray(body) || Object.keys(body).length !== 1 || typeof body.example !== "string") {
    return json({ error: "The live demo accepts only {\"example\": \"<id>\"} — no code, tests, paths or commands." }, 400);
  }
  const language = ALLOWLIST[body.example];
  if (!language) {
    return json({ error: `Not an allowlisted example. Allowed: ${Object.keys(ALLOWLIST).join(", ")}.` }, 400);
  }
  const runner = language === "typescript" ? "Node.js + Vitest" : "Cargo (cargo test)";
  return json({
    error: `The hosted demo cannot run ${language === "typescript" ? "TypeScript" : "Rust"} here: it needs ${runner}, ` +
      "and Cloudflare Pages Functions (Workers) cannot start Node.js or Cargo processes. The Python demo runs in your " +
      "browser; for TypeScript and Rust, run the same example locally: `.venv/bin/uvicorn app:app` then open /app " +
      "(or `blitz run`).",
    blocker: true, host: "cloudflare-pages-functions", language, example: body.example,
  }, 503);
}
