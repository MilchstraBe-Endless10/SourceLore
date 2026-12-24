#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for project-level dependency questions.

These questions are text-evidence questions, not graph-entity lookups.  The
tests use a synthetic in-memory answer and an empty graph so that they verify
the routing contract without reading or changing a real knowledge base.
"""
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

WT = str(Path(__file__).resolve().parents[2])
for sub in ("skill_interface", "views", "trust", "storage", "content_persistence",
            "models", "source_analysis"):
    p = str(Path(WT) / "src" / sub)
    if p not in sys.path:
        sys.path.insert(0, p)
sys.path.insert(0, str(Path(WT) / "src"))

import deep_answer as DA


RID = "test-repo"
COMMIT = "test-commit"


def _base(proposition, *, body=""):
    return {
        "ok": True,
        "repository_id": RID,
        "commit_sha": COMMIT,
        "intent": "architecture",
        "blocks": ([{"body": body}] if body else []),
        "semantic_knowledge": {"propositions": [proposition]},
        "supplement_sources": [],
    }


def _prop(*, kind="architecture", subject="依赖 技术栈",
          proposition="文档描述依赖和技术栈。", evidence=True):
    return {
        "knowledge_kind": kind,
        "subject": subject,
        "proposition": proposition,
        "evidence": ([{"file_path": "README.md"}] if evidence else []),
    }


class DependencyRoutingTests(unittest.TestCase):
    def run_question(self, question, base, *, graph_nodes=None):
        with tempfile.TemporaryDirectory() as td:
            graph_path = (Path(td) / "派生视图" / RID / COMMIT / "code-graph.json")
            graph_path.parent.mkdir(parents=True)
            graph_path.write_text(json.dumps({
                "repository_id": RID, "commit_sha": COMMIT,
                "nodes": graph_nodes or [], "edges": [],
            }), encoding="utf-8")
            fake_ka = types.ModuleType("knowledge_answer")
            fake_ka.answer = lambda **_: base
            with patch.dict(sys.modules, {"knowledge_answer": fake_ka}):
                return DA.deep_answer(repository_id=RID, question=question,
                                      data_root=td, commit_sha=COMMIT)

    def test_architecture_proposition_answers_generic_dependency_question(self):
        r = self.run_question("依赖关系是什么", _base(_prop()))
        self.assertEqual(r["query_status"], "ANSWERED_TEXT_ONLY")
        self.assertEqual(r["graph_query_status"], "ENTITY_NOT_LOCATED")
        self.assertFalse(r["graph_results"])

    def test_install_configuration_answers_environment_question(self):
        p = _prop(kind="install_configuration", subject="安装 构建 部署 配置",
                  proposition="文档描述安装、构建、部署和配置。")
        r = self.run_question("安装依赖和运行环境是什么", _base(p))
        self.assertEqual(r["query_status"], "ANSWERED_TEXT_ONLY")
        self.assertEqual(r["graph_query_status"], "ENTITY_NOT_LOCATED")

    def test_documented_product_label_is_not_a_graph_entity(self):
        r = self.run_question(
            "Tobs 依赖哪些软件",
            _base(_prop(), body="Tobs is the documented project name."),
        )
        self.assertEqual(r["query_status"], "ANSWERED_TEXT_ONLY")
        self.assertEqual(r["graph_query_status"], "ENTITY_NOT_LOCATED")

    def test_unresolved_file_is_not_given_project_level_text_fallback(self):
        r = self.run_question("src/ghost.js 的静态依赖", _base(_prop()))
        self.assertEqual(r["query_status"], "ENTITY_NOT_LOCATED")
        self.assertFalse(r["graph_results"])

    def test_general_architecture_question_ignores_incidental_graph_vocabulary(self):
        # ``Client`` is both a normal architecture term and an ambiguous
        # basename in this synthetic graph.  A general architecture question
        # must answer from text evidence, not route the word into graph
        # resolution and report a false ENTITY_AMBIGUOUS.
        graph_nodes = [
            {"id": "client-a", "node_type": "file",
             "path": "vendor/a/Client"},
            {"id": "client-b", "node_type": "file",
             "path": "vendor/b/Client"},
        ]
        r = self.run_question(
            "运行时架构与 Host/Client/Plugin 边界是什么？",
            _base(_prop()), graph_nodes=graph_nodes)
        self.assertEqual(r["base_intent"], "architecture")
        self.assertEqual(r["query_status"], "ANSWERED_TEXT_ONLY")
        self.assertEqual(r["resolved_entities"], [])
        self.assertEqual(r["ambiguous_entities_blocked"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
