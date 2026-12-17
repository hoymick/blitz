# Blitz — Design pass v2 (run AFTER Level 3 is fully committed)

Goal: make Blitz look like a premium dark developer-tool site (style of the Magic UI /
"AI Agent SDK" dark template: black background, blueprint grid cells, gradient title,
purple accent, tabbed code panel, activity log cards, orbit animation, feature grid,
huge faded stats). Keep ALL existing features + endpoints working.
Split into two pages served by FastAPI:  "/" = landing,  "/app" = the full tool.
Commit at the end: "Design v2: landing + app workspace".

## Global style (shared CSS file static/blitz.css)
- Background #09090B. Page content is a centered 1120px column with 1px vertical side
  borders (#1F1F23); every section is a bordered "cell", sections separated by 1px
  horizontal lines; inner cells divided by 1px lines (blueprint look). Very faint dotted
  grid pattern in the background.
- Fonts: Inter (UI), JetBrains Mono (code), via Google Fonts.
- Gradient text for titles: linear-gradient(90deg, #F43F5E, #EC4899, #A855F7).
- Accent purple #8B5CF6 (buttons, icons, active tab), hover #7C3AED.
  Status colors: caught #22C55E, missed #EF4444, fixed #A855F7, timeout #F59E0B, AI #38BDF8.
- Section labels: centered, tiny, uppercase, letter-spacing .2em, gray #71717A,
  inside their own thin bordered strip (like "USE CASES", "FEATURES" in the template).
- Buttons: small, rounded-md, purple with a ">_" terminal glyph prefix on primary.
- Motion: fade/slide-up on scroll (IntersectionObserver), 150–250ms, nothing flashy.

## Landing page "/" — sections in this exact order
1. **Top bar** (sticky, blurred): left ">_ Blitz", right purple "Open the app" button.
2. **Hero** (2 columns):
   - Left: pill "✦ New · Built on Fireworks Nexus Ultra-fast →"; huge title
     "Blitz" in gradient + white second line "for your tests"; subtitle
     "Your tests say they're fine. Blitz proves it. It plants bugs in your code, checks if
     your tests notice, then writes the missing tests — and verifies every one.";
     primary button ">_ Try it now" (→ /app) and secondary "How it works"; tiny gray line
     "Python · pytest · runs on your machine".
   - Right: animated 3D visual: a cluster of 6–8 glassy dark cubes with neon edges
     (CSS 3D transforms), slowly rotating; occasionally one cube flashes red then green
     (a bug planted, then caught).
3. **Model strip** (replaces a logo bar; TEXT ONLY, no logos): a row of equal cells
   reading "Nexus Auto routes to:" · "DeepSeek V4.1 Flash Ultra-fast" ·
   "Kimi K3.1 Pro Ultra-fast" · "GLM 5.3 Flash" · "…picked per task". Gray, monospace.
4. **USE CASES — tabbed code panel**: left column = 4 tab cards (title + one line):
   "Shopping cart", "Password checker", "Bank account", "Voting age". Right column =
   syntax-highlighted code of that example with a tiny "missed bug" marker on the line
   Blitz catches (static preview). Below: button ">_ Run this in Blitz" (opens /app with
   that example preselected via ?example=).
5. **Three-cell row**:
   - Cell 1 "Plant bugs": a stacked list of small mutant cards
     (e.g. "age >= 18 → age > 18", "price - 2 → price + 2", "🧠 swapped arguments").
   - Cell 2 "Watch it live": activity log cards with colored icon dots + monospace
     timestamps ("[14:23:45] Mutant #3 caught", "[14:23:47] Nexus · kimi-k3p1-pro-ultrafast
     · 279 tok/s", "[14:23:50] Test for #1 verified ✅").
   - Cell 3 "Nexus picks the model": orbit animation — concentric rings with small colored
     dots (models) orbiting a ⚡ center.
   Each cell has a bold title + one gray sentence underneath.
6. **FEATURES** grid 3×2, each cell: purple square icon, title, 2-line text, "Learn more >"
   link (placeholder anchor):
   Mutation engine · 🧠 Smart mutants · Verified tests (passes on your code, fails on the
   bug) · Live streaming · Nexus Auto routing · One-click report.
7. **HOW IT WORKS**: 4 numbered steps in a horizontal bordered row:
   01 Paste code + tests → 02 Blitz plants bugs → 03 Your tests are judged → 04 AI writes
   & verifies the missing tests. Small arrow connectors.
8. **BY THE NUMBERS** (huge faded outline numbers), but REAL: read from GET /api/stats,
   which returns totals stored in a local stats.json updated after every run (mutants
   tested, tests written & verified, average run seconds). Add stats.json to .gitignore.
   Show "—" if no runs yet. Never invent numbers.
9. **BEFORE / AFTER** (replaces testimonials): two side-by-side cells — left "Before Blitz:
   75% — tests pass, bugs hide", right "After Blitz: 100% — 2 tests written, both
   verified", with a mini mutant-dot grid in each (red/green).
10. **FAQ** (replaces pricing): 4 collapsible items: Is my code sent anywhere? (code runs
    locally; only code snippets are sent to Fireworks for the AI steps) · Which languages?
    (Python + pytest today) · What's a mutant? · Why trust the generated tests? (each must
    pass on your code and fail on the bug).
11. **Final CTA** cell: centered "Your tests say they're fine." + gradient "Prove it." +
    ">_ Open Blitz" button, soft purple radial glow behind.
12. **Footer**: ">_ Blitz" · "Built for the Fireworks Ultra-fast Buildathon · Dec 2026" ·
    GitHub link placeholder.

## App page "/app" — same style, workspace layout
- Same top bar (with "← Home").
- Left sidebar (bordered cells): example list as cards (preselect from ?example=),
  🧠 Smart mutants toggle, AI status dot ("Nexus connected" / "add FIREWORKS_API_KEY").
- Main: tabs "Code" | "Tests" editors (CodeMirror via esm.sh, fallback textarea) with line
  numbers; action bar: ">_ Run Blitz", "⚡ Write missing tests", "Copy all new tests",
  "Download report", live elapsed timer.
- Results header: big animated score "75% → 100%", stat cells (caught / missed / fixed /
  AI / wall-clock seconds), filter chips All / Missed / Fixed / 🧠 AI.
- Mutant grid: bordered cards, colored left edge by status, line number, before/after
  diff lines, AI "why", generated test with copy button; clicking a card highlights the
  line in the editor.
- Right rail (collapsible on small screens): "LIVE ACTIVITY" log fed by the real SSE
  events, and "NEXUS" panel: per call model pill, ms, tokens, tok/s, thin time bar,
  total wall-clock time, "Powered by Fireworks Nexus Auto".

## Do NOT
- No company logos, testimonials, pricing, fake user counts, fake stars or invented stats.

## Check before committing
- "/" and "/app" load with no console errors at 1280px and 1440px.
- Landing "Run this in Blitz" opens /app with the right example.
- Full flow in /app: Run → Write missing tests → score rises → report downloads.
- Blitz's own tests still pass: .venv/bin/pytest tests
