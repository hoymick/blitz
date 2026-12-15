# Blitz — Design pass (run AFTER Level 3 is fully committed)

Restyle Blitz to look like a premium dark developer-tool site. Keep ALL features and
endpoints working. Commit at the end: "Design: premium dark theme + landing".

## Visual style
- Background near-black #0A0A0B. Thin 1px grid lines (#1C1C21) dividing the page into
  bordered "cells", like a blueprint. Content max width ~1100px, centered.
- Fonts: Inter (UI) and JetBrains Mono (code) from Google Fonts.
- Headline uses a gradient text: #F43F5E -> #EC4899 -> #A855F7.
- One accent color: purple #8B5CF6 (buttons, active states). Green #22C55E = caught,
  red #EF4444 = missed, purple = fixed, amber #F59E0B = timeout.
- Small uppercase section labels in muted gray with letter spacing (e.g. "HOW IT WORKS").
- Subtle hover glows, 150ms transitions, rounded-md corners, no heavy shadows.

## Page structure (single page)
1. Sticky top bar: ">_ ⚡ Blitz" on the left, a purple "Try it" button on the right that
   scrolls to the app.
2. Hero: small pill "New · Built on Fireworks Nexus Ultra-fast →"; big gradient title
   "Blitz"; subtitle "Your tests say they're fine. Blitz proves it — it plants bugs in your
   code, checks if your tests notice, then writes the missing tests and verifies them.";
   purple ">_ Try it" button; small gray line "Python · pytest · runs locally".
   Right side: an animated visual — a small grid of squares flipping red→green.
3. "THE APP" section (the real tool), styled like a tabbed code panel:
   - Left column: example list as selectable cards (title + one-line description).
   - Right: code + tests editors (dark, line numbers, JetBrains Mono).
   - Buttons row: Run Blitz, 🧠 Smart mutants toggle, ⚡ Write missing tests,
     Copy all new tests, Download report. Live elapsed timer.
4. Results: big score counter animating before→after (e.g. 75% → 100%), stats row,
   filter chips (All / Missed / Fixed / 🧠 AI), mutant cards in a bordered grid.
5. "LIVE ACTIVITY" panel: a feed of log cards with timestamps and colored dots, filled
   from real events (e.g. "[14:23:45] Mutant #3 caught", "[14:23:47] Nexus · kimi-k3p1-pro-ultrafast
   · smart mutants · 279 tok/s", "[14:23:50] Test for #1 verified ✅").
6. "NEXUS" panel: table of AI calls with model name pills, time, tokens, tok/s, and a thin
   bar per call; label "Powered by Fireworks Nexus Auto".
7. "HOW IT WORKS": 3–6 feature cells with small purple icons: Plant bugs · Run your tests ·
   Find the gaps · AI writes the missing test · Verified twice · Nexus picks the model.
8. "THIS RUN" stats: huge faded numbers from the CURRENT run only (mutants tested, seconds,
   tests written) — real values, never invented; show "—" before the first run.
9. Footer: "Built for the Fireworks Ultra-fast Buildathon · Dec 2026" and a GitHub link
   placeholder.

## Do NOT add
- No company logos, no testimonials, no pricing, no fake user counts or stars.

## Check
- Full flow works: pick example → Run → Write missing tests → score rises → report downloads.
- Looks right at 1280px and 1440px wide. No console errors.
