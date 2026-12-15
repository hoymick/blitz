"""Web repo mode: fetch a public GitHub repo (shallow clone) or an uploaded .zip.

Safety:
  * only https://github.com/<owner>/<repo> URLs; branch / subfolder validated
  * git runs with a whitelisted env (no tokens), no prompts, no LFS smudge
  * 50 MB limit on the clone / upload; zip extraction rejects absolute or
    ``..`` paths and symlinks, and caps file count + uncompressed size
  * the project's own code then runs locally like any Blitz run
"""

import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path

from blitz.runner import safe_env

MAX_BYTES = 50 * 1024 * 1024
MAX_UNZIPPED = 200 * 1024 * 1024
MAX_FILES = 5000
CLONE_TIMEOUT = 120
SESSION_TTL = 3600
MAX_SESSIONS = 5

_GITHUB = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
_BRANCH = re.compile(r"^[A-Za-z0-9._/-]{1,100}$")

_uploads = {}
_sessions = {}
_lock = threading.Lock()


class RepoError(Exception):
    pass


def validate_github_url(url):
    m = _GITHUB.match((url or "").strip())
    if not m:
        raise RepoError("Only public GitHub repo URLs like https://github.com/owner/repo are supported.")
    return f"https://github.com/{m.group(1)}/{m.group(2)}.git"


def _validate_branch(branch):
    if branch and (not _BRANCH.match(branch) or branch.startswith("-") or ".." in branch):
        raise RepoError("Invalid branch name.")


def _subfolder(root, sub):
    if not sub:
        return root
    sub = sub.strip().strip("/")
    if sub.startswith(("/", "\\")) or ".." in Path(sub).parts or Path(sub).is_absolute():
        raise RepoError("Subfolder must be a relative path inside the repo.")
    path = (root / sub).resolve()
    if not str(path).startswith(str(root.resolve())) or not path.is_dir():
        raise RepoError(f"Subfolder '{sub}' was not found in the repo.")
    return path


def _dir_size(path):
    total = 0
    for dirpath, _, files in os.walk(path):
        for f in files:
            fp = os.path.join(dirpath, f)
            if not os.path.islink(fp):
                total += os.path.getsize(fp)
    return total


def clone(url, branch=None, subfolder=None):
    """Shallow-clone a public GitHub repo; returns (tmp_dir, project_root)."""
    clean = validate_github_url(url)
    _validate_branch(branch)
    tmp = Path(tempfile.mkdtemp(prefix="blitz-clone-"))
    dest = tmp / "repo"
    cmd = ["git", "-c", "protocol.file.allow=never", "clone", "--depth", "1", "--single-branch", "--no-tags"]
    if branch:
        cmd += ["--branch", branch]
    cmd += ["--", clean, str(dest)]
    env = safe_env({"GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1", "GIT_ASKPASS": "true"}, for_pip=True)
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=CLONE_TIMEOUT, env=env)
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RepoError(f"Cloning took longer than {CLONE_TIMEOUT}s.") from exc
    if res.returncode != 0:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RepoError("git clone failed (is the repo public and the branch right?): " + res.stderr.strip()[-300:])
    if _dir_size(dest) > MAX_BYTES:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RepoError("The repo is larger than 50 MB; try a subfolder of a smaller repo, or the CLI.")
    shutil.rmtree(dest / ".git", ignore_errors=True)
    return tmp, _subfolder(dest, subfolder)


def save_upload(fileobj, filename):
    """Store an uploaded .zip safely; returns an upload id."""
    if not (filename or "").lower().endswith(".zip"):
        raise RepoError("Upload a .zip file.")
    tmp = Path(tempfile.mkdtemp(prefix="blitz-upload-"))
    archive = tmp / "upload.zip"
    size = 0
    with archive.open("wb") as out:
        while chunk := fileobj.read(1 << 20):
            size += len(chunk)
            if size > MAX_BYTES:
                shutil.rmtree(tmp, ignore_errors=True)
                raise RepoError("The upload is larger than 50 MB.")
            out.write(chunk)
    dest = tmp / "repo"
    dest.mkdir()
    try:
        with zipfile.ZipFile(archive) as zf:
            members = zf.infolist()
            if len(members) > MAX_FILES:
                raise RepoError(f"The zip has more than {MAX_FILES} files.")
            if sum(m.file_size for m in members) > MAX_UNZIPPED:
                raise RepoError("The zip is larger than 200 MB uncompressed.")
            for m in members:
                name = m.filename
                is_link = (m.external_attr >> 16) & 0o170000 == 0o120000
                parts = Path(name).parts
                if is_link or name.startswith(("/", "\\")) or ".." in parts or (parts and ":" in parts[0]):
                    raise RepoError(f"Unsafe path in zip: {name}")
                target = (dest / name).resolve()
                if not str(target).startswith(str(dest.resolve())):
                    raise RepoError(f"Unsafe path in zip: {name}")
                if m.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(m) as src, target.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
    except zipfile.BadZipFile as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RepoError("That file isn't a valid zip.") from exc
    except RepoError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    archive.unlink()
    entries = [p for p in dest.iterdir() if p.name != "__MACOSX"]
    root = entries[0] if len(entries) == 1 and entries[0].is_dir() else dest
    upload_id = uuid.uuid4().hex[:12]
    with _lock:
        _uploads[upload_id] = (tmp, root, time.time())
    return upload_id


def take_upload(upload_id, subfolder=None):
    with _lock:
        item = _uploads.pop(upload_id, None)
    if not item:
        raise RepoError("Unknown or expired upload — upload the zip again.")
    tmp, root, _ = item
    return tmp, _subfolder(root, subfolder)


# --- sessions: a judged project kept around for the fix step ---------------------

def put_session(project, tmp_dir):
    cleanup_sessions()
    sid = uuid.uuid4().hex[:12]
    with _lock:
        while len(_sessions) >= MAX_SESSIONS:
            oldest = min(_sessions, key=lambda k: _sessions[k]["at"])
            _drop(_sessions.pop(oldest))
        _sessions[sid] = {"project": project, "tmp": tmp_dir, "at": time.time(), "busy": False}
    return sid


def get_session(sid):
    with _lock:
        s = _sessions.get(sid)
        if s:
            s["at"] = time.time()
        return s


def _drop(session):
    try:
        session["project"].cleanup()
    finally:
        if session.get("tmp"):
            shutil.rmtree(session["tmp"], ignore_errors=True)


def cleanup_sessions():
    now = time.time()
    with _lock:
        stale = [k for k, s in _sessions.items() if now - s["at"] > SESSION_TTL and not s["busy"]]
        dropped = [_sessions.pop(k) for k in stale]
        old_uploads = [k for k, (_, _, at) in _uploads.items() if now - at > SESSION_TTL]
        dropped_uploads = [_uploads.pop(k) for k in old_uploads]
    for s in dropped:
        _drop(s)
    for tmp, _, _ in dropped_uploads:
        shutil.rmtree(tmp, ignore_errors=True)
