"""Static server for the browser smoke test: serves site/ with the SAME response headers as
production (site/_headers, incl. the Content-Security-Policy and its per-path overrides), so a page
that only works without the CSP fails here too.

/api/demo-ai is a stub with no key and no AI: GET reports the free demo AI as "paused", which is the
production fallback path (the page then uses the recorded AI replies of the bundled example and
verifies every test live in the browser). POST answers 429 (busy). Nothing else under /api exists.

  python tests/browser/site_server.py [port]      (default 8765)
"""

import fnmatch
import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent.parent / "site"


def parse_headers(text):
    """[(pattern, [(name, value) | ("!", name)])] from a Cloudflare Pages _headers file."""
    rules, cur = [], None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw.startswith((" ", "\t")):
            cur = (raw.strip(), [])
            rules.append(cur)
        elif cur is not None:
            line = raw.strip()
            if line.startswith("!"):
                cur[1].append(("!", line[1:].strip()))
            elif ":" in line:
                k, v = line.split(":", 1)
                cur[1].append((k.strip(), v.strip()))
    return rules


RULES = parse_headers((SITE / "_headers").read_text()) if (SITE / "_headers").exists() else []


def headers_for(path):
    out = {}
    for pattern, items in RULES:
        if fnmatch.fnmatch(path, pattern.replace("*", "*")):
            for k, v in items:
                if k == "!":
                    out.pop(v.lower(), None)
                else:
                    out[k.lower()] = (k, v)
    return list(out.values())


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        path = self.path.split("?", 1)[0]
        for k, v in headers_for(path):
            self.send_header(k, v)
        super().end_headers()

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/demo-ai"):
            return self._json(200, {"enabled": True, "paused": True, "paused_until": "2099-01-01T00:00:00Z",
                                    "remaining_ip": 0, "remaining_day": 0, "examples": []})
        if self.path.startswith("/api/"):
            return self._json(404, {"error": "no server in the smoke test"})
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith("/api/demo-ai"):
            return self._json(429, {"error": "busy", "busy": True})
        return self._json(404, {"error": "no server in the smoke test"})


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(SITE))).serve_forever()
