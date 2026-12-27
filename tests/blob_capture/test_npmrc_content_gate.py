#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""".npmrc is conditionally allowed only when content is safe boolean config."""
import sys, tempfile, shutil, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for name in ("storage", "collector", "content", "content_persistence", "skill_interface"):
    p = ROOT / "src" / name
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

from knowledge_store import KnowledgeStore
import content_acquisition_policy as POL
import content_ingest_coordinator as CIC
import blob_fetcher as BF


class TestNpmrcContentGate(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="npmrc_"))
        self.db = self.tmp / "kb.db"
        self.ks = KnowledgeStore(str(self.db))

    def tearDown(self):
        try:
            self.ks.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _ingest(self, raw):
        return CIC.ingest_captured_blob(
            self.ks, data_root=self.tmp, repository_id="repo-a",
            commit_sha="a" * 40, source_snapshot_id="SL-A-SNAP",
            file_path=".npmrc", git_blob_oid=BF.git_blob_oid(raw),
            git_object_format="sha1", raw=raw,
            source_declared_size=len(raw),
            acquisition_policy="ALLOW", acquisition_policy_ref="AUTHORIZED",
            provenance_level="AUTHORIZED_REMOTE_SOURCE")

    def test_safe_npmrc_allowed(self):
        raw = b"legacy-peer-deps=true\n"
        self.assertFalse(POL.path_is_safe(".npmrc"))
        self.assertTrue(POL.path_is_safe(".npmrc", allow_conditional=True))
        self.assertTrue(POL.npmrc_content_is_safe(raw))
        ing = self._ingest(raw)
        self.assertTrue(ing["ok"])

    def test_unsafe_npmrc_blocked(self):
        raw = b"//registry.npmjs.org/:_authToken=secret\n"
        self.assertFalse(POL.npmrc_content_is_safe(raw))
        ing = self._ingest(raw)
        self.assertFalse(ing["ok"])
        self.assertEqual(ing["error"], "CONTENT_SECRET_BLOCKED")
        row = self.ks.conn.execute(
            "SELECT count(*) FROM assets WHERE asset_type='captured_blob_content'"
        ).fetchone()
        self.assertEqual(row[0], 0)


if __name__ == "__main__":
    unittest.main()
