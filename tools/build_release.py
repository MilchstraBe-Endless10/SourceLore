#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a self-contained standalone Skill release ZIP + SHA-256 manifest.

The ZIP contains everything needed to run the Skill independently:
  sourcelore/SKILL.md, references/, scripts/, bundled src/, RELEASE_INFO.json
It never includes the knowledge database, captured third-party bytes, tokens,
local config, .venv, or any path/marker from the developer's machine.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Scripts inside the release ZIP that must be directly executable after unzip.
EXECUTABLE_RELEASE_FILES = frozenset({
    "scripts/sourcelore.py",
    "scripts/intake_preflight.py",
    "install.py",
})
EXECUTABLE_MODE = 0o755
REGULAR_MODE = 0o644


def _write_stage(dst: Path, data: bytes, *, executable: bool = False) -> None:
    """Write one staged file with an explicit, deterministic Unix mode."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    dst.chmod(EXECUTABLE_MODE if executable else REGULAR_MODE)


def _source_is_executable(src: Path, rel: str) -> bool:
    return rel in EXECUTABLE_RELEASE_FILES or bool(src.stat().st_mode & 0o111)


def read_version() -> str:
    for line in (ROOT / "src" / "skill_interface" / "version.py").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("RELEASE_VERSION") and "=" in s:
            return s.split("=", 1)[1].strip().strip('"\'')
    raise RuntimeError("RELEASE_VERSION not found")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(out_dir: Path) -> dict:
    version = read_version()
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sl-release-") as td:
        stage = Path(td) / "sourcelore"
        stage.mkdir()
        # Only ship reviewed Skill documents and the launcher, not unrelated local files.
        skill_src = ROOT / "skill" / "sourcelore"
        for rel in ("SKILL.md", "scripts/sourcelore.py", "references/commands.md",
                    "references/content-qa.md", "references/intake-verified-offline.md",
                    "references/intake-preflight.md",
                    "references/knowledge-schema.md", "references/safety.md", "references/websites.md",
                    "references/gitlab.md",
                    "references/sync-and-refresh.md", "references/release-and-finalization.md",
                    "references/product-acceptance.md", "scripts/intake_preflight.py"):
            src = skill_src / rel
            if src.resolve() != ROOT.resolve() / "skill" / "sourcelore" / rel:
                raise RuntimeError(f"not a regular release path: {rel}")
            dst = stage / rel
            _write_stage(dst, src.read_bytes(),
                         executable=_source_is_executable(src, rel))
        # Self-contained installer: a ZIP-only user can bootstrap without a clone.
        installer = ROOT / "tools" / "install.py"
        if not installer.is_file():
            raise RuntimeError("tools/install.py missing; cannot build standalone ZIP")
        marker = b"PACKAGED_VERSION = None  # filled from version.py"
        template = installer.read_bytes()
        if template.count(marker) != 1:
            raise RuntimeError("missing or ambiguous installer version placeholder")
        packaged_installer = template.replace(
            marker, b"PACKAGED_VERSION = " + repr(version).encode("ascii") + b"  # filled from version.py")
        _write_stage(stage / "install.py", packaged_installer, executable=True)
        # Legal documents required in every standalone release (MIT license + notices).
        for legal in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            p = ROOT / legal
            if not p.is_file():
                raise RuntimeError(f"{legal} missing; cannot build compliant release ZIP")
            _write_stage(stage / legal, p.read_bytes())
        # Self-contained program source (all of src/)
        bundle = stage / "_sourcelore_src" / "src"
        bundle.parent.mkdir(parents=True, exist_ok=True)
        for f in (ROOT / "src").rglob("*.py"):
            if f.is_symlink() or f.resolve() != ROOT.resolve() / f.relative_to(ROOT):
                raise RuntimeError("symlink in runtime release source")
            if f.is_file() and "__pycache__" not in f.parts:
                rel = f.relative_to(ROOT / "src")
                dst = bundle / rel
                _write_stage(dst, f.read_bytes(),
                             executable=bool(f.stat().st_mode & 0o111))
        # Release metadata embedded in the ZIP
        info = {
            "project": "SourceLore",
            "version": version,
            "tag": "v" + version,
            "install_mode": "self_contained",
            "project_root": "_sourcelore_src",
            "installer": "install.py",
            "installer_sha256": hashlib.sha256(packaged_installer).hexdigest(),
            "contains_user_data": False,
        }
        _write_stage(stage / "RELEASE_INFO.json",
                     (json.dumps(info, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

        import zipfile
        zip_path = out_dir / f"sourcelore-skill-v{version}.zip"
        if zip_path.exists():
            zip_path.unlink()
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(stage.rglob("*")):
                if f.is_file():
                    arcname = str(Path("sourcelore") / f.relative_to(stage))
                    zi = zipfile.ZipInfo.from_file(f, arcname)
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    # create_system=3 (UNIX): external_attr >> 16 holds st_mode.
                    zi.create_system = 3
                    mode = EXECUTABLE_MODE if (f.stat().st_mode & 0o111) else REGULAR_MODE
                    zi.external_attr = (0o100000 | mode) << 16
                    z.writestr(zi, f.read_bytes())
        digest = sha256(zip_path)

    manifest = {
        "version": version,
        "tag": "v" + version,
        "artifact": zip_path.name,
        "sha256": digest,
        "files": [p.name for p in out_dir.iterdir() if p.is_file()],
        "note": "Verify with: sha256sum -c SHA256SUMS.txt",
    }
    (out_dir / "SHA256SUMS.txt").write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")
    (out_dir / "RELEASE_INFO.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "zip": str(zip_path), "sha256": digest,
            "version": version, "out_dir": str(out_dir)}


def main():
    ap = argparse.ArgumentParser(prog="build_release.py")
    ap.add_argument("--out", default="dist", help="output directory")
    args = ap.parse_args()
    print(json.dumps(build(Path(args.out).expanduser()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
