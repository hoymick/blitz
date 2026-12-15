# Blitz — Deploy task

## Step 1 — Record real runs for the replay
- Add a script `scripts/record_replays.py` that, using the running app's real code paths
  (not fake data), runs each of the 4 examples end to end (smart mutants ON, then
  "write missing tests") and saves every streamed event with its real timestamp offset to
  `site/replays/<example_id>.json` (mutant events, ai_call events incl. model/ms/tokens,
  fix states, final scores). Requires FIREWORKS_API_KEY from .env. Never write the key
  into any file.
- Run it once to produce the 4 JSON files.

## Step 2 — Build the static site in `site/`
- `site/index.html` = the landing page (same design), but every "Try it / Open the app /
  Run this in Blitz" button goes to `demo.html?example=<id>`.
- `site/demo.html` = the /app workspace UI, in REPLAY mode: loads replays/<id>.json and
  plays the events back at their real recorded timing (cards appear, score animates,
  live activity + Nexus panel fill). Editors read-only.
  A clear banner at top: "▶ Replay of a real Blitz run recorded on <date> with Fireworks
  Nexus Auto. Blitz runs your code locally — get it on GitHub →" linking to
  https://github.com/hoymick/blitz . "Replay again" button. Example picker works.
- "By the numbers" uses totals computed from the 4 replay files (real values).
- Shared CSS copied into site/. No backend calls from the static site at all.
- Add `site/_headers` with basic security headers.

## Step 3 — README
- Add a "Live demo" section near the top with the Cloudflare URL (fill in after deploy)
  and a "Run it yourself" quickstart.
- Add 3 screenshots to `docs/` (landing hero, app after a fix run, Nexus panel) taken with
  Playwright from the local app, and embed them in the README Screenshots section.

## Step 4 — Deploy to Cloudflare Pages
- Use `npx wrangler pages deploy site --project-name blitz-tests` (create the project if
  needed; production branch "main"). If wrangler isn't logged in, run `npx wrangler login`
  and tell me to approve it in the browser.
- Print the live URL, open it, and check: landing loads, demo replay plays for all 4
  examples, no console errors.
- Put the real URL into the README "Live demo" section.

## Step 5 — Commit and push
- Commit: "Deploy: static site + real replays + screenshots". Make sure .env and stats.json
  are NOT committed.
- `git push -u origin main` to https://github.com/hoymick/blitz . If GitHub auth is needed,
  use `gh auth login` (or the macOS keychain helper) and tell me what to approve.
- Confirm the repo page shows the README with screenshots, and print both URLs:
  the GitHub repo and the Cloudflare site.
