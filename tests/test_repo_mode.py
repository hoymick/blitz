"""Repo-mode input safety (no network)."""

import io
import zipfile

import pytest

from blitz import repo_mode
from blitz.repo_mode import RepoError, save_upload, take_upload, validate_github_url


@pytest.mark.parametrize("url", [
    "https://github.com/mahmoud/boltons",
    "https://github.com/mahmoud/boltons.git",
    "https://github.com/a-b/c.d/",
])
def test_github_urls_accepted(url):
    assert validate_github_url(url).startswith("https://github.com/")


@pytest.mark.parametrize("url", [
    "http://github.com/a/b", "https://gitlab.com/a/b", "https://github.com/a",
    "https://github.com/a/b/../../etc", "file:///etc/passwd", "https://github.com/a/b;rm -rf /",
    "--upload-pack=touch /tmp/x", "https://github.com.evil.com/a/b",
])
def test_other_urls_rejected(url):
    with pytest.raises(RepoError):
        validate_github_url(url)


def _zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries:
            zf.writestr(name, data)
    buf.seek(0)
    return buf


def test_zip_upload_unpacks_single_top_folder():
    uid = save_upload(_zip([("proj/pkg/mod.py", "x = 1\n"), ("proj/tests/test_mod.py", "def test(): pass\n")]), "proj.zip")
    tmp, root = take_upload(uid)
    try:
        assert root.name == "proj" and (root / "pkg" / "mod.py").exists()
    finally:
        import shutil
        shutil.rmtree(tmp)


@pytest.mark.parametrize("name", ["../evil.py", "/abs/evil.py", "a/../../evil.py"])
def test_zip_path_traversal_rejected(name):
    with pytest.raises(RepoError):
        save_upload(_zip([(name, "x")]), "bad.zip")


def test_zip_symlink_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("link")
        info.external_attr = (0o120777 << 16)
        zf.writestr(info, "/etc/passwd")
    buf.seek(0)
    with pytest.raises(RepoError):
        save_upload(buf, "bad.zip")


def test_non_zip_rejected():
    with pytest.raises(RepoError):
        save_upload(io.BytesIO(b"not a zip"), "x.zip")
    with pytest.raises(RepoError):
        save_upload(io.BytesIO(b"x"), "x.tar.gz")


def test_subfolder_cannot_escape(tmp_path):
    (tmp_path / "ok").mkdir()
    assert repo_mode._subfolder(tmp_path, "ok") == (tmp_path / "ok").resolve()
    for bad in ("../", "/etc", "ok/../.."):
        with pytest.raises(RepoError):
            repo_mode._subfolder(tmp_path, bad)
