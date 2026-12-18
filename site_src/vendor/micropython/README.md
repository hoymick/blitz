# MicroPython (WebAssembly, PyScript variant) — vendored for the fast verifier

From the npm package `@micropython/micropython-webassembly-pyscript` version 1.29.0-6
(MIT license, © Damien George / MicroPython contributors; https://micropython.org).
Copied unchanged by `scripts/build_site.py` to `site/micropython/`, where
`site_src/fast-verify.js` loads it — a ~0.5 MB Python runtime in the browser, used to
verify fresh AI tests before the ~15 MB Pyodide download finishes. It is self-hosted
(served from blitz-tests.pages.dev, not from a CDN).
