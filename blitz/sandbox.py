"""Sandboxed execution: every test run in a throwaway Docker container.

Each run gets:
  --network none            no network at all
  --read-only               read-only root filesystem (the image)
  --tmpfs /work, /tmp       the workspace lives in memory (size-limited); sources are mounted
                            read-only at /src and copied in, so nothing writes back to the host
  --user <non-root uid>     the host user on Linux (it can read the mounted temp folders),
                            10001 elsewhere; never root
  --cap-drop ALL, no-new-privileges
  --cpus / --memory / --pids-limit
  a wall-clock timeout      the container is killed when it expires
  at most MAX_CONCURRENT containers at once (others queue), so a big swarm can't starve itself

Images are built once and cached: `blitz-sandbox-python` (python + pytest),
`blitz-sandbox-node` (node + Blitz's pinned vitest), and per-project images with the
project's dependencies installed (keyed by a hash of its dependency files), because a
macOS venv or node_modules can't run inside a Linux container.

Modes: "off" (plain subprocesses), "docker" (required), "auto" (docker when available).
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path

PY_IMAGE = "blitz-sandbox-python:1"
NODE_IMAGE = "blitz-sandbox-node:1"
LIMITS = {"cpus": "1", "memory": "768m", "pids": "256", "tmpfs_mb": 256}
UID = "10001:10001"


def _user():
    """Linux Docker enforces host permissions on bind mounts: Blitz's temp folders are 0700 and
    owned by the host user, so the container runs as that (non-root) uid. Elsewhere (Docker
    Desktop) or when the host user is root, use the image's uid 10001."""
    import sys
    if sys.platform.startswith("linux") and hasattr(os, "getuid") and os.getuid() != 0:
        return os.getuid(), os.getgid()
    return 10001, 10001


def _readable(path):
    """When the container can't be the owner (root host), make a mounted folder world-readable."""
    for dirpath, dirnames, filenames in os.walk(path):
        os.chmod(dirpath, 0o755)
        for f in filenames:
            fp = os.path.join(dirpath, f)
            if not os.path.islink(fp):
                os.chmod(fp, os.stat(fp).st_mode | 0o444)

_state = {"mode": os.environ.get("BLITZ_SANDBOX", "off"), "available": None}
_lock = threading.Lock()
# Docker Desktop runs containers in one VM: dozens of simultaneous `docker run`s (a 5-agent swarm
# verifying 14 bugs) starve each other into timeouts. Runs queue for a slot instead; a run's
# timeout only starts once its container does.
MAX_CONCURRENT = int(os.environ.get("BLITZ_SANDBOX_CONCURRENCY", "6"))
_slots = threading.BoundedSemaphore(MAX_CONCURRENT)
_built = set()


class SandboxError(RuntimeError):
    def __init__(self, message, output=""):
        super().__init__(message)
        self.output = output or message


DEFAULT_PYTHON = "3.12"


# --- mode ---------------------------------------------------------------------------------

def docker_available():
    if _state["available"] is None:
        ok = False
        if shutil.which("docker"):
            try:
                ok = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True,
                                    text=True, timeout=15).returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                ok = False
        _state["available"] = ok
    return _state["available"]


def configure(mode):
    """'off' | 'docker' | 'auto'. 'docker' raises if Docker isn't usable."""
    if mode not in ("off", "docker", "auto"):
        raise ValueError(f"unknown sandbox mode {mode!r}")
    if mode == "docker" and not docker_available():
        raise SandboxError("--sandbox docker: Docker isn't running (start Docker Desktop / the docker daemon).")
    _state["mode"] = mode


def active():
    mode = _state["mode"]
    return mode == "docker" or (mode == "auto" and docker_available())


def status():
    on = active()
    return {"sandboxed": on, "mode": _state["mode"], "docker": docker_available() if _state["mode"] != "off" else None,
            "limits": LIMITS if on else None,
            "message": None if on else "Not sandboxed: tests run as plain processes on this machine."}


# --- images ----------------------------------------------------------------------------------

_PY_DOCKERFILE = """FROM python:3.12-slim
RUN pip install --no-cache-dir pytest==8.4.2 && useradd -u 10001 -m blitz
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
USER 10001
WORKDIR /work
"""

_NODE_DOCKERFILE = """FROM node:24-slim
RUN mkdir -p /opt/blitz-js && cd /opt/blitz-js \\
 && npm init -y >/dev/null && npm install --no-audit --no-fund --silent vitest@5.1.2 \\
 && useradd -u 10001 -m blitz || true
ENV HOME=/tmp CI=1 NO_COLOR=1 FORCE_COLOR=0
USER 10001
WORKDIR /work
"""


def _image_exists(tag):
    return subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode == 0


def build_image(tag, dockerfile, context_files=None, emit=None, timeout=1200):
    """Build `tag` once (cached by Docker and by this process)."""
    with _lock:
        if tag in _built or _image_exists(tag):
            _built.add(tag)
            return tag
        if emit:
            emit({"type": "status", "message": f"Building sandbox image {tag} (once)…"})
        with tempfile.TemporaryDirectory(prefix="blitz-img-") as ctx:
            (Path(ctx) / "Dockerfile").write_text(dockerfile)
            for name, src in (context_files or {}).items():
                dst = Path(ctx) / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
            res = subprocess.run(["docker", "build", "--progress=plain", "-t", tag, ctx], capture_output=True,
                                 text=True, timeout=timeout)
        if res.returncode != 0:
            out = (res.stdout or "") + (res.stderr or "")
            # keep pip's own lines (BuildKit prefixes them with "#N 1.23 ")
            lines = [re.sub(r"^#\d+ [\d.]+ ", "", l) for l in out.splitlines()]
            raise SandboxError(f"docker build {tag} failed:\n" + "\n".join(lines[-40:]), "\n".join(lines))
        _built.add(tag)
        return tag


def python_image(emit=None):
    return build_image(PY_IMAGE, _PY_DOCKERFILE, emit=emit)


def node_image(emit=None):
    return build_image(NODE_IMAGE, _NODE_DOCKERFILE, emit=emit)


def python_project_image(requirements, emit=None, python_version=None):
    """The project's dependencies, installed FIRST exactly as pinned; pytest is added only if the
    project doesn't bring one (unpinned), so Blitz never fights the project's pins."""
    ver = python_version or DEFAULT_PYTHON
    key = hashlib.sha256((ver + json.dumps(sorted(requirements))).encode()).hexdigest()[:12]
    tag = f"blitz-sandbox-pyproj:{key}"
    with tempfile.TemporaryDirectory() as tmp:
        req = Path(tmp) / "requirements.txt"
        req.write_text("\n".join(requirements) + "\n")
        df = (f"FROM python:{ver}-slim\nCOPY requirements.txt /tmp/requirements.txt\n"
              "RUN pip install --no-cache-dir --disable-pip-version-check -r /tmp/requirements.txt\n"
              "RUN (python -c 'import pytest' 2>/dev/null || pip install --no-cache-dir pytest) "
              "&& useradd -u 10001 -m blitz\n"
              "ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp\nUSER 10001\nWORKDIR /work\n")
        return build_image(tag, df, {"requirements.txt": req}, emit=emit)


def node_project_image(root, install_cmd, lockfile, emit=None):
    """node + the project's node_modules (installed with its own package manager) at /deps."""
    root = Path(root)
    h = hashlib.sha256((root / "package.json").read_bytes())
    if lockfile:
        h.update((root / lockfile).read_bytes())
    tag = f"blitz-sandbox-nodeproj:{h.hexdigest()[:12]}"
    files = {"package.json": root / "package.json"}
    for extra in (lockfile, ".npmrc", ".yarnrc", ".yarnrc.yml", "pnpm-workspace.yaml"):
        if extra and (root / extra).is_file():
            files[extra] = root / extra
    copies = "".join(f"COPY {n} /deps/{n}\n" for n in files)
    cmd = " ".join(install_cmd)
    df = ("FROM node:24-slim\n" + copies +
          "RUN cd /deps && corepack enable >/dev/null 2>&1 || true; cd /deps && "
          "COREPACK_ENABLE_DOWNLOAD_PROMPT=0 YARN_NODE_LINKER=node-modules " + cmd + "\n"
          "RUN useradd -u 10001 -m blitz || true\n"
          "ENV HOME=/tmp CI=1 NO_COLOR=1 FORCE_COLOR=0 NODE_ENV=test\nUSER 10001\nWORKDIR /work\n")
    return build_image(tag, df, files, emit=emit, timeout=1800)


RUST_IMAGE = "rust:1.92-slim"
RUST_TMPFS_MB = 1536     # /work holds the crate plus a copy of the warmed target dir


def rust_project_image(root, emit=None):
    """Official rust image + the crate's dependencies fetched and the baseline built at image
    build time (/deps/target). Test runs then build offline with a copy of that target dir."""
    root = Path(root)
    files = {}
    for rel in ("Cargo.toml", "Cargo.lock"):
        if (root / rel).is_file():
            files[rel] = root / rel
    for sub in ("src", "tests"):
        if (root / sub).is_dir():
            for p in sorted((root / sub).rglob("*.rs")):
                files[p.relative_to(root).as_posix()] = p
    for extra in ("crates",):   # workspace members (if any)
        if (root / extra).is_dir():
            for p in sorted((root / extra).rglob("*")):
                if p.is_file() and p.name in ("Cargo.toml", "Cargo.lock") or p.suffix == ".rs":
                    files[p.relative_to(root).as_posix()] = p
    h = hashlib.sha256(b"rust-v2\0")   # bump when the Dockerfile changes
    for rel, path in sorted(files.items()):
        h.update(rel.encode() + b"\0" + path.read_bytes())
    tag = f"blitz-sandbox-rustproj:{h.hexdigest()[:12]}"
    copies = "".join(f"COPY {rel} /deps/{rel}\n" for rel in files)
    df = (f"FROM {RUST_IMAGE}\nWORKDIR /deps\n" + copies +
          "RUN cargo fetch && cargo build --tests --quiet && cargo test --quiet --no-run || true\n"
          "RUN useradd -u 10001 -m blitz || true; chown -R 10001:10001 /deps\n"
          "ENV CARGO_NET_OFFLINE=true CARGO_TERM_COLOR=never RUST_BACKTRACE=0 HOME=/tmp\n"
          "USER 10001\nWORKDIR /work\n")
    return build_image(tag, df, files, emit=emit, timeout=1800)


RUST_SNIPPET_IMAGE = "blitz-sandbox-rust-snippet:1"


def rust_snippet_image(emit=None):
    """rust + a warmed target dir for a dependency-free snippet crate (no network needed)."""
    df = (f"FROM {RUST_IMAGE}\nWORKDIR /deps\n"
          'RUN mkdir -p src && printf \'[package]\\nname = "blitz_snippet"\\nversion = "0.0.0"\\nedition = "2021"\\n\\n'
          '[lib]\\npath = "src/lib.rs"\\n\\n[workspace]\\n\' > Cargo.toml '
          '&& printf \'pub fn blitz_warm() -> i32 { 1 }\\n\' > src/lib.rs '
          '&& cargo build --quiet --offline\n'
          "RUN useradd -u 10001 -m blitz || true; chown -R 10001:10001 /deps\n"
          "ENV CARGO_NET_OFFLINE=true CARGO_TERM_COLOR=never RUST_BACKTRACE=0 HOME=/tmp\n"
          "USER 10001\nWORKDIR /work\n")
    return build_image(RUST_SNIPPET_IMAGE, df, emit=emit, timeout=900)


def rust_snippet_run(src_dir, timeout, test_filter=None, nocapture=False, emit=None):
    """Run cargo test on a snippet crate in the rust sandbox image. Returns (status, output)."""
    image = rust_snippet_image(emit)
    cmd = "cargo test --quiet --offline"
    if test_filter:
        cmd += f" {test_filter} -- --exact" + (" --nocapture" if nocapture else "")
    script = "cp -r /src/. /work/ && cp -r /deps/target /work/target && cd /work && CARGO_TARGET_DIR=/work/target " + cmd
    rc, out = run(image, src_dir, script, timeout + 15, tmpfs_mb=RUST_TMPFS_MB)
    if rc is None:
        return "timeout", ""
    if rc == 0:
        return "pass", out
    if re.search(r"error\[E\d+\]|could not compile|error: expected|error: mismatched|error: cannot", out):
        return "compile_error", out
    return "fail", out


def rust_script(args="", test_filter=""):
    cmd = ["cargo", "test", "--quiet", "--offline"] + ([test_filter, "--", "--exact"] if test_filter else []) + ([args] if args else [])
    return "cp -r /src/. /work/ && cp -r /deps/target /work/target && cd /work && CARGO_TARGET_DIR=/work/target " + " ".join(cmd)


# --- running ------------------------------------------------------------------------------------

def run(image, src_dir, script, timeout, env=None, extra_mounts=(), tmpfs_mb=None):
    """Run `script` (sh) in a fresh container. /src = src_dir (read-only), /work = tmpfs.

    Returns (returncode | None on timeout, combined output).
    """
    name = f"blitz-{uuid.uuid4().hex[:12]}"
    uid, gid = _user()
    if (uid, gid) == (10001, 10001) and hasattr(os, "getuid") and os.getuid() == 0:
        for d in [src_dir, *[h for h, _ in extra_mounts]]:
            _readable(d)
    cmd = ["docker", "run", "--rm", "--name", name,
           "--network", "none", "--read-only",
           "--tmpfs", f"/work:rw,exec,size={tmpfs_mb or LIMITS['tmpfs_mb']}m,uid={uid},gid={gid}",
           "--tmpfs", f"/tmp:rw,exec,size=128m,uid={uid},gid={gid}",
           "--user", f"{uid}:{gid}", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--cpus", LIMITS["cpus"], "--memory", LIMITS["memory"], "--pids-limit", LIMITS["pids"],
           "-v", f"{Path(src_dir).resolve()}:/src:ro"]
    for host, guest in extra_mounts:
        cmd += ["-v", f"{host}:{guest}:ro"]
    for k, v in (env or {}).items():
        cmd += ["-e", f"{k}={v}"]
    cmd += [image, "sh", "-c", script]
    with _slots:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", name], capture_output=True)
            return None, ""
    return res.returncode, (res.stdout or "") + (res.stderr or "")


COPY_IN = "cp -r /src/. /work/ 2>/dev/null; cd /work && "
