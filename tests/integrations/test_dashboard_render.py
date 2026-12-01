#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EXT-FEISHU-03/看板 单元测试：指标聚合 + HTML/SVG 渲染（零网络、零飞书额度）。

最重要的断言是合规那条：
    看板里绝不能出现命题正文或证据原文（ext-feishu-schema.json 的 dashboard.note）。
"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "integrations"))

import dashboard_render as DR  # noqa: E402

CST = timezone(timedelta(hours=8))
SECRET_BODY = "绝密正文SHOULDNTPUBLISH"
SECRET_PATH = "/mnt/Server_Data_Center/secret/evidence.rs"


def make_props() -> list[dict]:
    return [
        {"proposition_id": "SL-SEM-a", "repository_id": "1",
         "subject": "构建/配置", "knowledge_kind": "install_configuration",
         "support_level": "PARTIALLY_SUPPORTED", "verification_status": "verified",
         "coverage_state": "PARTIALLY_ANSWERABLE",
         "source_category": "documentation_self_report",
         "distribution_allowed": True, "copy_permitted": True,
         "proposition": SECRET_BODY, "limitations": [SECRET_BODY],
         "evidence": [{"file_path": SECRET_PATH, "heading": SECRET_BODY}]},
        {"proposition_id": "SL-SEM-b", "repository_id": "1",
         "subject": "网络与 sSf", "knowledge_kind": "architecture",
         "support_level": "PARTIALLY_SUPPORTED", "verification_status": "insufficient_evidence",
         "coverage_state": "PARTIALLY_ANSWERABLE",
         "source_category": "unverified",
         "distribution_allowed": False, "copy_permitted": False,
         "proposition": SECRET_BODY, "evidence": []},
        {"proposition_id": "SL-SEM-c", "repository_id": "2",
         "subject": "依赖", "knowledge_kind": "dependency",
         "support_level": "FULLY_SUPPORTED", "verification_status": "verified",
         "coverage_state": "ANSWERABLE",
         "source_category": "source_code_evidence",
         "distribution_allowed": True, "copy_permitted": True,
         "proposition": SECRET_BODY, "evidence": [{"file_path": SECRET_PATH}]},
    ]


class StubReader:
    def __init__(self, props=None, fail_repo=None):
        self.props = props if props is not None else make_props()
        self.fail_repo = fail_repo

    def list_repositories(self):
        return [
            {"repository_id": "1", "repository": "org/one", "knowledge_state": "HAS_KNOWLEDGE",
             "fact_count": 10, "claim_count": 3, "verification_count": 2,
             "commits": ["aaa", "bbb"]},
            {"repository_id": "2", "repository": "org/two", "knowledge_state": "HAS_KNOWLEDGE",
             "fact_count": 5, "claim_count": 1, "verification_count": 1,
             "commits": ["ccc"]},
        ]

    def semantic_query(self, rid):
        if self.fail_repo and rid == self.fail_repo:
            raise RuntimeError("boom")
        return [p for p in self.props if p["repository_id"] == rid]


class TestCollect(unittest.TestCase):
    def setUp(self):
        self.m = DR.collect_metrics(StubReader(), now=datetime(2026, 12, 1, 12, 0, tzinfo=CST))

    def test_kpis(self):
        k = self.m["kpi"]
        self.assertEqual(k["repositories"], 2)
        self.assertEqual(k["propositions"], 3)
        self.assertEqual(k["facts"], 15)
        self.assertEqual(k["snapshots"], 3)
        self.assertEqual(k["granted_body"], 2)      # a(自述+授权) 与 c(源码)
        self.assertEqual(k["denied_body"], 1)       # b 是 unverified
        self.assertEqual(k["pending_tasks"], 1)

    def test_tiers(self):
        t = self.m["distribution"]["tiers"]
        self.assertEqual(t["public"], 1)
        self.assertEqual(t["org_internal"], 1)
        self.assertEqual(t["deny"], 1)

    def test_category_counters(self):
        self.assertEqual(self.m["source_category"]["documentation_self_report"], 1)
        self.assertEqual(self.m["source_category"]["unverified"], 1)
        self.assertEqual(self.m["knowledge_kind"]["dependency"], 1)

    def test_evidence_histogram(self):
        h = self.m["evidence_histogram"]
        self.assertEqual(h.get("1"), 2)
        self.assertEqual(h.get("0"), 1)

    def test_deterministic_output(self):
        other = DR.collect_metrics(StubReader(), now=datetime(2026, 12, 1, 12, 0, tzinfo=CST))
        self.assertEqual(json.dumps(self.m, sort_keys=True, ensure_ascii=False),
                         json.dumps(other, sort_keys=True, ensure_ascii=False))

    def test_read_error_is_isolated(self):
        m = DR.collect_metrics(StubReader(fail_repo="2"),
                              now=datetime(2026, 12, 1, 12, 0, tzinfo=CST))
        self.assertEqual(m["kpi"]["read_errors"], 1)
        self.assertEqual(m["kpi"]["propositions"], 2)   # 其它仓库照常统计

    def test_projection_state_optional(self):
        m = DR.collect_metrics(StubReader(), feishu_state={"app_token": "X",
                                                          "tables": {"a": "t"}, "phase": "DONE"},
                              now=datetime(2026, 12, 1, 12, 0, tzinfo=CST))
        self.assertEqual(m["projection"]["app_token"], "X")
        self.assertNotIn("projection", DR.collect_metrics(
            StubReader(), now=datetime(2026, 12, 1, 12, 0, tzinfo=CST)))


class TestCompliance(unittest.TestCase):
    """红线：看板不得出现命题正文 / 证据原文 / 本地路径。"""

    def setUp(self):
        self.m = DR.collect_metrics(StubReader(),
                                   now=datetime(2026, 12, 1, 12, 0, tzinfo=CST))
        self.html = DR.render_html(self.m)

    def test_no_body_text_in_html(self):
        self.assertNotIn(SECRET_BODY, self.html)

    def test_no_evidence_path_in_html(self):
        self.assertNotIn(SECRET_PATH, self.html)

    def test_no_body_text_in_metrics_json(self):
        blob = json.dumps(self.m, ensure_ascii=False)
        self.assertNotIn(SECRET_BODY, blob)
        self.assertNotIn(SECRET_PATH, blob)

    def test_metrics_json_has_no_proposition_field(self):
        for p in self.m["proposition_index"]:
            self.assertNotIn("proposition", p)
            self.assertNotIn("limitations", p)

    def test_compliance_note_present(self):
        self.assertIn("不含命题正文与证据原文", self.html)


class TestRender(unittest.TestCase):
    def setUp(self):
        self.m = DR.collect_metrics(StubReader(),
                                   now=datetime(2026, 12, 1, 12, 0, tzinfo=CST))
        self.html = DR.render_html(self.m)

    def test_is_self_contained_document(self):
        self.assertTrue(self.html.startswith("<!DOCTYPE html>"))
        self.assertIn("</html>", self.html)
        self.assertIn("<style>", self.html)

    def test_no_external_resources(self):
        for token in ("http://", "https://cdn", "<script src", "<link rel=\"stylesheet\" href=\"http"):
            self.assertNotIn(token, self.html, token)

    def test_charts_rendered(self):
        self.assertGreaterEqual(self.html.count("<svg"), 8)
        self.assertIn("分发档位", self.html)
        self.assertIn("授权漏斗", self.html)

    def test_empty_dataset_does_not_crash(self):
        class Empty:
            def list_repositories(self):
                return []

            def semantic_query(self, rid):
                return []
        m = DR.collect_metrics(Empty(), now=datetime(2026, 12, 1, 12, 0, tzinfo=CST))
        h = DR.render_html(m)
        self.assertIn("暂无数据", h)
        self.assertEqual(m["kpi"]["propositions"], 0)

    def test_svg_helpers_handle_zero(self):
        s = DR.svg_funnel([("a", 10), ("b", 0)])
        self.assertIn("b 0", s)
        self.assertNotIn('width="0"', s)
        self.assertIn("0", DR.svg_hbar({"x": 0}))

    def test_donut_empty(self):
        self.assertIn("empty", DR.svg_donut({}))


class TestWrite(unittest.TestCase):
    def test_write_dashboard_produces_both_files(self):
        m = DR.collect_metrics(StubReader(), now=datetime(2026, 12, 1, 12, 0, tzinfo=CST))
        with tempfile.TemporaryDirectory() as td:
            paths = DR.write_dashboard(m, td)
            self.assertTrue(Path(paths["html"]).exists())
            self.assertTrue(Path(paths["metrics"]).exists())
            self.assertGreater(Path(paths["html"]).stat().st_size, 2000)
            reloaded = json.loads(Path(paths["metrics"]).read_text(encoding="utf-8"))
            self.assertEqual(reloaded["kpi"]["propositions"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
