#!/usr/bin/env python3
"""Regression tests for selecting the newest persisted repository snapshot."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for sub in ("src", "src/storage", "src/collector", "src/skill_interface"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from asset_models import AssetDraft
from content_capture import _pick_snapshot
from github_knowledge_extract import _tree_paths_from_snapshot
from knowledge_store import KnowledgeStore


RID = "1373676024"
COMMIT = "a" * 40


def snapshot_payload(*, status, count, paths):
    entries = [{"path": p, "type": "blob", "mode_kind": "file", "size": 1}
               for p in paths]
    return {
        "repository_id": RID,
        "commit_sha": COMMIT,
        "root_tree_sha": "b" * 40,
        "tree_query_ref": COMMIT,
        "retrieval_scope": "full_tree_enumeration",
        "completeness_status": status,
        "tree_entry_count": count,
        "blob_refs": [{"path": p, "blob_sha": "c" * 40, "mode_kind": "file"}
                      for p in paths],
        "tree_entries": entries,
        "tree_truncated_seen": False,
        "deep_walk_used": False,
        "collector_version": "test",
        "source_provider": "github",
        "manifest_version": 2,
    }


class CurrentSnapshotSelectionTests(unittest.TestCase):
    def test_capture_uses_current_complete_snapshot_over_old_partial(self):
        with tempfile.TemporaryDirectory() as td:
            store = KnowledgeStore(Path(td) / "kb.db", create=True)
            try:
                old = AssetDraft(
                    asset_type="repository_snapshot", logical_identity="SL-SNAP-OLD",
                    repository_id=RID,
                    payload=snapshot_payload(status="PARTIAL", count=2, paths=["README.md"]),
                )
                new = AssetDraft(
                    asset_type="repository_snapshot", logical_identity="SL-SNAP-NEW",
                    repository_id=RID,
                    payload=snapshot_payload(status="COMPLETE", count=3,
                                             paths=["README.md", "packages/core/package.json"]),
                )
                old_result = store.append_asset_and_advance(old, expected_version=None)
                new_result = store.append_asset_and_advance(new, expected_version=None)
                self.assertTrue(old_result["ok"])
                self.assertTrue(new_result["ok"])
                # Make ordering deterministic for this fixture: NEW is the newest pointer.
                store.conn.execute(
                    "UPDATE current_view SET updated_at='2026-12-24T23:00:00+0800' "
                    "WHERE current_asset_id=?", (new_result["asset_id"],))
                got = _pick_snapshot(store, RID, COMMIT)
                self.assertIsNotNone(got)
                self.assertEqual(got["asset_id"], new_result["asset_id"])
                self.assertEqual(got["payload"]["completeness_status"], "COMPLETE")
                self.assertEqual(got["payload"]["tree_entry_count"], 3)
            finally:
                store.close()

    def test_extract_paths_uses_current_complete_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            store = KnowledgeStore(Path(td) / "kb.db", create=True)
            try:
                old = AssetDraft(
                    asset_type="repository_snapshot", logical_identity="SL-SNAP-OLD",
                    repository_id=RID,
                    payload=snapshot_payload(status="PARTIAL", count=2, paths=["README.md"]),
                )
                new = AssetDraft(
                    asset_type="repository_snapshot", logical_identity="SL-SNAP-NEW",
                    repository_id=RID,
                    payload=snapshot_payload(status="COMPLETE", count=3,
                                             paths=["README.md", "packages/core/package.json"]),
                )
                store.append_asset_and_advance(old, expected_version=None)
                new_result = store.append_asset_and_advance(new, expected_version=None)
                store.conn.execute(
                    "UPDATE current_view SET updated_at='2026-12-24T23:00:00+0800' "
                    "WHERE current_asset_id=?", (new_result["asset_id"],))
                paths, status = _tree_paths_from_snapshot(store, RID, COMMIT)
                self.assertEqual(status, "COMPLETE")
                self.assertIn("packages/core/package.json", paths)
                self.assertEqual(len(paths), 2)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
