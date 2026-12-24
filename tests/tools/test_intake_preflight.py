#!/usr/bin/env python3
"""Preflight guard regression tests; all paths are temporary and local."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skill" / "sourcelore" / "scripts" / "intake_preflight.py"
ZIP = Path("/tmp/beta17-remote/sourcelore-skill-v0.1.0-beta.17.zip")
INSTALL = Path("/tmp/beta17-install/installed")
spec = importlib.util.spec_from_file_location("intake_preflight", SCRIPT)
assert spec and spec.loader
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


def run(*extra: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    args = [sys.executable, str(SCRIPT), "--install-dir", str(INSTALL), "--zip", str(ZIP),
            "--repository-url", "https://github.com/example/preflight-fixture",
            "--repository-id", "123456789", "--commit", "0123456789abcdef0123456789abcdef01234567"]
    args.extend(extra)
    return subprocess.run(args, text=True, capture_output=True, env=env or os.environ.copy())


def test_beta17_clean_install_and_new_data_root_passes() -> None:
    # The real beta17 ZIP/install are available on the release host and in the
    # local self-test. A clean CI checkout does not contain user-local assets.
    if not ZIP.is_file() or not INSTALL.is_dir():
        print("SKIP: real beta17 ZIP/install not present in this checkout")
        return
    with tempfile.TemporaryDirectory(prefix="sourcelore-preflight-") as tmp:
        root = Path(tmp) / "new-db"
        env = os.environ.copy()
        env.pop("SOURCELORE_DATA_ROOT", None)
        p = run("--data-root", str(root), env=env)
        assert p.returncode == 0, p.stdout + p.stderr
        result = json.loads(p.stdout)
        assert result["state"] == "PREFLIGHT_PASSED"
        assert result["cli_version"] == "0.1.0-beta.17"
        assert result["install"]["doctor_status"] == "ok"
        assert result["zip"]["sha256"] == preflight.EXPECTED_ZIP_SHA256
        assert result["identity"]["commit_sha"] == "0123456789abcdef0123456789abcdef01234567"
        assert (root / ".sourcelore-intake-preflight.json").is_file()
        assert not (root / "kb.db").exists()


def test_dirty_worktree_is_rejected() -> None:
    with tempfile.TemporaryDirectory(prefix="sourcelore-preflight-git-") as tmp:
        wt = Path(tmp) / "worktree"
        subprocess.run(["git", "init", "-q", str(wt)], check=True)
        subprocess.run(["git", "-C", str(wt), "config", "user.email", "test@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(wt), "config", "user.name", "test"], check=True)
        (wt / "file.txt").write_text("initial\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(wt), "add", "file.txt"], check=True)
        subprocess.run(["git", "-C", str(wt), "commit", "-qm", "fixture"], check=True)
        (wt / "file.txt").write_text("dirty\n", encoding="utf-8")
        try:
            preflight.check_worktree(wt)
        except preflight.PreflightError as exc:
            assert exc.code == "WORKTREE_DIRTY"
        else:
            raise AssertionError("dirty worktree was not rejected")


def test_website_identity_does_not_fabricate_github_fields() -> None:
    identity = preflight.check_identity("website", None, None, None, "https://openbot.run/news")
    assert identity == {"source_type": "website", "site_url": "https://openbot.run/news"}
    try:
        preflight.check_identity("website", "https://github.com/example/repo", "123", "0" * 40, "https://openbot.run/news")
    except preflight.PreflightError as exc:
        assert exc.code == "WEBSITE_GITHUB_FIELDS_FORBIDDEN"
    else:
        raise AssertionError("website accepted fabricated GitHub fields")


def test_existing_data_root_is_rejected() -> None:
    with tempfile.TemporaryDirectory(prefix="sourcelore-preflight-data-") as tmp:
        root = Path(tmp) / "old-db"
        root.mkdir()
        (root / "kb.db").write_bytes(b"old")
        try:
            preflight.check_new_data_root(root)
        except preflight.PreflightError as exc:
            assert exc.code == "DATA_ROOT_NOT_FRESH"
        else:
            raise AssertionError("existing data root was not rejected")


if __name__ == "__main__":
    test_beta17_clean_install_and_new_data_root_passes()
    test_dirty_worktree_is_rejected()
    test_existing_data_root_is_rejected()
    test_website_identity_does_not_fabricate_github_fields()
    print("test_intake_preflight: 4 passed")
