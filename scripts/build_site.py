"""Build the static demo site in site/ from the live app's pages.

  site/index.html  <- static/landing.html (buttons go to demo.html?example=<id>)
  site/demo.html   <- static/app.html in replay mode (+ banner, "Replay again")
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
  <div class="replay-banner" style="border-bottom:1px solid var(--line);background:linear-gradient(90deg,rgba(139,92,246,.16),rgba(236,72,153,.08));">
    <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:10px 24px;font-size:13.5px;color:var(--text-2);">
      <span>▶ Replay of a real Blitz run recorded on <strong id="replay-date" style="color:var(--text)">…</strong>
        with Fireworks Nexus Auto. Blitz runs your code locally —
        <a href="{GITHUB}" target="_blank" rel="noopener" style="color:#c4b5fd;font-weight:600">get it on GitHub →</a></span>
      <span style="flex:1"></span>
      <button class="btn sm primary" id="replay-again"><span class="glyph">↻</span> Replay again</button>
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
                   '<script src="replay.js"></script>\n  <link rel="stylesheet" href="blitz.css" />',
                   label="landing")
    html = replace(html, 'href="/app"', 'href="demo.html?example=cart"', label="landing")
    html = replace(html, '"/app?example=" + ', '"demo.html?example=" + ', label="landing")
    html = html.replace('href="/app?', 'href="demo.html?')   # deep links (race, TS example)
    html = replace(html, 'href="/"', 'href="index.html"', label="landing")
    html = replace(html, "Real totals from runs on this machine.",
                   "Real totals from the recorded demo runs.", label="landing")
    html = replace(html, "run${s.runs === 1 ? \"\" : \"s\"} on this machine.`",
                   "recorded run${s.runs === 1 ? \"\" : \"s\"} (smart mutants on).`", label="landing")
    assert "/app" not in html.replace("/approve", ""), "landing still links to /app"
    return html


def build_demo():
    html = (STATIC / "app.html").read_text()
    html = replace(html, '<html lang="en">', '<html lang="en" data-page="demo">', label="demo")
    html = replace(html, "<title>Blitz — workspace</title>", "<title>Blitz — live replay demo</title>", label="demo")
    html = replace(html, '<link rel="stylesheet" href="/static/blitz.css" />', HEAD_INJECT, label="demo")
    html = replace(html, 'href="/"', 'href="index.html"', count_min=2, label="demo")
    html = replace(html, "  </nav>\n", "  </nav>\n" + BANNER, label="demo")
    return html


def main():
    if not (SITE / "replays" / "index.json").exists():
        sys.exit("build_site: no replays yet — run scripts/record_replays.py first.")
    (SITE / "index.html").write_text(build_landing())
    (SITE / "demo.html").write_text(build_demo())
    shutil.copy(STATIC / "blitz.css", SITE / "blitz.css")
    shutil.copy(SRC / "replay.js", SITE / "replay.js")
    shutil.copy(SRC / "_headers", SITE / "_headers")
    print("built:", ", ".join(sorted(p.name for p in SITE.iterdir())))


if __name__ == "__main__":
    main()
