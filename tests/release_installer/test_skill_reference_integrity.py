"""SKILL.md 引用的 references 必须真实存在且进入发布打包清单。

回归背景（beta23）：SKILL.md 的「强制持久交接协议」引用了
release-and-finalization.md 与 product-acceptance.md，但两份文件既不在
工程检出也不在 build_release.py 的打包清单里，发布 ZIP 中的安装态 Skill
一读交接协议就会撞到缺失引用。
"""
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = REPO_ROOT / "skill" / "sourcelore"
BUILD_RELEASE = REPO_ROOT / "tools" / "build_release.py"


class SkillReferenceIntegrityTest(unittest.TestCase):
    def test_every_referenced_reference_exists_in_checkout(self):
        skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        refs = set(re.findall(r"references/[a-z0-9-]+\.md", skill_md))
        self.assertTrue(refs, "SKILL.md should reference at least one references/*.md")
        missing = [r for r in sorted(refs) if not (SKILL_DIR / r).is_file()]
        self.assertEqual(missing, [], f"SKILL.md 引用但工程检出不存在的文件: {missing}")

    def test_every_checkout_reference_is_in_build_manifest(self):
        manifest_src = BUILD_RELEASE.read_text(encoding="utf-8")
        checkout_refs = sorted(
            p.name for p in (SKILL_DIR / "references").glob("*.md")
        )
        self.assertTrue(checkout_refs, "references 目录不应为空")
        not_packed = [
            name
            for name in checkout_refs
            if f"references/{name}" not in manifest_src
        ]
        self.assertEqual(
            not_packed,
            [],
            f"存在于工程检出但未列入 build_release.py 打包清单: {not_packed}",
        )


if __name__ == "__main__":
    unittest.main()
