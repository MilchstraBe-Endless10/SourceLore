#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回归：同一 Commit 保留旧 PARTIAL 与新 COMPLETE 快照时选当前快照。"""
import json
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for rel in ("src/collector", "src/skill_interface", "src/storage", "src/runtime"):
    path = str(ROOT / rel)
    if path not in sys.path:
        sys.path.insert(0, path)

from content_capture import _pick_snapshot
from github_client import DEFAULT_LIMITS
from github_knowledge_extract import _tree_paths_from_snapshot


class FakeStore:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE current_view (
                logical_identity TEXT, repository_id TEXT,
                current_asset_id TEXT, updated_at TEXT
            );
            CREATE TABLE index_rows (
                asset_id TEXT, asset_type TEXT, repository_id TEXT
            );
        """)
        self.assets = {}

    def add_snapshot(self, asset_id, logical_identity, payload, updated_at):
        self.assets[asset_id] = payload
        self.conn.execute(
            "INSERT INTO current_view VALUES (?,?,?,?)",
            (logical_identity, "repo", asset_id, updated_at),
        )
        self.conn.execute(
            "INSERT INTO index_rows VALUES (?,?,?)",
            (asset_id, "repository_snapshot", "repo"),
        )
        self.conn.commit()

    def get_asset(self, asset_id, *, verify=True):
        payload = self.assets.get(asset_id)
        if payload is None:
            return {"ok": False}
        return {"ok": True, "asset": {"payload": payload}}


class TestCurrentSnapshotSelection(unittest.TestCase):
    commit = "c" * 40

    def setUp(self):
        self.store = FakeStore()
        self.store.add_snapshot(
            "old", "SL-SNAP-old",
            {"commit_sha": self.commit, "completeness_status": "PARTIAL",
             "tree_entries": [{"path": "README.md", "type": "blob"}]},
            "2026-12-24T20:00:00+0800",
        )
        self.store.add_snapshot(
            "new", "SL-SNAP-new",
            {"commit_sha": self.commit, "completeness_status": "COMPLETE",
             "tree_entries": [
                 {"path": "README.md", "type": "blob"},
                 {"path": "packages/core/src/main.ts", "type": "blob"},
             ]},
            "2026-12-24T21:00:00+0800",
        )

    def test_tree_limit_allows_large_recursive_snapshot(self):
        self.assertEqual(DEFAULT_LIMITS["max_tree_entries"], 20000)

    def test_content_capture_uses_current_view_complete_snapshot(self):
        selected = _pick_snapshot(self.store, "repo", self.commit)
        self.assertIsNotNone(selected)
        self.assertEqual(selected["asset_id"], "new")
        self.assertEqual(selected["payload"]["completeness_status"], "COMPLETE")

    def test_relation_extractor_uses_current_view_complete_tree(self):
        paths, completeness = _tree_paths_from_snapshot(
            self.store, "repo", self.commit
        )
        self.assertEqual(completeness, "COMPLETE")
        self.assertIn("packages/core/src/main.ts", paths)


if __name__ == "__main__":
    unittest.main(verbosity=2)
