#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布 ZIP 的可执行位回归测试（beta25）。

beta24 的 ZIP 内 sourcelore/scripts/sourcelore.py 权限为 0644：
build_release.py 用 dst.write_bytes() 把文件写进 stage（受 umask 影响为 0644），
再 zipfile.ZipFile.write() 打包，ZIP Unix external_attr 继承了 0644，
Feishu 首次以 python3 scripts/sourcelore.py 或 spawn 启动时可能 PermissionError。
本测试锁死 ZIP 内权限、解压后权限及安装后的权限。
"""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_release  # noqa: E402

LAUNCHER_MEMBER = "sourcelore/scripts/sourcelore.py"
EXECUTABLE_MEMBERS = (
    LAUNCHER_MEMBER,
    "sourcelore/scripts/intake_preflight.py",
    "sourcelore/install.py",
)
REGULAR_MEMBERS = (
    "sourcelore/SKILL.md",
    "sourcelore/RELEASE_INFO.json",
    "sourcelore/_sourcelore_src/src/skill_interface/cli.py",
)


def _mode(p: Path) -> int:
    return stat.S_IMODE(p.stat().st_mode)


def _run(args, env=None, timeout=90):
    e = dict(os.environ)
    e.pop("SOURCELORE_PROJECT_ROOT", None)
    e.pop("SOURCELORE_SKILL_DIR", None)
    if env:
        e.update(env)
    return subprocess.run(args, capture_output=True, text=True, env=e, timeout=timeout)


class ReleaseExecutablePermissionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="sl-exec-perm-"))
        cls.build_result = build_release.build(cls.tmp / "dist")
        cls.zip = Path(cls.build_result["zip"])
        cls.assertTrue(cls.zip.is_file(), "build_release.build() must create the release ZIP")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _zip_mode(self, member: str) -> int:
        with zipfile.ZipFile(self.zip) as z:
            info = z.getinfo(member)
            self.assertEqual(info.create_system, 3, "ZIP must record UNIX st_mode")
            return (info.external_attr >> 16) & 0o777

    def test_zip_launcher_external_attr_is_0755(self):
        self.assertEqual(self._zip_mode(LAUNCHER_MEMBER), 0o755)

    def test_zip_executable_and_regular_modes(self):
        for member in EXECUTABLE_MEMBERS:
            self.assertEqual(self._zip_mode(member), 0o755, member)
        for member in REGULAR_MEMBERS:
            self.assertEqual(self._zip_mode(member), 0o644, member)

    @unittest.skipUnless(shutil.which("unzip"), "requires Info-ZIP unzip to honor Unix modes")
    def test_unzip_restores_executable_permission_and_launcher_runs(self):
        extracted = self.tmp / "unzipped"
        extracted.mkdir(exist_ok=True)
        r = _run(["unzip", "-q", str(self.zip), "-d", str(extracted)])
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        skill_dir = extracted / "sourcelore"
        launcher = skill_dir / "scripts" / "sourcelore.py"
        self.assertEqual(_mode(launcher), 0o755)
        for rel in ("scripts/intake_preflight.py", "install.py"):
            self.assertEqual(_mode(skill_dir / rel), 0o755, rel)
        # Direct shebang invocation, no chmod workaround.
        env = {"SOURCELORE_PROJECT_ROOT": str(skill_dir / "_sourcelore_src"),
               "HOME": str(self.tmp / "empty-home")}
        v = _run([str(launcher), "--version"], env=env)
        self.assertEqual(v.returncode, 0, v.stderr + v.stdout)
        self.assertIn("skill_version", v.stdout)
        # Feishu config-check must not raise PermissionError; missing credentials
        # produce CREDENTIALS_MISSING, which is expected in an isolated HOME.
        fc = _run([sys.executable, str(launcher), "feishu", "config-check"], env=env)
        self.assertNotIn("PermissionError", fc.stderr + fc.stdout)
        self.assertNotIn("Permission denied", fc.stderr + fc.stdout)
        self.assertIn("CREDENTIALS_MISSING", fc.stdout + fc.stderr)

    def test_installer_install_and_update_keep_launcher_0755(self):
        installer = ROOT / "tools" / "install.py"
        dest = self.tmp / "installed"
        env = {"SOURCELORE_DATA_ROOT": str(self.tmp / "data")}
        r = _run([sys.executable, str(installer), "install", "--zip", str(self.zip),
                  "--skill-dir", str(dest)], env=env)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        launcher = dest / "scripts" / "sourcelore.py"
        self.assertEqual(_mode(launcher), 0o755)
        launcher.chmod(0o644)
        u = _run([sys.executable, str(installer), "update", "--zip", str(self.zip),
                  "--skill-dir", str(dest)], env=env)
        self.assertEqual(u.returncode, 0, u.stderr + u.stdout)
        self.assertEqual(_mode(launcher), 0o755)

    def test_installer_from_checkout_repairs_0644_launcher(self):
        # Even an old checkout/ZIP with a 0644 launcher must end up 0755 after install.
        src = self.tmp / "source-checkout"
        for name in ("skill", "src", "tools"):
            shutil.copytree(ROOT / name, src / name)
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            shutil.copyfile(ROOT / name, src / name)
        (src / "skill" / "sourcelore" / "scripts" / "sourcelore.py").chmod(0o644)
        dest = self.tmp / "installed-from-checkout"
        r = _run([sys.executable, str(ROOT / "tools" / "install.py"), "install",
                  "--source", str(src), "--skill-dir", str(dest)],
                 env={"SOURCELORE_DATA_ROOT": str(self.tmp / "data2")})
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(_mode(dest / "scripts" / "sourcelore.py"), 0o755)


if __name__ == "__main__":
    unittest.main(verbosity=2)
