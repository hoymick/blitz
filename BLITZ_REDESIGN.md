# Blitz — Redesign (approved by the builder)
Do this AFTER BLITZ_ROUND3.md is fully done and BEFORE BLITZ_RUST.md. Same rules as before
(tests + web flow after every part, meaningful commits incl. build-log update, push, never
expose .env). Keep every feature and endpoint working; this is a visual + structure change.

Reference: docs/design/landing-reference.dc.html (approved mock, static HTML-ish markup in a
design-tool format: read it for structure, copy, spacing, colours and type; do not ship that
file or its runtime). Real numbers in it come from the jeffmaine/fastapi-book-project run;
if the hero run from Round 3 produced different numbers, use the hero run's real numbers.

## Design tokens (shared CSS, e.g. site_src/blitz.css + blitz/static)
- Light theme. Background #FFFFFF, soft panels #F8FAFC, borders #E2E8F0 / #EEF2F7.
- Text #0F172A, secondary #475569, muted #64748B (never lighter for text: contrast ≥ 4.5:1).
- One accent: indigo #4F46E5 (hover #4338CA). Success #15803D, danger #B91C1C.
- Inter for UI, JetBrains Mono for code (Google Fonts). Headline 52px/1.08, −0.035em.
- Radius: pills 999px buttons, 20px panels, 12–16px cards; soft shadow only on the product
  window. No gradients, no emoji icons, no glow, no 3D cubes.

## 1. Landing page (site/index.html + local "/") — exact section order
1. Nav: logo (indigo square with bolt) · How it works · Results · Docs · GitHub · dark pill
   "Try it free" (→ live mode).
2. Hero, centred: eyebrow "FOR TEAMS SHIPPING AI-WRITTEN CODE"; H1 "Your agent says the tests
   pass. Blitz checks whether they'd catch a bug."; one-line subtitle; buttons "Check my
   tests" (→ live) + "Watch the 60s demo" (→ race/replay); small line "Python · TypeScript ·
   runs in your browser, nothing to install".
3. Story split panel: left "WHAT YOUR AGENT REPORTS" (pytest: 6 passed, ready to merge) vs
   right "WHAT BLITZ FINDS" (big red "26 of 43", 40% → 100%, link to the real repo).
4. "SEE EVERY GAP, AND THE FIX" + H2, then the product window: score panel (before → after,
   4 stat tiles, "Powered by Fireworks Nexus Auto") + filter pills + 3 mutant rows with a
   plain-English reason and a status pill. Make this section a LIVE embed of a real replay
   where possible (it animates in when scrolled into view), else a faithful static version.
5. How it works: 1 Check · 2 Fix · 3 Prove (numbered indigo squares).
6. "WORKS WHERE YOU WORK": 4 cards (browser, PR bot, VS Code, inside your agent) linking to
   their docs pages.
7. "HOW NEXUS IS USED": one compact line/table from Round 3's real comparison numbers.
8. Dark closing band: "Your tests say they're fine. Prove it." + white "Check my tests".
9. Small footer: GitHub · Docs · "Built for the Fireworks Ultra-fast Buildathon · Dec 2026".
- Fully responsive: at phone width sections stack, nav collapses, nothing overflows.

## 2. App screens (/app, live.html, demo.html) in the same style
- Same nav (with "← Home") and tokens. Layout: left sidebar (examples as cards, options),
  main column (Code / Tests / Project tabs, action bar, results header with the big
  before → after score + stat tiles, filter pills, mutant rows like the landing's product
  window), right rail collapsible ("Live activity", "Nexus" panel styled as clean tables
  with model pills).
- Swarm race lanes, security badges, breaking inputs, sandbox badge all restyled, not removed.
- Light theme everywhere; remove the old dark blueprint styling.

## 3. Check + ship
- Screenshot at 1440, 1280 and 390 wide; fix overflow/contrast; no console errors.
- Re-record replays only if the replay UI changed, rebuild site, redeploy Cloudflare Pages,
  update README screenshots to the new look, push.
