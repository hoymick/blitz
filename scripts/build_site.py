"""Build the static demo site in site/ from the live app's pages.

  site/index.html  <- static/landing.html (buttons go to demo.html?example=<id>)
  site/demo.html   <- static/app.html in replay mode (+ banner, "Replay again")
  site/live.html   <- static/app.html in live mode: Pyodide in a Web Worker runs the engine,
                      AI with the visitor's own Fireworks key (site_src/live*.js, site/py/)
  site/blitz.css   <- static/blitz.css
  site/replay.js   <- site_src/replay.js  (answers /api/* from replays/, no backend)
  site/_headers    <- site_src/_headers   (Cloudflare Pages security headers)

Replays (site/replays/*.json) come from scripts/record_replays.py.
Every text replacement is asserted, so drift in the source pages fails loudly.

Usage: .venv/bin/python scripts/build_site.py
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "blitz" / "static"
SRC = ROOT / "site_src"
SITE = ROOT / "site"
GITHUB = "https://github.com/hoymick/blitz"

HEAD_INJECT = (
    '<script>window.BLITZ_MODE = "replay";</script>\n'
    '  <script src="replay.js"></script>\n'
    '  <link rel="stylesheet" href="blitz.css" />'
)

BANNER = f"""
  <div class="replay-banner" style="border-bottom:1px solid var(--line);background:var(--brand-soft);">
    <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:10px 24px;font-size:13.5px;color:var(--text-2);">
      <span><strong style="color:var(--text)">Replay of a recorded run.</strong> Recorded on <strong id="replay-date" style="color:var(--text)">…</strong>
        with Fireworks Nexus Auto. Blitz runs your code locally —
        <a href="{GITHUB}" target="_blank" rel="noopener" style="color:var(--accent);font-weight:600">get it on GitHub →</a></span>
      <span style="flex:1"></span>
      <button class="btn sm" id="replay-again">Replay again</button>
      <a class="btn sm primary" id="run-live" href="live.html?example=vote&amp;run=1" title="Run the same example live: Python in your browser, AI tests from the free demo key">Run it live →</a>
      <span id="run-live-status" style="width:100%;text-align:right;font-size:12px;color:var(--muted)"></span>
    </div>
  </div>
"""


def replace(text, old, new, count_min=1, label=""):
    n = text.count(old)
    if n < count_min:
        sys.exit(f"build_site: expected {old!r} in {label} (found {n}); source page changed?")
    return text.replace(old, new)


def build_landing():
    html = (STATIC / "landing.html").read_text()
    html = replace(html, '<html lang="en">', '<html lang="en" data-page="landing">', label="landing")
    html = replace(html, '<link rel="stylesheet" href="/static/blitz.css" />',
                   '<link rel="stylesheet" href="blitz.css" />', label="landing")
    # "Try it free" opens the recorded replay instantly (Blitz is visibly working in the first seconds,
    # whatever the state of the free demo AI), with a "Run it live" button there; the demo button
    # opens the race replay
    html = replace(html, 'href="/app?example=vote"', 'href="demo.html?example=vote"', count_min=3, label="landing")
    # the referee demo and the real bug run live (no key, no server)
    html = replace(html, 'href="/app?example=agent-pr"', 'href="live.html?example=agent-pr"', label="landing")
    html = replace(html, 'href="/app?example=realbug"', 'href="live.html?example=realbug"', label="landing")
    # the Real merged PR example (recorded run on unjs/pathe #241): its own page, no key, no AI call
    html = replace(html, 'href="/app?example=realpr-pathe"', 'href="live.html?example=realpr-pathe"', label="landing")
    if 'href="/app?example=password&amp;race=1"' in html:
        html = replace(html, 'href="/app?example=password&amp;race=1"', 'href="demo.html?example=password&amp;race=1"',
                       label="landing")
    if 'href="/app"' in html:
        html = replace(html, 'href="/app"', 'href="live.html"', label="landing")
    html = replace(html, 'href="/"', 'href="index.html"', label="landing")
    # register the service worker + prefetch Pyodide in the background, so live.html starts fast
    html = replace(html, "</body>", '  <script src="prefetch.js" defer></script>\n</body>', label="landing")
    assert "/app" not in html.replace("/approve", "").replace("/apple-touch-icon", ""), "landing still links to /app"
    return html.replace('"/static/', '"')


def build_demo():
    html = (STATIC / "app.html").read_text()
    html = replace(html, '<html lang="en">', '<html lang="en" data-page="demo">', label="demo")
    html = replace(html, "<title>Blitz — workspace</title>", "<title>Blitz — live replay demo</title>", label="demo")
    html = replace(html, '<link rel="stylesheet" href="/static/blitz.css" />', HEAD_INJECT, label="demo")
    html = replace(html, 'href="/"', 'href="index.html"', count_min=2, label="demo")
    html = replace(html, "  </nav>\n", "  </nav>\n" + BANNER, label="demo")
    return html.replace('"/static/', '"')


LIVE_HEAD = (
    '<script>window.BLITZ_MODE = "live";</script>\n'
    '  <script src="live.js"></script>\n'
    '  <script src="realbug.js"></script>\n'
    '  <script src="realbug-ts.js"></script>\n'
    '  <script src="agentpr.js"></script>\n'
    '  <script src="realbug-rs.js"></script>\n'
    '  <script src="realpr-pathe.js"></script>\n'
    '  <script src="prefetch.js" defer></script>\n'
    '  <link rel="stylesheet" href="blitz.css" />'
)

LIVE_BANNER = f"""
  <div class="replay-banner live-banner" style="border-bottom:1px solid var(--line);background:#F0FDF4;">
    <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:10px 24px;font-size:13.5px;color:var(--text-2);">
      <span><strong style="color:var(--text)">Live demo.</strong> Python runs in your browser (Pyodide + pytest);
        your code never leaves this page. The TypeScript example runs here too (the TypeScript compiler +
        a Vitest shim); the Rust example shows a recorded cargo test run (cargo can't run in a browser).
        <a href="demo.html" style="color:var(--accent)">Watch a recorded run instead →</a>
        · <a href="live.html?example=realpr-pathe" style="color:var(--accent);font-weight:600">Real merged PR (unjs/pathe #241, recorded) →</a>
        · <a href="live.html?example=realbug" style="color:var(--accent);font-weight:600">Real bug from boltons (no key) →</a>
        · <a href="live.html?example=realbug-ts" style="color:var(--accent);font-weight:600">Real bug from ufo, TypeScript (no key) →</a>
        · <a href="live.html?example=realbug-rs" style="color:var(--accent);font-weight:600">Real bug from semver, Rust (recorded) →</a></span>
      <span id="live-langs" style="display:flex;gap:6px;align-items:center" role="group" aria-label="Language">
        <button class="btn sm" data-lang="python" type="button">Python</button>
        <button class="btn sm" data-lang="typescript" type="button">TypeScript</button>
        <button class="btn sm" data-lang="rust" type="button">Rust (beta)</button>
      </span>
      <span style="flex:1"></span>
      <span style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;max-width:100%">
        <input id="live-key" type="password" autocomplete="off" placeholder="Fireworks API key (optional)"
               style="flex:1 1 150px;min-width:0;max-width:260px;background:var(--bg);border:1px solid var(--line);border-radius:8px;color:var(--text);padding:5px 8px;font:12px var(--mono)" />
        <input id="live-model" value="auto" title="model sent to Fireworks"
               style="flex:0 0 72px;background:var(--bg);border:1px solid var(--line);border-radius:8px;color:var(--text);padding:5px 8px;font:12px var(--mono)" />
        <button class="btn sm primary" id="live-use-key">Use key</button>
      </span>
      <span id="live-demo-badge" style="display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;border:1px solid var(--line);background:var(--bg);font-size:12.5px;font-weight:600;color:var(--text-2)">Free demo AI: checking…</span>
      <span id="live-progress" style="width:100%;font-size:12px;color:var(--caught);font-family:var(--mono)">Loading Python…</span>
      <span id="live-demo-note" style="width:100%;font-size:12px;color:var(--muted)"></span>
      <span id="live-key-note" style="width:100%;font-size:12px;color:var(--muted)">Your key stays in this tab's memory and is
        sent only to api.fireworks.ai (it's never stored or sent to us). Without a key, everything except the AI steps works.</span>
    </div>
  </div>
"""


def build_live():
    html = (STATIC / "app.html").read_text()
    html = replace(html, '<html lang="en">', '<html lang="en" data-page="live">', label="live")
    html = replace(html, "<title>Blitz — workspace</title>", "<title>Blitz — live in your browser</title>", label="live")
    html = replace(html, '<link rel="stylesheet" href="/static/blitz.css" />', LIVE_HEAD, label="live")
    html = replace(html, 'href="/"', 'href="index.html"', count_min=2, label="live")
    html = replace(html, "  </nav>\n", "  </nav>\n" + LIVE_BANNER, label="live")
    return html.replace('"/static/', '"')


def build_demo_data():
    """The demo-AI allow-list (functions/api/_demo_data.json): every prompt the Pages Function may
    send, built here from Blitz's own templates. The function only looks prompts up by example id +
    mutant id: it never forwards text from the browser."""
    import json
    sys.path.insert(0, str(ROOT / "site_src" / "py"))
    sys.path.insert(0, str(ROOT))
    import blitz_live  # noqa: E402
    from blitz.examples import get_examples  # noqa: E402
    data = {"examples": {}}
    for ex in get_examples():
        if ex.get("language") not in (None, "python"):
            continue
        muts = blitz_live.mutants(ex["code"], True)   # AST + security: a superset of both toggles
        data["examples"][ex["id"]] = {
            "code_sha": __import__("hashlib").sha256((ex["code"] + "\0" + ex["tests"]).encode()).hexdigest(),
            "mutants": {str(m["id"]): blitz_live.lane_prompt(ex["code"], ex["tests"], m, 0, 1)["prompt"] for m in muts},
        }
    out = ROOT / "functions" / "api" / "_demo_data.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")))
    return out


def main():
    if not (SITE / "replays" / "index.json").exists():
        sys.exit("build_site: no replays yet — run scripts/record_replays.py first.")
    # the landing page's product window shows one real recorded run (embedded, animated on scroll)
    sys.path.insert(0, str(ROOT / "scripts"))
    import embed_window  # noqa: E402
    embed_window.write("wallet")
    (SITE / "index.html").write_text(build_landing())
    (SITE / "demo.html").write_text(build_demo())
    shutil.copy(STATIC / "blitz.css", SITE / "blitz.css")
    import why_matters_bundled  # noqa: E402  (hand-written "why it matters" sentences, bundled examples)
    why_matters_bundled.build()
    for asset in ("favicon.svg", "logo.svg", "logo-dark.svg", "favicon.ico", "apple-touch-icon.png",
                  "icon-512.png", "og-image.png", "why-matters.json"):
        if (STATIC / asset).exists():
            shutil.copy(STATIC / asset, SITE / asset)
    shutil.copy(STATIC / "hero-run.png", SITE / "hero-run.png")
    shutil.copy(SRC / "replay.js", SITE / "replay.js")
    (SITE / "live.html").write_text(build_live())
    shutil.copy(SRC / "live.js", SITE / "live.js")
    shutil.copy(SRC / "live-worker.js", SITE / "live-worker.js")
    # the Real bug example (live.html?example=realbug): bundled by scripts/build_realbug.py
    shutil.copy(SRC / "realbug.js", SITE / "realbug.js")
    shutil.copy(STATIC / "realbug.json", SITE / "realbug.json")
    # the TypeScript Real bug example (live.html?example=realbug-ts): the TypeScript compiler in a worker
    for f in ("realbug-ts.js", "ts-verify.js", "ts_verify_harness.js", "agentpr.js", "realbug-rs.js",
              "realpr-pathe.js"):
        shutil.copy(SRC / f, SITE / f)
    for f in ("realbug-ts.json", "realbug-rs.json", "agentpr-pytest.json", "realpr-pathe.json"):
        shutil.copy(STATIC / f, SITE / f)
    shutil.copy(SRC / "sw.js", SITE / "sw.js")
    shutil.copy(SRC / "prefetch.js", SITE / "prefetch.js")
    # the fast verifier: MicroPython (WebAssembly, ~0.5 MB), self-hosted, verifies fresh AI
    # tests before the ~15 MB Pyodide download finishes
    shutil.copy(SRC / "fast-verify.js", SITE / "fast-verify.js")
    shutil.copy(SRC / "fast_verify_harness.js", SITE / "fast_verify_harness.js")
    (SITE / "micropython").mkdir(parents=True, exist_ok=True)
    for f in ("micropython.mjs", "micropython.wasm"):
        shutil.copy(SRC / "vendor" / "micropython" / f, SITE / "micropython" / f)
    # precomputed, deterministic mutation results for the bundled Python examples (live-data/<id>.json)
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_live_data  # noqa: E402
    build_live_data.main()
    pydir = SITE / "py" / "blitz"
    pydir.mkdir(parents=True, exist_ok=True)
    for m in ("__init__", "mutator", "security", "smart_mutants", "fixer", "lang", "js_runtime", "runner",
              "stats", "ai"):
        shutil.copy(ROOT / "blitz" / f"{m}.py", pydir / f"{m}.py")
    shutil.copy(SRC / "py" / "blitz_live.py", SITE / "py" / "blitz_live.py")
    shutil.copy(SRC / "_headers", SITE / "_headers")
    demo = build_demo_data()
    print("built:", ", ".join(sorted(p.name for p in SITE.iterdir())), "+", demo.relative_to(ROOT))


if __name__ == "__main__":
    main()
