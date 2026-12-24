#!/usr/bin/env python3
"""Verify the complete SourceLore release closure.

This checker deliberately validates software artifacts only. It never reads or
uploads the user's knowledge database, captured blobs, credentials, or local
configuration. ``local`` checks a freshly built ``dist`` directory. ``remote``
reads one published GitHub Release, downloads its three public release assets
into a temporary directory, and repeats the local artifact and installer checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

FORBIDDEN_PARTS = ("kb.db", "upstreams/", ".venv/", "__pycache__/")
RELEASE_INFO = "RELEASE_INFO.json"
CHECKSUMS = "SHA256SUMS.txt"


def fail(message: str) -> "NoReturn":
    raise SystemExit(f"RELEASE_ACCEPTANCE_FAILED: {message}")


def run(command: list[str], *, cwd: Path | None = None) -> str:
    proc = subprocess.run(command, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode:
        fail(f"command failed ({proc.returncode}): {' '.join(command)}\n{proc.stdout}")
    return proc.stdout


def expected_from_version(path: Path) -> tuple[str, str]:
    text = path.read_text(encoding="utf-8")
    match = re.search(r'RELEASE_VERSION\s*=\s*["\']([^"\']+)', text)
    if not match:
        fail(f"RELEASE_VERSION missing from {path}")
    version = match.group(1)
    return version, f"v{version}"


def load_info(dist: Path, expected_version: str | None) -> tuple[dict, Path]:
    info_path = dist / RELEASE_INFO
    sums_path = dist / CHECKSUMS
    if not info_path.is_file() or not sums_path.is_file():
        fail(f"dist must contain {RELEASE_INFO} and {CHECKSUMS}: {dist}")
    try:
        info = json.loads(info_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(f"invalid RELEASE_INFO.json: {exc}")
    version = info.get("version")
    tag = info.get("tag")
    artifact = info.get("artifact")
    if not isinstance(version, str) or not isinstance(tag, str) or not isinstance(artifact, str):
        fail("RELEASE_INFO.json lacks version/tag/artifact")
    if expected_version and version != expected_version:
        fail(f"artifact version {version!r} != expected {expected_version!r}")
    if tag != f"v{version}":
        fail(f"tag {tag!r} is not v{version}")
    zip_path = dist / artifact
    if not zip_path.is_file():
        fail(f"artifact is missing: {zip_path}")
    expected_hash = info.get("sha256")
    actual_hash = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    if expected_hash != actual_hash:
        fail(f"RELEASE_INFO sha256 {expected_hash!r} != actual {actual_hash}")
    checksum_lines = sums_path.read_text(encoding="utf-8").splitlines()
    expected_line = f"{actual_hash}  {artifact}"
    if expected_line not in checksum_lines:
        fail(f"SHA256SUMS.txt does not contain {expected_line}")
    return info, zip_path


def inspect_zip(zip_path: Path, expected_version: str) -> None:
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        for name in names:
            normalized = name.replace("\\", "/")
            if any(part in normalized for part in FORBIDDEN_PARTS):
                fail(f"forbidden user-data path in ZIP: {name}")
        info_name = next((n for n in names if n.endswith(f"/{RELEASE_INFO}")), None)
        installer = next((n for n in names if n.endswith("/install.py")), None)
        launcher = next((n for n in names if n.endswith("/scripts/sourcelore.py")), None)
        if not info_name or not installer or not launcher:
            fail("ZIP is not self-contained: RELEASE_INFO/install.py/launcher missing")
        embedded = json.loads(archive.read(info_name).decode("utf-8"))
        if embedded.get("version") != expected_version:
            fail(f"embedded version {embedded.get('version')!r} != {expected_version!r}")


def verify_installer(zip_path: Path, expected_version: str) -> None:
    with tempfile.TemporaryDirectory(prefix="sourcelore-release-acceptance-") as tmp:
        root = Path(tmp)
        extracted = root / "extracted"
        extracted.mkdir()
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(extracted)
        skill = next(extracted.glob("*/install.py"), None)
        if skill is None:
            fail("extracted ZIP has no install.py")
        install_dir = root / "installed"
        run([sys.executable, str(skill), "install", "--skill-dir", str(install_dir), "--zip", str(zip_path)])
        launcher = install_dir / "scripts" / "sourcelore.py"
        version_json = run([sys.executable, str(launcher), "--version"])
        if json.loads(version_json).get("skill_version") != expected_version:
            fail(f"installed launcher version mismatch: {version_json}")
        doctor = json.loads(run([sys.executable, str(skill), "doctor", "--skill-dir", str(install_dir), "--json"]))
        if not doctor.get("ok") or doctor.get("launcher_version") != expected_version:
            fail(f"installed doctor did not accept release: {doctor}")


def verify_local(dist: Path, expected_version: str | None) -> dict:
    info, zip_path = load_info(dist, expected_version)
    inspect_zip(zip_path, info["version"])
    verify_installer(zip_path, info["version"])
    return {"version": info["version"], "tag": info["tag"], "artifact": info["artifact"], "sha256": info["sha256"]}


def http_json(url: str, token: str) -> object:
    last: Exception | None = None
    for attempt in range(3):
        try:
            result = subprocess.run(
                ["curl", "--fail", "--silent", "--show-error", "--retry", "3",
                 "-H", f"Authorization: Bearer {token}",
                 "-H", "Accept: application/vnd.github+json",
                 "-H", "X-GitHub-Api-Version: 2022-11-28", url],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            return json.loads(result.stdout.decode("utf-8"))
        except (subprocess.CalledProcessError, json.JSONDecodeError, OSError) as exc:
            last = exc
            if attempt < 2:
                time.sleep(1 + attempt)
    fail(f"GitHub API request failed for {url}: {last}")


class _StripAuthOnExternalRedirect(urllib.request.HTTPRedirectHandler):
    """Keep the GitHub API token on api.github.com, never on asset hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and urllib.parse.urlsplit(newurl).hostname != "api.github.com":
            redirected.headers.pop("Authorization", None)
            redirected.unredirected_hdrs.pop("Authorization", None)
        return redirected


def http_bytes(url: str, token: str) -> bytes:
    # GitHub sends an API asset request through a temporary external redirect.
    # Resolve that redirect with the token, then download the signed URL without
    # forwarding the token to the asset host.
    with tempfile.TemporaryDirectory(prefix="sourcelore-release-download-") as tmp:
        headers = Path(tmp) / "headers.txt"
        probe = subprocess.run(
            ["curl", "--silent", "--show-error", "--dump-header", str(headers),
             "--output", os.devnull, "--max-redirs", "0",
             "-H", f"Authorization: Bearer {token}",
             "-H", "Accept: application/octet-stream", url],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        location = None
        if headers.is_file():
            for line in headers.read_text(encoding="iso-8859-1").splitlines():
                if line.lower().startswith("location:"):
                    location = line.split(":", 1)[1].strip()
        target = location or url
        command = ["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "3", target]
        if not location:
            command[1:1] = ["-H", f"Authorization: Bearer {token}", "-H", "Accept: application/octet-stream"]
        try:
            result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            return result.stdout
        except (subprocess.CalledProcessError, OSError) as exc:
            fail(f"GitHub asset download failed for {url}: {exc}")


def verify_remote(repo: str, tag: str, token: str) -> dict:
    release = http_json(f"https://api.github.com/repos/{repo}/releases/tags/{tag}", token)
    if not isinstance(release, dict):
        fail("GitHub release response is not an object")
    if release.get("draft") is not False:
        fail(f"release is not published: draft={release.get('draft')!r}")
    # Owner-approved visible Latest releases are explicit exceptions to the
    # default beta/rc/alpha prerelease policy. Keep this list synchronized
    # with .github/workflows/release.yml and the version ledger.
    non_prerelease_tags = {"v0.1.0-beta.7", "v0.1.0-beta.15"}
    current_latest_tag = "v0.1.0-beta.15"
    latest_expected = tag == current_latest_tag
    prerelease_expected = tag not in non_prerelease_tags and bool(re.search(r"-(beta|rc|alpha)\.", tag))
    if release.get("prerelease") is not prerelease_expected:
        fail(f"prerelease policy mismatch: {release.get('prerelease')!r} != {prerelease_expected!r}")
    assets = {asset.get("name"): asset for asset in release.get("assets", []) if isinstance(asset, dict)}
    required = {RELEASE_INFO, CHECKSUMS}
    info_asset = next((name for name in assets if name.startswith("sourcelore-skill-") and name.endswith(".zip")), None)
    if info_asset:
        required.add(info_asset)
    if not required.issubset(assets):
        fail(f"release assets missing: required={sorted(required)} actual={sorted(assets)}")
    with tempfile.TemporaryDirectory(prefix="sourcelore-remote-release-") as tmp:
        dist = Path(tmp)
        for name in required:
            (dist / name).write_bytes(http_bytes(assets[name]["browser_download_url"], token))
        result = verify_local(dist, tag.removeprefix("v"))
    if latest_expected:
        latest = http_json(f"https://api.github.com/repos/{repo}/releases/latest", token)
        if not isinstance(latest, dict) or latest.get("tag_name") != tag or latest.get("prerelease") is not False:
            fail(f"latest endpoint mismatch: {latest}")
    return {**result, "release_url": release.get("html_url"), "prerelease": release.get("prerelease"), "latest": latest_expected}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    local = sub.add_parser("local")
    local.add_argument("--dist", type=Path, required=True)
    local.add_argument("--expected-version")
    remote = sub.add_parser("remote")
    remote.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    remote.add_argument("--tag", default=os.environ.get("GITHUB_REF_NAME"))
    remote.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"))
    args = parser.parse_args()
    if args.mode == "local":
        if args.expected_version is None:
            args.expected_version, _ = expected_from_version(Path("src/skill_interface/version.py"))
        result = verify_local(args.dist, args.expected_version)
    else:
        if not args.repo or not args.tag or not args.token:
            fail("remote mode requires --repo, --tag and GITHUB_TOKEN")
        result = verify_remote(args.repo, args.tag, args.token)
    print(json.dumps({"ok": True, **result}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
