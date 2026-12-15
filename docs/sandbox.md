# Sandboxed execution

Blitz runs your tests hundreds of times, so it can run every one of them in a **throwaway Docker
container**:

```bash
blitz run . --sandbox docker        # or --sandbox auto (Docker when available); default for the CLI: off
BLITZ_SANDBOX=off blitz serve       # the web server uses auto by default
```

Each test run gets no network (`--network none`), a read-only image, a size-limited tmpfs
workspace (sources are mounted read-only and copied in), a non-root user, all capabilities
dropped with `no-new-privileges`, 1 CPU / 768 MB / 256 pids, and a wall-clock timeout that
kills the container.

Project dependencies are installed while the image is built, inside Docker. In sandbox mode Blitz
never runs `pip install` or `npm install` on your machine. Images are cached by dependency hash.
Without Docker, the web UI shows a **⚠ Not sandboxed** badge. With Docker, it shows **🔒 Sandboxed ·
Docker**.

Measured cost (`benchmarks/sandbox_overhead.py`; snippet rows use examples written for Blitz, project rows use `examples/`; same mutants and same scores in both modes):

| Case | Mutants | Plain: wall-clock | Plain: per mutant | Sandbox: wall-clock | Sandbox: per mutant | Overhead |
|---|---|---|---|---|---|---|
| Snippet · Python (Password checker) | 12 | 1.7s | 139 ms | 4.2s | 354 ms | +214 ms (2.5×) |
| Snippet · TypeScript (Checkout, Vitest) | 23 | 6.0s | 259 ms | 15.4s | 669 ms | +410 ms (2.6×) |
| Project · Python (examples/demo-project) | 18 | 2.8s | 154 ms | 9.6s | 536 ms | +382 ms (3.5×) |
| Project · TypeScript (examples/ts-demo-project) | 13 | 3.6s | 277 ms | 7.7s | 589 ms | +311 ms (2.1×) |

Each sandboxed test run pays about 0.2–0.4 s for starting and stopping its container, so judging
is 2–3.5× slower. Turn it on for code you don't trust.


---
[← Back to the README](../README.md)
