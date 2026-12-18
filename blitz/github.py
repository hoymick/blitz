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

class GitHubError(RuntimeError):
    """A GitHub API call failed (status + message), e.g. 403 when Actions may not create PRs."""

    def __init__(self, method, path, status, message):
        super().__init__(f"GitHub API {method} {path} failed: {status} {message}")
        self.status, self.message = status, message


PR_PERMISSION_HINT = ("Couldn't open a PR with these tests: enable **Settings → Actions → General → "
                      "\"Allow GitHub Actions to create and approve pull requests\"**. The tests are in the "
                      "comment above and in the `blitz-report` artifact.")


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
        try:
            message = json.loads(exc.read() or b"{}").get("message", "")
        except (ValueError, OSError):
            message = ""
        raise GitHubError(method, path, exc.code, message) from None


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


NO_CHANGES_MARKERS = ("No source files to mutate in the diff", "No mutants could be generated on the changed")


def run_status(data):
    """completed | incomplete | failed | no_changes, from a Blitz JSON result."""
    if data is None:
        return "no_changes"
    run, fix = data.get("run") or {}, data.get("fix") or {}
    if data.get("status") == "incomplete" or run.get("status") == "incomplete" or run.get("budget_expired") \
            or run.get("skipped") or run.get("score") is None or fix.get("status") == "incomplete":
        return "incomplete"
    return "completed"


def classify(data, exit_code=0, stderr_text="", min_score=None):
    """The PR check result: completed | incomplete | failed | no_changes, its exit code and message.

    With min-score set, only a *completed* run whose score reaches it passes; a failed or
    incomplete run never passes as a completed score check."""
    stderr_text = stderr_text or ""
    try:
        min_score = int(min_score) if str(min_score).strip() != "" else None
    except ValueError:
        min_score = None
    if data is None:
        if any(m in stderr_text for m in NO_CHANGES_MARKERS):
            return {"status": "no_changes", "exit": 0, "score": None, "score_after": None,
                    "message": "Blitz: no eligible changes (no changed source lines to mutate)."}
        detail = (stderr_text.strip().splitlines() or ["Blitz wrote no result"])[-1][:300]
        return {"status": "failed", "exit": 1, "score": None, "score_after": None,
                "message": f"Blitz failed (exit {exit_code}): {detail}"}
    run, fix = data.get("run") or {}, data.get("fix") or {}
    score, score_after = run.get("score"), fix.get("score_after")
    status = run_status(data)
    if exit_code not in (0, 1):
        status = "failed"
    d = data.get("deferred") or {}
    verified = sum(1 for r in fix.get("results", []) if r.get("verified"))
    tested = run.get("tested", run.get("total", 0))
    deferred = d.get("mutants", run.get("deferred", run.get("skipped", 0)))
    if status == "failed":
        detail = (stderr_text.strip().splitlines() or ["Blitz errored"])[-1][:300]
        return {"status": "failed", "exit": 1, "score": score, "score_after": score_after,
                "message": f"Blitz failed (exit {exit_code}): {detail}"}
    if status == "incomplete":
        what = (f"Blitz run was incomplete (budget expired): tested {tested} mutants, deferred {deferred}; "
                f"{verified} verified test(s), {d.get('bugs', fix.get('deferred', 0))} bug(s) deferred.")
        if min_score is not None:
            return {"status": "incomplete", "exit": 1, "score": score, "score_after": score_after,
                    "message": f"{what} It cannot pass min-score {min_score}% as a completed score check."}
        return {"status": "incomplete", "exit": 0, "score": score, "score_after": score_after, "message": what}
    if min_score is not None and score < min_score:
        return {"status": "completed", "exit": 1, "score": score, "score_after": score_after,
                "message": f"Blitz mutation score {score}% is below min-score {min_score}%."}
    gate = f" (min-score {min_score}%)" if min_score is not None else ""
    return {"status": "completed", "exit": 0, "score": score, "score_after": score_after,
            "message": f"Blitz: score {score}% on the changed lines — completed{gate}."}


def render_comment(data, artifact_url=None, test_pr_url=None, run_url=None, error=None, pr_error=None):
    head = f"{MARKER}\n## ⚡ Blitz — mutation testing on this PR's changed lines\n\n"
    if error:
        return head + f"Blitz couldn't run on this PR:\n\n```\n{error[-1500:]}\n```\n" + (
            f"\n[Workflow run]({run_url})\n" if run_url else "")
    if data is None:
        return head + "No changed source lines to mutate in this PR — no eligible changes. ✅\n"
    run, fix = data["run"], data.get("fix") or {}
    results = {r["id"]: r for r in fix.get("results", [])}
    after = fix.get("score_after")
    lines = [head]
    status = run_status(data)
    if status == "incomplete":
        b, d = data.get("budget") or {}, data.get("deferred") or {}
        verified_now = sum(1 for r in fix.get("results", []) if r.get("verified"))
        secs = f"{b['seconds']}s " if b.get("seconds") else ""
        lines.append(f"> ⏱ **Incomplete run** — the {secs}budget ran out during {b.get('stage') or 'the run'}. "
                     f"Tested {run.get('tested', run.get('total', 0))} mutants, deferred "
                     f"{d.get('mutants', run.get('deferred', run.get('skipped', 0)))} · "
                     f"{verified_now} verified test(s), {d.get('bugs', fix.get('deferred', 0))} bug(s) deferred. "
                     "Re-run for the full scan.\n")
    score_val = run.get("score")
    score = (f"**Score {score_val}%" if score_val is not None else "**No score yet") \
        + (f" → {after}%**" if after is not None else "**")
    adj = (f" · adjusted {fix['adjusted_score_after']}% ({fix['likely_equivalent']} likely equivalent)"
           if fix.get("likely_equivalent") else "")
    if score_val is not None:
        lines.append(f"{score} on {run['total']} mutants in the changed lines ({run['caught']} caught, "
                     f"{run['missed']} missed){adj}\n")
    missed = [m for m in data["mutants"] if m["status"] == "missed"]
    if missed:
        lines.append("| | where | before → after | why your tests missed it |")
        lines.append("|---|---|---|---|")
        for m in missed:
            r = results.get(m["id"]) or {}
            eq = (r.get("equivalence") or {}).get("verdict")
            icon = "✅" if r.get("verified") else ("≡" if eq == "likely_equivalent"
                                                    else ("⏳" if r.get("deferred") else "❌"))
            why = r.get("reason") or (r.get("equivalence") or {}).get("why") or m.get("why") or ""
            lines.append(f"| {icon} | `{m.get('file')}:{m['line']}` | `{_md(m['before'].strip())}` → "
                         f"`{_md(m['after'].strip())}` | {_md(why)} |")
        lines.append("")
        lines.append("✅ verified test written · ≡ likely equivalent (can't be caught) · "
                     "❌ no verified test yet · ⏳ deferred (budget)\n")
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
    if pr_error and verified:
        lines.append(f"> ⚠️ {pr_error}\n")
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
            raise RuntimeError(f"expected written test file missing: {rel}")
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
            "and fails on the planted bug it targets.\n\nDraft: review the tests, then merge this into your "
            "branch to add them.")
    pr_obj = _request("POST", f"/repos/{repo}/pulls", token,
                      {"title": f"Blitz: {n} verified tests for #{pr}", "head": branch, "base": head_ref, "body": body,
                       "draft": True})   # a draft: a human reviews and merges it
    return pr_obj["html_url"]


def _comment_body(args, data, run_url, test_pr_url=None, pr_error=None):
    error = None
    if data is None and args.error_file and Path(args.error_file).exists():
        text = Path(args.error_file).read_text()
        if "No source files to mutate in the diff" not in text and "No mutants could be generated on the changed" not in text:
            error = text
    return render_comment(data, args.artifact_url, test_pr_url or args.test_pr_url, run_url, error, pr_error)


def _pr_failure_message(exc):
    if isinstance(exc, GitHubError) and exc.status == 403 and "not permitted to create" in exc.message.lower():
        return PR_PERMISSION_HINT, ("GitHub Actions is not permitted to create pull requests in this repo: enable "
                                    "Settings → Actions → General → 'Allow GitHub Actions to create and approve "
                                    "pull requests'. The verified tests are in the PR comment and the blitz-report artifact.")
    detail = str(exc).splitlines()[0][:300]
    return (f"Couldn't open a PR with these tests ({_md(detail)}). The tests are in the comment above and in "
            "the `blitz-report` artifact."), f"Blitz couldn't open the test PR: {detail}"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m blitz.github")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--json")
        p.add_argument("--pr", required=True)
        p.add_argument("--artifact-url")
        p.add_argument("--test-pr-url")
        p.add_argument("--error-file")
        p.add_argument("--dry-run", action="store_true", help="print the comment instead of posting")
    g = sub.add_parser("gate", help="report completed / incomplete / failed / no eligible changes and enforce min-score")
    g.add_argument("--json")
    g.add_argument("--exit-code", type=int, default=0, help="Blitz's exit code")
    g.add_argument("--min-score", default="")
    g.add_argument("--error-file")
    c = sub.add_parser("comment", help="post / update the sticky comment")
    common(c)
    o = sub.add_parser("open-pr", help="open the test PR, then update the sticky comment (never fails the job)")
    common(o)
    o.add_argument("--head-ref", required=True)
    o.add_argument("--path", default=".")
    args = ap.parse_args(argv)
    if args.cmd == "gate":
        data = json.loads(Path(args.json).read_text()) if args.json and Path(args.json).exists() else None
        stderr_text = Path(args.error_file).read_text() if args.error_file and Path(args.error_file).exists() else ""
        res = classify(data, args.exit_code, stderr_text, args.min_score)
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a") as fh:
                fh.write(f"status={res['status']}\n")
                if res["score"] is not None:
                    fh.write(f"score={res['score']}\n")
                if res["score_after"] is not None:
                    fh.write(f"score_after={res['score_after']}\n")
        level = "error" if res["exit"] else "notice"
        print(f"::{level} title=Blitz ({res['status']})::{res['message']}")
        return res["exit"]
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    run_url = (f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/"
               f"{os.environ['GITHUB_RUN_ID']}") if os.environ.get("GITHUB_RUN_ID") else None
    data = json.loads(Path(args.json).read_text()) if args.json and Path(args.json).exists() else None

    def post(body):
        if args.dry_run or not token:
            print(body)
            return None
        try:
            url = upsert_comment(repo, args.pr, body, token)
            print(url)
            return url
        except GitHubError as exc:  # a comment we can't post must not hide the result: annotate instead
            print(f"::warning title=Blitz::Couldn't post the PR comment: {exc}")
            return None

    if args.cmd == "comment":
        post(_comment_body(args, data, run_url))
        return 0
    if args.cmd == "open-pr":
        if data is None or not (data.get("fix") or {}).get("new_test_files"):
            return 0
        try:
            url = open_test_pr(data, repo, args.pr, args.head_ref, args.path, token)
        except Exception as exc:  # noqa: BLE001 - opening the PR is a bonus; never fail the check on it
            pr_error, warning = _pr_failure_message(exc)
            print(f"::warning title=Blitz: no test PR::{warning}")
            post(_comment_body(args, data, run_url, pr_error=pr_error))
            return 0
        if url:
            out = os.environ.get("GITHUB_OUTPUT")
            if out:
                with open(out, "a") as fh:
                    fh.write(f"url={url}\n")
            post(_comment_body(args, data, run_url, test_pr_url=url))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
