# Blitz — Master plan (do everything below, in order, without stopping between tasks)

Work through these task files IN THIS ORDER. Finish each one completely (all its parts and
commits) before starting the next. Do not ask me for confirmation between tasks; only stop
if you truly need me (a login/approval in the browser, or a secret).

1. BLITZ_DEPLOY.md   — record real replays, static site, screenshots, Cloudflare Pages, push
2. BLITZ_F1_SWARM.md — Ultra-fast swarm, speed routing, honest score, breaking inputs
3. BLITZ_F2_REPO.md  — real-repo mode, CLI, diff mode, GitHub URL, benchmarks
4. BLITZ_F3_PRBOT.md — GitHub Action PR bot, demo project, badge
5. FINAL: re-record the replays so the live site shows the new features, rebuild `site/`,
   redeploy to Cloudflare Pages (same project), update README (features, screenshots,
   benchmarks table, live URL, how Nexus Auto is used at runtime), push to GitHub.

## Rules for the whole run
- After EVERY part: run `.venv/bin/pytest tests` and the full web example flow
  (Run → Write missing tests → score rises). If something breaks, fix it before moving on.
  Never leave the app broken. If a part can't be made to work, revert just that part,
  note it in README "Limitations", and continue.
- Commit after every part with a clear message. Push to origin main after each task file.
- Never commit, print, or write `.env` or the API key anywhere. Strip secrets from the
  environment of any user-code subprocess.
- Keep a running log in `BUILD_LOG.md` (task, part, what changed, measured numbers,
  commit hash) so progress is visible.
- When everything is done, print: the GitHub URL, the Cloudflare URL, the benchmarks
  table, and the next manual steps for me (e.g. adding the repo secret for the PR bot).
