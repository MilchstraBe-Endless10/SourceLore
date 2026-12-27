#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""assets.commit_sha must fall back to payload commit_sha / evidence_refs."""
import sys, tempfile, shutil, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "storage"))

from asset_models import AssetDraft
from knowledge_store import KnowledgeStore


class TestAssetsCommitShaFallback(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kb_commit_"))
        self.db = str(self.tmp / "kb.db")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_payload_commit_sha_populates_assets_column(self):
        sha = "a" * 40
        with KnowledgeStore(self.db) as ks:
            r = ks.append_asset_and_advance(AssetDraft(
                asset_type="capability_record", logical_identity="LI-COMMIT",
                repository_id="repo-a", payload={"commit_sha": sha}),
                expected_version=None)
            self.assertTrue(r["ok"])
            row = ks.conn.execute(
                "SELECT commit_sha FROM assets WHERE asset_id=?",
                (r["asset_id"],)).fetchone()
            self.assertEqual(row["commit_sha"], sha)
            idx = ks.conn.execute(
                "SELECT commit_sha FROM index_rows WHERE asset_id=?",
                (r["asset_id"],)).fetchone()
            self.assertEqual(idx["commit_sha"], sha)

    def test_evidence_refs_commit_sha_populates_assets_column(self):
        sha = "b" * 40
        with KnowledgeStore(self.db) as ks:
            r = ks.append_asset_and_advance(AssetDraft(
                asset_type="capability_record", logical_identity="LI-REFS",
                repository_id="repo-a",
                payload={"evidence_refs": [{"commit_sha": sha}]}),
                expected_version=None)
            self.assertTrue(r["ok"])
            row = ks.conn.execute(
                "SELECT commit_sha FROM assets WHERE asset_id=?",
                (r["asset_id"],)).fetchone()
            self.assertEqual(row["commit_sha"], sha)


if __name__ == "__main__":
    unittest.main()
