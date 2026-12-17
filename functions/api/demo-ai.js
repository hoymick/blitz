// Cloudflare Pages Function: a capped "demo key" so visitors can try Blitz's AI step on the
// bundled examples in live.html without a Fireworks key.
//
// It never forwards text from the browser. A request names an example id and a mutant id;
// the prompt is looked up in _demo_data.json (built by scripts/build_site.py from Blitz's own
// templates) and sent to Fireworks with model "auto".
//
// Config (Cloudflare dashboard / wrangler, never in the repo):
//   FIREWORKS_DEMO_KEY  secret   — without it the demo is off
//   DEMO_AI_ENABLED     var      — "true" to turn it on (kill switch)
//   DEMO_KV             KV       — rate-limit counters
// Limits: 5 calls per IP per 10 minutes, 300 calls per UTC day, 900 output tokens per call.
// KV is eventually consistent, so the caps are approximate (they can overshoot slightly).
import DATA from "./_demo_data.json" with { type: "json" };

const FIREWORKS = "https://api.fireworks.ai/inference/v1/chat/completions";
export const LIMITS = { perIp: 5, windowSeconds: 600, perDay: 300, maxTokens: 900 };

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });

function enabled(env) {
  return env.DEMO_AI_ENABLED === "true" && !!env.FIREWORKS_DEMO_KEY && !!env.DEMO_KV;
}

function keys(ip, now) {
  const bucket = Math.floor(now / 1000 / LIMITS.windowSeconds);
  const day = new Date(now).toISOString().slice(0, 10);
  return { ipKey: `ip:${ip}:${bucket}`, dayKey: `day:${day}` };
}

async function usage(env, ip, now) {
  const { ipKey, dayKey } = keys(ip, now);
  const [ipCount, dayCount] = await Promise.all([env.DEMO_KV.get(ipKey), env.DEMO_KV.get(dayKey)]);
  return { ipKey, dayKey, ip: Number(ipCount || 0), day: Number(dayCount || 0) };
}

export async function onRequestGet({ request, env }) {
  if (!enabled(env)) return json({ enabled: false, reason: "The demo key is off. Paste your own Fireworks key, or run Blitz locally." });
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const u = await usage(env, ip, Date.now());
  return json({ enabled: true, examples: Object.keys(DATA.examples), limits: LIMITS,
    remaining_ip: Math.max(0, LIMITS.perIp - u.ip), remaining_day: Math.max(0, LIMITS.perDay - u.day) });
}

export async function onRequestPost({ request, env }) {
  if (!enabled(env)) return json({ error: "The demo key is off. Paste your own Fireworks key, or run Blitz locally." }, 503);
  let body;
  try { body = await request.json(); } catch { return json({ error: "bad request" }, 400); }
  const ex = DATA.examples[String(body.example || "")];
  const prompt = ex && ex.mutants[String(body.mutant_id)];
  if (!prompt) {
    return json({ error: "The demo key only covers the bundled examples' rule-based and security mutants. " +
      "Use your own Fireworks key for custom code or AI-proposed mutants." }, 400);
  }
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const now = Date.now();
  const u = await usage(env, ip, now);
  if (u.ip >= LIMITS.perIp || u.day >= LIMITS.perDay) {
    return json({ error: u.day >= LIMITS.perDay
      ? "The demo key's daily cap is used up. Try again tomorrow, paste your own Fireworks key, or run Blitz locally."
      : "Demo key: 5 AI calls per 10 minutes. Wait a few minutes, paste your own Fireworks key, or run Blitz locally.",
      capped: true }, 429);
  }
  await Promise.all([
    env.DEMO_KV.put(u.ipKey, String(u.ip + 1), { expirationTtl: LIMITS.windowSeconds * 2 }),
    env.DEMO_KV.put(u.dayKey, String(u.day + 1), { expirationTtl: 2 * 86400 }),
  ]);
  const t0 = Date.now();
  const res = await fetch(FIREWORKS, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.FIREWORKS_DEMO_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({ model: "auto", messages: [{ role: "user", content: prompt }], max_tokens: LIMITS.maxTokens }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) return json({ error: `Fireworks ${res.status}: ${(data.error && data.error.message) || "error"}` }, 502);
  return json({
    reply: ((data.choices || [])[0] || {}).message?.content || "",
    model: data.model || "auto", usage: data.usage || null, ms: Date.now() - t0,
    remaining_ip: Math.max(0, LIMITS.perIp - u.ip - 1),
  });
}
