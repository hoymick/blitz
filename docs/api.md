# Web API

- `POST /api/run/stream` (SSE): `{code, tests, smart, language?}` → `language`, `start`, `mutant`,
  `ai_call`, `status`, `done` events (`language`: `python` | `typescript` | `javascript`, auto-detected)
- `POST /api/fix/stream` (SSE): `{code, tests, mutants, score_before,
  all_mutants, swarm, ultrafast}` → `state`, `lane` (per swarm agent), `ai_call`, `result`,
  `breaking`, `equiv`, `done` (scores, adjusted score, swarm stats, phase timings)
- `POST /api/race/stream` (SSE): same body as fix → every event tagged `race_lane`
  (`blitz` | `baseline`), then `race_done` with both lanes' ms, verified tests and `speedup` (one-at-a-time wall-clock ÷ swarm wall-clock)
- `GET /api/sandbox`: `{sandboxed, mode, docker, limits, message}`
- `POST /api/project/upload` (zip), `POST /api/project/stream` (`{url | upload_id, branch,
  subfolder, include, max_files, max_mutants}`), `POST /api/project/fix/stream` (`{session_id,
  mutants, swarm}`): project mode
- `POST /api/run`, `POST /api/fix` + `GET /api/fix/{job_id}`: the original
  JSON endpoints, still supported
- `GET /api/examples`, `GET /api/ai-status`
- `GET /api/stats`: real local totals (`mutants_tested`, `tests_verified`,
  `avg_run_seconds`; `null` before the first run)
- Pages: `/` is the landing page, `/app` is the workspace. Shared styles are in
  `static/blitz.css`.


---
[← Back to the README](../README.md)
