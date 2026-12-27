#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新仓库接入前的不可绕过门禁。

这个脚本只检查安装、发行包、工作树和新数据根，不访问网络，不写入知识资产。
通过后会在全新的 SOURCELORE_DATA_ROOT 写入一份小型 preflight manifest；正式
SourceLore CLI 随后才会在这个数据根创建 kb.db 并执行 intake。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_REQUIRED_VERSION = "0.1.0-beta.17"
RELEASES = {
    "0.1.0-beta.17": {"tag": "v0.1.0-beta.17", "sha256": "3ccf3b9043ee8e2fd65383f7b2c5ef353d53d0059d6ec67dd767259b66cce683"},
    "0.1.0-beta.18": {"tag": "v0.1.0-beta.18", "sha256": "7650703bc4a4029012e96bbd0fd36308014b297ae5e46e4cdb080643b4ef9509"},
    "0.1.0-beta.20": {"tag": "v0.1.0-beta.20", "sha256": "e9e296502e09f82844495a94435bd6e124657585df7cca329c407362a8c3b54b"},
    "0.1.0-beta.21": {"tag": "v0.1.0-beta.21", "sha256": None},
    "0.1.0-beta.22": {"tag": "v0.1.0-beta.22", "sha256": None},
    "0.1.0-beta.23": {"tag": "v0.1.0-beta.23", "sha256": None},
    "0.1.0-beta.24": {"tag": "v0.1.0-beta.24", "sha256": None},
    "0.1.0-beta.25": {"tag": "v0.1.0-beta.25", "sha256": None},
    "0.1.0-beta.26": {"tag": "v0.1.0-beta.26", "sha256": None},
}
# Backward-compatible aliases for beta17 tests/callers; new calls should pass --required-version.
EXPECTED_VERSION = DEFAULT_REQUIRED_VERSION
EXPECTED_TAG = RELEASES[DEFAULT_REQUIRED_VERSION]["tag"]
EXPECTED_ZIP_SHA256 = RELEASES[DEFAULT_REQUIRED_VERSION]["sha256"]
MANIFEST_NAME = ".sourcelore-intake-preflight.json"
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
REPO_ID_RE = re.compile(r"^[0-9]+$")


class PreflightError(RuntimeError):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _run(cmd: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, env=env, check=False)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _json_file(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - diagnostics
        raise PreflightError("INVALID_METADATA", f"无法读取 JSON：{path}: {exc}") from exc
    if not isinstance(value, dict):
        raise PreflightError("INVALID_METADATA", f"JSON 不是对象：{path}")
    return value


def check_zip(zip_path: Path, required_version: str = DEFAULT_REQUIRED_VERSION) -> dict[str, Any]:
    release = RELEASES.get(required_version)
    if release is None:
        raise PreflightError("VERSION_NOT_APPROVED", f"门禁不认识版本：{required_version}")
    expected_name = f"sourcelore-skill-v{required_version}.zip"
    expected_sha = release["sha256"]
    if not zip_path.is_file():
        raise PreflightError("RELEASE_ZIP_MISSING", f"ZIP 不存在：{zip_path}")
    if zip_path.name != expected_name:
        raise PreflightError("RELEASE_ZIP_NAME_MISMATCH", f"需要 {expected_name}，实际是 {zip_path.name}")
    actual = _sha256(zip_path)
    if expected_sha is not None and actual != expected_sha:
        raise PreflightError("RELEASE_ZIP_HASH_MISMATCH", f"ZIP SHA-256 不匹配：{actual}")
    sums = zip_path.parent / "SHA256SUMS.txt"
    if not sums.is_file():
        raise PreflightError("BETA17_SHA256SUMS_MISSING", f"缺少校验清单：{sums}")
    expected_from_sums = None
    for line in sums.read_text(encoding="utf-8").splitlines():
        fields = line.strip().split()
        if len(fields) >= 2 and fields[-1].lstrip("*") == zip_path.name:
            expected_from_sums = fields[0]
            break
    if not expected_from_sums or not re.fullmatch(r"[0-9a-f]{64}", expected_from_sums) or expected_from_sums != actual or (expected_sha and expected_from_sums != expected_sha):
        raise PreflightError("RELEASE_SHA256SUMS_MISMATCH", f"SHA256SUMS.txt 与 ZIP SHA-256 不一致：{expected_from_sums} != {actual}")
    try:
        with zipfile.ZipFile(zip_path) as archive:
            names = set(archive.namelist())
            info_name = "sourcelore/RELEASE_INFO.json"
            if info_name not in names or "sourcelore/install.py" not in names:
                raise PreflightError("BETA17_ZIP_INCOMPLETE", "ZIP 缺少 RELEASE_INFO.json 或 install.py")
            info = json.loads(archive.read(info_name).decode("utf-8"))
    except PreflightError:
        raise
    except Exception as exc:
        raise PreflightError("BETA17_ZIP_INVALID", f"ZIP 读取失败：{exc}") from exc
    if info.get("version") != required_version or info.get("tag") != release["tag"]:
        raise PreflightError("RELEASE_INFO_MISMATCH", f"ZIP 内 RELEASE_INFO 不是 {required_version}")
    return {"path": str(zip_path), "sha256": actual, "release_info": info, "verified": True}


def check_install(install_dir: Path, required_version: str = DEFAULT_REQUIRED_VERSION) -> dict[str, Any]:
    install_py = install_dir / "install.py"
    launcher = install_dir / "scripts" / "sourcelore.py"
    release_info_path = install_dir / "RELEASE_INFO.json"
    if not install_py.is_file() or not launcher.is_file() or not release_info_path.is_file():
        raise PreflightError("BETA17_INSTALL_INCOMPLETE", f"安装目录缺少必要文件：{install_dir}")
    info = _json_file(release_info_path)
    if info.get("version") != required_version or info.get("tag") != RELEASES.get(required_version, {}).get("tag"):
        raise PreflightError("INSTALL_VERSION_MISMATCH", f"安装目录 RELEASE_INFO 不是 {required_version}")
    env = os.environ.copy()
    env.pop("SOURCELORE_PROJECT_ROOT", None)
    version_run = _run([sys.executable, str(launcher), "--version"], env=env)
    if version_run.returncode != 0:
        raise PreflightError("BETA17_LAUNCHER_FAILED", version_run.stderr.strip() or version_run.stdout.strip())
    try:
        version = json.loads(version_run.stdout).get("skill_version")
    except Exception as exc:
        raise PreflightError("BETA17_LAUNCHER_INVALID", f"版本输出不是 JSON：{version_run.stdout!r}") from exc
    if version != required_version:
        raise PreflightError("LAUNCHER_VERSION_MISMATCH", f"安装 CLI={version!r}，需要 {required_version}")
    doctor = _run([
        sys.executable, str(install_py), "doctor", "--skill-dir", str(install_dir),
        "--json", "--expect-version", required_version,
    ], env=env)
    try:
        doctor_json = json.loads(doctor.stdout)
    except Exception as exc:
        raise PreflightError("BETA17_DOCTOR_INVALID", f"doctor 输出不是 JSON：{doctor.stdout!r}") from exc
    if doctor.returncode != 0 or doctor_json.get("ok") is not True or doctor_json.get("healthy") is not True:
        raise PreflightError("BETA17_DOCTOR_UNHEALTHY", json.dumps(doctor_json, ensure_ascii=False))
    return {
        "path": str(install_dir),
        "version": version,
        "doctor": doctor_json,
        "verified": True,
    }


def check_worktree(worktree: Path | None) -> dict[str, Any]:
    if worktree is None:
        return {"provided": False, "skipped": True, "reason": "未传入源码工作树；本次强制使用 clean install"}
    if not (worktree / ".git").exists() and not (worktree / ".git").is_file():
        raise PreflightError("WORKTREE_NOT_GIT", f"源码工作树不是 Git 仓库：{worktree}")
    status = _run(["git", "-C", str(worktree), "status", "--porcelain"])
    if status.returncode != 0:
        raise PreflightError("WORKTREE_STATUS_FAILED", status.stderr.strip())
    if status.stdout.strip():
        raise PreflightError("WORKTREE_DIRTY", "拒绝 dirty SourceLore 工作树：\n" + status.stdout[:4000])
    remote = _run(["git", "-C", str(worktree), "rev-list", "--left-right", "--count", "HEAD...origin/main"])
    if remote.returncode != 0:
        raise PreflightError("WORKTREE_REMOTE_UNAVAILABLE", remote.stderr.strip())
    fields = remote.stdout.split()
    if len(fields) != 2:
        raise PreflightError("WORKTREE_REMOTE_STATE_INVALID", remote.stdout.strip())
    ahead, behind = map(int, fields)
    if behind:
        raise PreflightError("WORKTREE_BEHIND_MAIN", f"工作树落后 origin/main {behind} 个提交；必须使用 clean beta17 install")
    return {"provided": True, "path": str(worktree), "ahead": ahead, "behind": behind, "clean": True}


def check_new_data_root(data_root: Path) -> Path:
    resolved = data_root.expanduser().resolve()
    if resolved.name == "kb.db" or resolved.suffix == ".db":
        raise PreflightError("DATA_ROOT_IS_DB", "--data-root 必须是目录，不是 kb.db 文件")
    if resolved.exists():
        entries = list(resolved.iterdir())
        if entries:
            raise PreflightError("DATA_ROOT_NOT_FRESH", f"新库数据根非空，拒绝复用：{resolved}")
    else:
        resolved.mkdir(parents=True, exist_ok=False)
    if (resolved / "kb.db").exists():
        raise PreflightError("DATA_ROOT_DB_EXISTS", f"拒绝复用已有 kb.db：{resolved / 'kb.db'}")
    env_root = os.environ.get("SOURCELORE_DATA_ROOT")
    if env_root and Path(env_root).expanduser().resolve() != resolved:
        raise PreflightError("DATA_ROOT_ENV_MISMATCH", f"SOURCELORE_DATA_ROOT 与 --data-root 不一致：{env_root} != {resolved}")
    return resolved


def check_identity(source_type: str, repository_url: str | None, repository_id: str | None, commit: str | None, site_url: str | None) -> dict[str, str]:
    if source_type == "github":
        if not repository_url or not repository_url.startswith("https://github.com/"):
            raise PreflightError("REPOSITORY_URL_INVALID", "GitHub 来源必须是 HTTPS GitHub URL")
        if not repository_id or not REPO_ID_RE.fullmatch(repository_id):
            raise PreflightError("REPOSITORY_ID_INVALID", "GitHub repository_id 必须是数字")
        if not commit or not COMMIT_RE.fullmatch(commit.lower()):
            raise PreflightError("COMMIT_INVALID", "GitHub 来源必须提供 40 位固定 Commit SHA")
        return {"source_type": "github", "repository_url": repository_url,
                "repository_id": repository_id, "commit_sha": commit.lower()}
    if source_type == "website":
        if not site_url or not site_url.startswith("https://"):
            raise PreflightError("SITE_URL_INVALID", "网站来源必须是 HTTPS URL")
        if repository_url or repository_id or commit:
            raise PreflightError("WEBSITE_GITHUB_FIELDS_FORBIDDEN", "网站来源不得伪造或混入 GitHub repository/Commit 字段")
        return {"source_type": "website", "site_url": site_url}
    raise PreflightError("SOURCE_TYPE_INVALID", f"不支持的来源类型：{source_type}")


def run(args: argparse.Namespace) -> dict[str, Any]:
    identity = check_identity(args.source_type, args.repository_url, args.repository_id, args.commit, args.site_url)
    zip_result = check_zip(Path(args.zip).expanduser().resolve(), args.required_version)
    install_result = check_install(Path(args.install_dir).expanduser().resolve(), args.required_version)
    worktree_result = check_worktree(Path(args.worktree).expanduser().resolve() if args.worktree else None)
    data_root = check_new_data_root(Path(args.data_root))
    manifest = {
        "schema": "sourcelore-intake-preflight/1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "cli_version": args.required_version,
        "zip": zip_result,
        "install": {"path": install_result["path"], "version": install_result["version"], "doctor_status": install_result["doctor"].get("status")},
        "worktree": worktree_result,
        "data_root": str(data_root),
        "identity": identity,
        "rules": {
            "fresh_data_root_required": True,
            "repository_and_commit_filters_required": True,
            "no_old_beta_fallback": True,
            "source_lore_data_not_uploaded": True,
        },
    }
    manifest_path = data_root / MANIFEST_NAME
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "state": "PREFLIGHT_PASSED", "manifest": str(manifest_path), **manifest, "network_requests": 0, "wrote_assets": 0}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="SourceLore beta17 新仓库接入前强制门禁")
    p.add_argument("--required-version", default=DEFAULT_REQUIRED_VERSION, choices=sorted(RELEASES), help="明确要求的已批准 Skill 版本；默认 beta17")
    p.add_argument("--install-dir", required=True, help="已批准版本安装目录（含 install.py、scripts/sourcelore.py）")
    p.add_argument("--zip", required=True, help="官方 beta17 ZIP；同目录必须有 SHA256SUMS.txt")
    p.add_argument("--data-root", required=True, help="全新、空的 SOURCELORE_DATA_ROOT 目录")
    p.add_argument("--source-type", choices=("github", "website"), default="github")
    p.add_argument("--repository-url")
    p.add_argument("--repository-id")
    p.add_argument("--commit", help="GitHub 来源的 40 位固定 Commit SHA")
    p.add_argument("--site-url", help="website 来源的 HTTPS URL；不得同时传 GitHub 字段")
    p.add_argument("--worktree", help="可选 SourceLore Git 工作树；dirty 或落后 origin/main 会拒绝")
    args = p.parse_args(argv)
    try:
        result = run(args)
    except PreflightError as exc:
        print(json.dumps({"ok": False, "state": "PREFLIGHT_FAILED", "error": exc.code, "detail": exc.detail, "network_requests": 0, "wrote_assets": 0}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
