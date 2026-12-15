# The live demo site

## Live demo

**https://blitz-tests.pages.dev** — no install needed. Two modes, always labelled:

- **▶ Replay of a recorded run** (`demo.html`). Six real Blitz runs (five Python, one TypeScript,
  including the 🛡 fintech example) recorded with Fireworks Nexus Auto at their original timing:
  mutants, the 5-agent swarm racing per bug, breaking inputs, equivalence verdicts, Nexus calls
  and the score going up. They were recorded **without the Docker sandbox**, so they play back
  at full speed, and the badge says so. A recorded **⚔️ race** is at
  [`demo.html?example=password&race=1`](https://blitz-tests.pages.dev/demo.html?example=password&race=1)
  (swarm + parallel 32.8s vs one-at-a-time 110.6s of wall-clock, 13/13 verified each; Password checker, an example written for Blitz).
- **🧪 Live in your browser: [blitz-tests.pages.dev/live.html](https://blitz-tests.pages.dev/live.html).**
  It runs real mutation testing on your own Python code and pytest tests, in the page, with no server
  and no shared key. Blitz's own engine (mutator, security operators, prompts, verification rules)
  runs with pytest inside a Web Worker via [Pyodide](https://pyodide.org) (Python in WebAssembly).
  A stuck test is a timeout: the worker is killed and restarted. The AI steps (smart mutants, the
  test-writing swarm) are optional. Paste your own Fireworks key: it stays in the tab's memory and
  goes straight to `api.fireworks.ai`, which allows browser requests. Limits: Python only, 20 KB of
  code + tests, 40 mutants, one pytest run at a time, no equivalence check (that runs in the
  CLI/local app). Measured on examples written for Blitz: Voting age, 8 mutants in 1.4s (first load of Pyodide ≈ 10s); Shopping
  cart with your key, swarm 5: 40% → 100% in 44s, 🛡 security 0% → 100%. On the deployed site: the
  wallet example judged 40 mutants in 9.0s (🛡 security 8%); Voting age with a key 50% → 100% in 10.5s. The page always says which
  mode you're in: **"Live in your browser"** or **"Replay of a recorded run"**.

### Run it yourself

```bash
git clone https://github.com/hoymick/blitz && cd blitz
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # add FIREWORKS_API_KEY=... to enable the AI steps
.venv/bin/uvicorn app:app --reload
```

Then open http://127.0.0.1:8000/app and click **Run Blitz**. Without a key,
everything except the AI steps still works.

## Static demo site

`site/` is the deployable static build (used by the live demo):

```bash
.venv/bin/uvicorn app:app --port 8000        # the demo records from the real app
.venv/bin/python scripts/record_replays.py   # real runs -> site/replays/*.json
.venv/bin/python scripts/build_site.py       # -> site/index.html, demo.html, ...
npx wrangler pages deploy site --project-name blitz-tests
```

`demo.html` replays the recordings through the same UI code as `/app`; it
never calls a backend. Re-record after changing examples or the UI.

## Demo key for the bundled examples (capped)

`live.html` can write tests for the **bundled examples** without a key of your own, through a
Cloudflare Pages Function (`functions/api/demo-ai.js`) that holds a capped demo key:

- **It never forwards your text.** The browser sends only an example id and a mutant id. The
  function looks the prompt up in `functions/api/_demo_data.json`, which the build generates from
  Blitz's own templates, and calls Fireworks with `model="auto"` (max 900 output tokens).
- **Covers:** rule-based and 🛡 security mutants of the bundled Python examples, one agent per
  bug, no retries. Custom code and AI-proposed mutants need your own key.
- **Caps:** 5 calls per IP per 10 minutes and 300 calls per day for everyone, counted in Workers KV
  (eventually consistent, so the caps are approximate). There's a kill switch,
  `DEMO_AI_ENABLED`. When a cap is hit, you get a message and a "run it locally" pointer.
- **Status:** the key is a Cloudflare secret (`FIREWORKS_DEMO_KEY`), not in the repo. Until it's
  set, the function answers "demo key is off" and the page asks for your own key.
- **Loading:** the page shows Pyodide's loading progress, e.g. "Downloading Python (Pyodide,
  ~10 MB…)", then "Loading pytest…", then "Python ready ✓".

---
[← Back to the README](../README.md)
