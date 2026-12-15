"""GitHub glue for the Blitz PR bot (used by action.yml).

    python -m blitz.github comment --json blitz.json --pr 12 [--artifact-url URL] [--test-pr-url URL]
    python -m blitz.github open-pr --json blitz.json --pr 12 --head-ref feature-x --path examples/demo-project

Talks to the REST API with GITHUB_TOKEN (needs pull-requests: write, and
contents: write for open-pr). One sticky comment per PR, found by a hidden
marker and updated on every push. The token is read from the environment and
never printed.
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

MARKER = "<!-- blitz-pr-bot -->"
API = os.environ.get("GITHUB_API_URL", "https://api.github.com")


# --- REST ---------------------------------------------------------------------------

def _request(method, path, token, body=None):
    req = urllib.request.Request(
        API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "blitz-pr-bot"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
            return json.loads(data) if data else None
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"GitHub API {method} {path} failed: {exc.code} {exc.read()[:300]!r}") from None


def upsert_comment(repo, pr, body, token):
    page = 1
    while True:
        comments = _request("GET", f"/repos/{repo}/issues/{pr}/comments?per_page=100&page={page}", token)
        for c in comments:
            if MARKER in (c.get("body") or ""):
                _request("PATCH", f"/repos/{repo}/issues/comments/{c['id']}", token, {"body": body})
                return c["html_url"]
        if len(comments) < 100:
            break
        page += 1
    return _request("POST", f"/repos/{repo}/issues/{pr}/comments", token, {"body": body})["html_url"]


# --- comment ------------------------------------------------------------------------

def _md(text):
    return str(text or "").replace("|", "\\|").replace("\n", " ")


def render_comment(data, artifact_url=None, test_pr_url=None, run_url=None, error=None):
    head = f"{MARKER}\n## ⚡ Blitz — mutation testing on this PR's changed lines\n\n"
    if error:
        return head + f"Blitz couldn't run on this PR:\n\n```\n{error[-1500:]}\n```\n" + (
            f"\n[Workflow run]({run_url})\n" if run_url else "")
    if data is None:
        return head + "No changed Python lines to mutate in this PR. ✅\n"
    run, fix = data["run"], data.get("fix") or {}
    results = {r["id"]: r for r in fix.get("results", [])}
    after = fix.get("score_after")
    lines = [head]
    score = f"**Score {run['score']}%" + (f" → {after}%**" if after is not None else "**")
    adj = (f" · adjusted {fix['adjusted_score_after']}% ({fix['likely_equivalent']} likely equivalent)"
           if fix.get("likely_equivalent") else "")
    lines.append(f"{score} on {run['total']} mutants in the changed lines ({run['caught']} caught, "
                 f"{run['missed']} missed){adj}\n")
    missed = [m for m in data["mutants"] if m["status"] == "missed"]
    if missed:
        lines.append("| | where | before → after | why your tests missed it |")
        lines.append("|---|---|---|---|")
        for m in missed:
            r = results.get(m["id"]) or {}
            eq = (r.get("equivalence") or {}).get("verdict")
            icon = "✅" if r.get("verified") else ("≡" if eq == "likely_equivalent" else "❌")
            why = r.get("reason") or (r.get("equivalence") or {}).get("why") or m.get("why") or ""
            lines.append(f"| {icon} | `{m.get('file')}:{m['line']}` | `{_md(m['before'].strip())}` → "
                         f"`{_md(m['after'].strip())}` | {_md(why)} |")
        lines.append("")
        lines.append("✅ verified test written · ≡ likely equivalent (can't be caught) · ❌ no verified test yet\n")
    verified = [r for r in fix.get("results", []) if r.get("verified")]
    for r in verified:
        br = r.get("breaking")
        title = f"✅ Verified test for `{r.get('file')}:{r['line']}`"
        if br:
            title += f" — breaking input <code>{_md(br['call'])}</code>: {_md(br['original'])} vs bug {_md(br['mutant'])}"
        lines.append(f"<details><summary>{title}</summary>\n\n```python\n{r['test_code']}\n```\n</details>\n")
    links = []
    if test_pr_url:
        links.append(f"🔀 **[Test PR with {len(verified)} verified tests]({test_pr_url})**")
    if artifact_url:
        links.append(f"📄 [Full HTML report]({artifact_url})")
    if run_url:
        links.append(f"[Workflow run]({run_url})")
    if links:
        lines.append(" · ".join(links) + "\n")
    calls = data.get("calls") or []
    models = sorted({(c.get("model") or "?").rsplit("/", 1)[-1] for c in calls})
    sw = fix.get("swarm") or {}
    footer = f"Fireworks Nexus Auto · {len(calls)} AI calls"
    if models:
        footer += " · models: " + ", ".join(models)
    if sw:
        footer += f" · swarm {sw['agents']}×{sw['bugs']} = {sw['attempts']} attempts in {sw['wall_ms'] / 1000:.1f}s"
    footer += f" · total {data.get('total_ms', 0) / 1000:.1f}s"
    lines.append(f"<sub>{footer}</sub>\n")
    return "\n".join(lines)


# --- test PR ------------------------------------------------------------------------

def _git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def open_test_pr(data, repo, pr, head_ref, path, token, workdir="."):
    """Commit the verified tests to blitz/tests-for-pr-<n> and open a PR into the PR's branch."""
    files = (data.get("fix") or {}).get("new_test_files") or {}
    if not files:
        return None
    branch = f"blitz/tests-for-pr-{pr}"
    rels = [str(Path(path) / rel) for rel in files]
    for rel in rels:
        if not (Path(workdir) / rel).exists():
            raise SystemExit(f"expected written test file missing: {rel}")
    _git("config", "user.name", "blitz-bot[bot]", cwd=workdir)
    _git("config", "user.email", "blitz-bot@users.noreply.github.com", cwd=workdir)
    _git("checkout", "-B", branch, cwd=workdir)
    _git("add", "--", *rels, cwd=workdir)
    n = sum(text.count("def test_") for text in files.values())
    _git("commit", "-m", f"Blitz: {n} verified tests for #{pr}", cwd=workdir)
    _git("push", "--force", "origin", f"HEAD:refs/heads/{branch}", cwd=workdir)
    owner = repo.split("/")[0]
    existing = _request("GET", f"/repos/{repo}/pulls?state=open&head={owner}:{branch}", token)
    if existing:
        return existing[0]["html_url"]
    body = (f"Blitz found mutants on the lines changed in #{pr} that the existing tests don't catch, "
            f"and wrote {n} tests for them. Each one was **verified**: it passes on the code in #{pr} "
            "and fails on the planted bug it targets.\n\nMerge this into your branch to add them.")
    pr_obj = _request("POST", f"/repos/{repo}/pulls", token,
                      {"title": f"Blitz: {n} verified tests for #{pr}", "head": branch, "base": head_ref, "body": body})
    return pr_obj["html_url"]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m blitz.github")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("comment")
    c.add_argument("--json")
    c.add_argument("--pr", required=True)
    c.add_argument("--artifact-url")
    c.add_argument("--test-pr-url")
    c.add_argument("--error-file")
    c.add_argument("--dry-run", action="store_true", help="print the comment instead of posting")
    o = sub.add_parser("open-pr")
    o.add_argument("--json", required=True)
    o.add_argument("--pr", required=True)
    o.add_argument("--head-ref", required=True)
    o.add_argument("--path", default=".")
    args = ap.parse_args(argv)
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    run_url = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/"
               f"{os.environ['GITHUB_RUN_ID']}") if os.environ.get("GITHUB_RUN_ID") else None
    data = json.loads(Path(args.json).read_text()) if args.json and Path(args.json).exists() else None

    if args.cmd == "comment":
        error = None
        if data is None and args.error_file and Path(args.error_file).exists():
            text = Path(args.error_file).read_text()
            if "No source files to mutate in the diff" not in text and "No mutants could be generated on the changed" not in text:
                error = text
        body = render_comment(data, args.artifact_url, args.test_pr_url, run_url, error)
        if args.dry_run or not token:
            print(body)
            return 0
        print(upsert_comment(repo, args.pr, body, token))
        return 0
    if args.cmd == "open-pr":
        if data is None:
            return 0
        url = open_test_pr(data, repo, args.pr, args.head_ref, args.path, token)
        if url:
            print(url)
            out = os.environ.get("GITHUB_OUTPUT")
            if out:
                with open(out, "a") as fh:
                    fh.write(f"url={url}\n")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
