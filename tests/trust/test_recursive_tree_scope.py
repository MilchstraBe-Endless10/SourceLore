#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for recursive GitHub tree coverage (beta13).

The GitHub Trees API recursive response contains complete paths, while older
snapshot entries may retain depth=0 for compatibility.  Coverage must use the
path to distinguish a complete recursive tree from a root-only response.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "trust"))
sys.path.insert(0, str(ROOT / "src" / "views"))

import tree_scope
import repo_graph_derivation


def _github_recursive_snapshot_entries():
    """Build a 590-entry shape matching the ComfyArt recursive tree response."""
    entries = [{"type": "blob", "path": "README.md", "depth": 0}]
    entries.extend({"type": "tree", "path": f"dir-{i}", "depth": 0}
                   for i in range(28))
    entries.extend({"type": "blob", "path": f"dir-{i % 28}/file-{i}.md", "depth": 0}
                   for i in range(561))
    assert len(entries) == 590
    return entries


def test_recursive_590_entry_snapshot_is_complete():
    entries = _github_recursive_snapshot_entries()
    result = tree_scope.derive_tree_scope({
        "completeness_status": "COMPLETE",
        "deep_walk_used": False,
        "tree_truncated_seen": False,
        "tree_entries": entries,
    })
    assert result["scope"] == "COMPLETE"
    assert result["complete"] is True
    assert result["reason"] == "RECURSIVE_TREE_ENUMERATED"
    assert result["max_depth"] == 1


def test_root_only_snapshot_remains_root_only():
    result = tree_scope.derive_tree_scope({
        "completeness_status": "COMPLETE",
        "deep_walk_used": False,
        "tree_entries": [
            {"type": "blob", "path": "README.md"},
            {"type": "tree", "path": "src"},
        ],
    })
    assert result["scope"] == "ROOT_ONLY"
    assert result["complete"] is False


def test_graph_uses_path_depth_when_entry_depth_is_zero():
    entries = _github_recursive_snapshot_entries()
    graph = repo_graph_derivation.derive_repo_graph(
        repository_id="1417980343",
        commit_sha="405be7cef79921e84d852fe871d7a2c9267dbdf4",
        tree_entries=entries,
        claim_rows=[],
        tree_coverage=[{"completeness_status": "COMPLETE"}],
    )
    assert graph["completeness"]["tree_status"] == "COMPLETE"
    assert graph["completeness"]["tree_entry_count"] == 590
    assert graph["completeness"]["tree_max_depth"] == 1

if __name__ == "__main__":
    test_recursive_590_entry_snapshot_is_complete()
    test_root_only_snapshot_remains_root_only()
    test_graph_uses_path_depth_when_entry_depth_is_zero()
    print("recursive tree coverage regression: 3/3 passed")
