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
// The demo swarm asks for the Ultra-fast router first; if Fireworks refuses that model for this key
// (403 / 404 / 400 — not a usage cap), it falls back to "auto" and remembers that for 6 hours.
export const ULTRAFAST = "accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast";
const NO_ULTRA_KEY = "ultrafast_refused";
export const LIMITS = { perIp: 5, windowSeconds: 600, perDay: 300, maxTokens: 900 };

// one calm message for every refusal of the shared demo key (our caps, or Fireworks' 429 / quota)
export const BUSY = "Free demo AI is busy right now — the Python check still runs; try again later or use your own key.";

function refused(status, message) {
  return status === 429 || status === 402 || /quota|usage cap|rate.?limit|too many requests|insufficient|credit/i.test(message || "");
}

// When Fireworks refuses the shared key, remember until when (its reset time if the message has one,
// else Retry-After, else 10 minutes) so the status check can say "paused until …" and later requests
// answer at once instead of waiting on a refused call.
const PAUSE_KEY = "paused_until";
export function resetTime(message, retryAfter, now) {
  const m = /resets?(?: on)? ([A-Z][a-z]+ \d{1,2}, \d{4})(?: at)? (\d{1,2}:\d{2} ?[AP]M) ?UTC/.exec(message || "");
  if (m) {
    const t = Date.parse(`${m[1]} ${m[2]} UTC`);
    if (!Number.isNaN(t) && t > now) return t;
  }
  const ra = Number(retryAfter);
  if (ra > 0 && ra < 86400) return now + ra * 1000;
  return now + 10 * 60 * 1000;
}
async function pausedUntil(env, now) {
  const v = Number(await env.DEMO_KV.get(PAUSE_KEY));
  return v > now ? v : 0;
}

// Read a streamed (SSE) chat completion: the reply text, the served model, the usage (last chunk,
// include_usage) and the time to the first generated token, measured here at the edge.
export async function readStream(res, t0) {
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "", reply = "", model = null, usage = null, ttft = null;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) !== -1) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 1);
      if (!line.startsWith("data:")) continue;
      const data = line.slice(5).trim();
      if (!data || data === "[DONE]") continue;
      let c;
      try { c = JSON.parse(data); } catch { continue; }
      if (c.model) model = c.model;
      if (c.usage) usage = c.usage;
      for (const ch of c.choices || []) {
        const d = ch.delta || {};
        if ((d.content || d.reasoning_content) && ttft == null) ttft = Date.now() - t0;
        if (d.content) reply += d.content;
      }
    }
  }
  return { reply, model, usage, ttft_ms: ttft };
}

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
  const now = Date.now();
  const u = await usage(env, ip, now);
  // paused for this visitor: upstream refusal, the daily cap (next UTC midnight) or their 10-minute window
  let until = await pausedUntil(env, now);
  if (!until && u.day >= LIMITS.perDay) until = Date.UTC(new Date(now).getUTCFullYear(), new Date(now).getUTCMonth(), new Date(now).getUTCDate() + 1);
  if (!until && u.ip >= LIMITS.perIp) until = (Math.floor(now / 1000 / LIMITS.windowSeconds) + 1) * LIMITS.windowSeconds * 1000;
  return json({ enabled: true, examples: Object.keys(DATA.examples), limits: LIMITS,
    remaining_ip: Math.max(0, LIMITS.perIp - u.ip), remaining_day: Math.max(0, LIMITS.perDay - u.day),
    paused: !!until, paused_until: until ? new Date(until).toISOString() : null });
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
  const paused = await pausedUntil(env, now);
  if (paused) return json({ error: BUSY, busy: true, detail: "upstream paused", paused_until: new Date(paused).toISOString() }, 429);
  const u = await usage(env, ip, now);
  if (u.ip >= LIMITS.perIp || u.day >= LIMITS.perDay) {
    return json({ error: BUSY, busy: true, capped: true,
      detail: u.day >= LIMITS.perDay ? "daily demo cap reached" : "5 demo AI calls per 10 minutes per visitor" }, 429);
  }
  await Promise.all([
    env.DEMO_KV.put(u.ipKey, String(u.ip + 1), { expirationTtl: LIMITS.windowSeconds * 2 }),
    env.DEMO_KV.put(u.dayKey, String(u.day + 1), { expirationTtl: 2 * 86400 }),
  ]);
  const t0 = Date.now();
  const call = (model) => fetch(FIREWORKS, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.FIREWORKS_DEMO_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify({ model, messages: [{ role: "user", content: prompt }], max_tokens: LIMITS.maxTokens,
      stream: true, stream_options: { include_usage: true } }),
  });
  let res, data = {}, requested = ULTRAFAST, fallbackNote = null;
  try {
    if (await env.DEMO_KV.get(NO_ULTRA_KEY)) {
      requested = "auto";
      fallbackNote = "Ultra-fast router refused for this key earlier → auto";
    }
    res = await call(requested);
    if (!res.ok) data = await res.json().catch(() => ({}));
    const msg = (data.error && data.error.message) || "";
    if (!res.ok && requested !== "auto" && [400, 403, 404].includes(res.status) && !refused(res.status, msg)) {
      // the Ultra-fast router itself was refused (plan / model access): fall back to auto
      await env.DEMO_KV.put(NO_ULTRA_KEY, `${res.status}: ${msg}`.slice(0, 200), { expirationTtl: 6 * 3600 });
      fallbackNote = `Ultra-fast router refused (${res.status}) → auto`;
      requested = "auto";
      data = {};
      res = await call(requested);
      if (!res.ok) data = await res.json().catch(() => ({}));
    }
  } catch {
    return json({ error: BUSY, busy: true, detail: "upstream unreachable" }, 503);
  }
  if (!res.ok) {
    const msg = (data.error && data.error.message) || "";
    if (refused(res.status, msg)) {
      const until = resetTime(msg, res.headers.get("Retry-After"), Date.now());
      await env.DEMO_KV.put(PAUSE_KEY, String(until), { expirationTtl: Math.max(60, Math.ceil((until - Date.now()) / 1000) + 60) });
      return json({ error: BUSY, busy: true, detail: `upstream ${res.status}`, paused_until: new Date(until).toISOString() }, 429);
    }
    return json({ error: `Fireworks ${res.status}: ${msg || "error"}` }, 502);
  }
  let out;
  try {
    out = /event-stream/.test(res.headers.get("Content-Type") || "")
      ? await readStream(res, t0)
      : await res.json().then((d) => ({ reply: ((d.choices || [])[0] || {}).message?.content || "", model: d.model,
          usage: d.usage || null, ttft_ms: null }));
  } catch {
    return json({ error: BUSY, busy: true, detail: "upstream stream interrupted" }, 503);
  }
  return json({
    reply: out.reply, model: out.model || requested, requested_model: requested, fallback_note: fallbackNote,
    usage: out.usage || null, ms: Date.now() - t0,
    ttft_ms: out.ttft_ms, remaining_ip: Math.max(0, LIMITS.perIp - u.ip - 1),
  });
}
