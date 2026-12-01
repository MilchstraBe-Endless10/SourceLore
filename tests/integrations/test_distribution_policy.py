#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EXT-FEISHU-03 单元测试：三级分发策略（纯函数、零网络）。

覆盖：档位判定、fail-closed、正文随附条件、待办生成、汇总口径、确定性。
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "integrations"))

import distribution_policy as P  # noqa: E402


def prop(**kw) -> dict:
    base = {"proposition_id": "SL-SEM-x", "repository_id": "1",
            "source_category": "documentation_self_report",
            "support_level": "PARTIALLY_SUPPORTED",
            "verification_status": "verified",
            "coverage_state": "PARTIALLY_ANSWERABLE",
            "distribution_allowed": True, "copy_permitted": True,
            "evidence": [{"file_path": "README.md"}]}
    base.update(kw)
    return base


class TestTiers(unittest.TestCase):
    def test_source_code_evidence_is_public(self):
        v = P.classify(prop(source_category="source_code_evidence"))
        self.assertEqual(v["tier"], P.TIER_PUBLIC)
        self.assertTrue(v["body_allowed"])

    def test_self_report_is_org_internal(self):
        for src in ("documentation_self_report", "config_declaration", "derived"):
            v = P.classify(prop(source_category=src))
            self.assertEqual(v["tier"], P.TIER_ORG_INTERNAL, src)

    def test_unverified_is_never_distributed(self):
        v = P.classify(prop(source_category="unverified",
                            distribution_allowed=True, copy_permitted=True))
        self.assertEqual(v["tier"], P.TIER_DENY)
        self.assertFalse(v["body_allowed"])
        self.assertTrue(v["needs_task"])
        self.assertEqual(v["task_type"], P.TASK_VERIFY)

    def test_fail_closed_on_unknown_or_missing_category(self):
        for src in ("", None, "totally_new_category"):
            v = P.classify(prop(source_category=src))
            self.assertEqual(v["tier"], P.TIER_DENY, repr(src))
            self.assertFalse(v["body_allowed"])

    def test_unsupported_level_denied_even_with_good_source(self):
        v = P.classify(prop(source_category="source_code_evidence",
                             support_level="UNSUPPORTED"))
        self.assertEqual(v["tier"], P.TIER_DENY)

    def test_public_but_unverified_downgrades_to_org_internal(self):
        v = P.classify(prop(source_category="source_code_evidence",
                            verification_status="insufficient_evidence", evidence=[]))
        self.assertEqual(v["tier"], P.TIER_ORG_INTERNAL)


class TestBodyGate(unittest.TestCase):
    def test_body_requires_both_auth_flags(self):
        for dist, copy_ok in ((False, True), (True, False), (False, False)):
            v = P.classify(prop(distribution_allowed=dist, copy_permitted=copy_ok))
            self.assertFalse(v["body_allowed"], (dist, copy_ok))

    def test_tier_deney_blocks_body_regardless_of_flags(self):
        v = P.classify(prop(source_category="unverified",
                            distribution_allowed=True, copy_permitted=True))
        self.assertFalse(v["body_allowed"])

    def test_missing_auth_flag_defaults_to_deny(self):
        p = prop()
        p.pop("distribution_allowed")
        p.pop("copy_permitted")
        self.assertFalse(P.classify(p)["body_allowed"])


class TestTasks(unittest.TestCase):
    def test_deny_generates_verify_task(self):
        v = P.classify(prop(source_category="unverified"))
        self.assertEqual(v["task_type"], P.TASK_VERIFY)

    def test_org_internal_without_auth_generates_recheck_task(self):
        v = P.classify(prop(distribution_allowed=False, copy_permitted=False))
        self.assertEqual(v["task_type"], P.TASK_RECHECK)

    def test_allowed_and_granted_generates_no_task(self):
        v = P.classify(prop())
        self.assertFalse(v["needs_task"])

    def test_task_fields_contain_no_body_text(self):
        p = prop(proposition="绝密正文 XYZZYXWVU")
        v = P.classify(p)
        t = P.make_task_fields(p, v)
        blob = "".join(str(x) for x in t.values())
        self.assertNotIn("XYZZYXWVU", blob)
        self.assertIn(v["task_type"], t["SL_task_key"])
        self.assertIn("SL-SEM-x", t["SL_task_key"])


class TestSummarize(unittest.TestCase):
    def setUp(self):
        self.props = [
            prop(source_category="source_code_evidence"),
            prop(source_category="documentation_self_report"),
            prop(source_category="unverified"),
            prop(source_category="config_declaration", distribution_allowed=False),
        ]

    def test_tier_counts(self):
        s = P.summarize(self.props)
        self.assertEqual(s["total"], 4)
        self.assertEqual(s["tiers"][P.TIER_PUBLIC], 1)
        self.assertEqual(s["tiers"][P.TIER_ORG_INTERNAL], 2)
        self.assertEqual(s["tiers"][P.TIER_DENY], 1)

    def test_body_allowed_count(self):
        s = P.summarize(self.props)
        self.assertEqual(s["body_allowed"], 2)
        self.assertEqual(s["body_denied"], 2)

    def test_per_repo_breakdown(self):
        s = P.summarize(self.props)
        self.assertEqual(sum(s["per_repo_tiers"]["1"].values()), 4)

    def test_reasons_are_populated_and_sorted(self):
        s = P.summarize(self.props)
        self.assertTrue(s["reasons"])
        counts = list(s["reasons"].values())
        self.assertEqual(counts, sorted(counts, reverse=True))

    def test_deterministic(self):
        a = P.summarize(self.props)
        b = P.summarize(list(reversed(self.props)))
        self.assertEqual(a["tiers"], b["tiers"])
        self.assertEqual(a["body_allowed"], b["body_allowed"])

    def test_policy_version_present_in_every_verdict(self):
        for p in self.props:
            self.assertEqual(P.classify(p)["policy_version"], P.POLICY_VERSION)

    def test_empty_input_is_safe(self):
        s = P.summarize([])
        self.assertEqual(s["total"], 0)
        self.assertEqual(s["tiers"], {P.TIER_PUBLIC: 0, P.TIER_ORG_INTERNAL: 0, P.TIER_DENY: 0})


class TestAuditFields(unittest.TestCase):
    def test_audit_row_shape(self):
        r = P.audit_fields(repository_id="1", operation="sync_propositions",
                           local_result="SUCCESS", feishu_result="SUCCESS",
                           network_requests=3)
        self.assertTrue(r["SL_sync_id"].startswith("sync_propositions:1:"))
        self.assertEqual(r["SL_network_requests"], 3)
        self.assertNotIn("备注_人工", [k for k in r if r[k]])   # HUMAN 字段留空
        self.assertEqual(r["备注_人工"], "")

    def test_policy_table_covers_all_tiers(self):
        tiers = {row["tier"] for row in P.policy_table()}
        self.assertEqual(len(tiers), len(P.TIER_ORDER))


if __name__ == "__main__":
    unittest.main(verbosity=2)
