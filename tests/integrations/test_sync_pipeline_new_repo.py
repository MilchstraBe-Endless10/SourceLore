#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EXT-FEISHU-03 端到端（离线仿真）：那边 AI 新加一个 GitHub 项目，飞书会不会跟着长。

用假 transport 在内存里仿真飞书 records API（含分页），跑真实 FeishuSyncer 代码路径，
回答四个问题：
  1. 新仓库会不会自动出现在 项目知识总库 / 项目版本与快照 / 技术语义知识库；
  2. 档位、待办、审计日志会不会一起生成；
  3. 再跑一遍会不会重复（幂等）；
  4. 表超过一页（>默认 page_size）时会不会漏看而重复建（老实现的坑）。

零网络、零真实凭据。
"""
import json
import sys
import unittest
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parents[2]
for sub in ("src", "src/integrations", "src/skill_interface"):
    sys.path.insert(0, str(ROOT / sub))

from integrations import feishu_bitable_adapter as AD      # noqa: E402
from integrations.feishu_sync import FeishuSyncer          # noqa: E402
from integrations import distribution_policy as POLICY     # noqa: E402

APP = "appFAKE"
DEFAULT_PAGE = 50     # 飞书 records 列表不传 page_size 时的默认页大小（仿真值）


class FakeFeishu:
    """内存版 Bitable：records 分页 + batch_create/batch_update + fields。"""

    def __init__(self, tables: dict[str, list[str]], page_default: int = DEFAULT_PAGE):
        self.records: dict[str, list[dict]] = {t: [] for t in tables}
        self.fields: dict[str, list[str]] = {t: list(fs) for t, fs in tables.items()}
        self.page_default = page_default
        self._seq = 0
        self.reads = 0
        self.writes = 0

    def next_id(self):
        self._seq += 1
        return f"rec{self._seq:05d}"

    def request(self, method, url, headers=None, body=None):
        p = urlparse(url)
        path, q = p.path, parse_qs(p.query)
        if path.endswith("/tenant_access_token/internal"):
            return 200, {"code": 0, "tenant_access_token": "tfake", "expire": 7200}
        parts = path.split("/")
        # /open-apis/bitable/v1/apps/{app}/tables/{tid}/records[/...]
        try:
            i = parts.index("tables")
            tid = parts[i + 1]
            tail = parts[i + 2:]
        except ValueError:
            return 404, {"code": -1, "msg": "not found"}
        if tail and tail[0] == "fields":
            self.reads += 1
            return 200, {"code": 0, "data": {"items": [{"field_name": f} for f in self.fields.get(tid, [])]}}
        if tail and tail[0] == "views":
            self.reads += 1
            return 200, {"code": 0, "data": {"items": [], "view": {"view_id": "vew1"}}}
        if not tail or tail[0] != "records":
            return 404, {"code": -1, "msg": "not found"}
        if method == "GET":
            self.reads += 1
            size = int(q.get("page_size", [self.page_default])[0])
            start = int(q.get("page_token", ["0"])[0] or 0)
            items = self.records.get(tid, [])
            page = items[start:start + size]
            nxt = start + size
            return 200, {"code": 0, "data": {
                "items": page, "has_more": nxt < len(items),
                "page_token": str(nxt) if nxt < len(items) else "",
                "total": len(items)}}
        if method == "POST" and len(tail) > 1 and tail[1] == "batch_create":
            self.writes += 1
            out = []
            for r in (body or {}).get("records", []):
                rid = self.next_id()
                self.records.setdefault(tid, []).append({"record_id": rid, "fields": dict(r.get("fields") or {})})
                out.append({"record_id": rid})
            return 200, {"code": 0, "data": {"records": out}}
        if method == "POST" and len(tail) > 1 and tail[1] == "batch_update":
            self.writes += 1
            idx = {r["record_id"]: r for r in self.records.get(tid, [])}
            for r in (body or {}).get("records", []):
                rec = idx.get(r.get("record_id"))
                if rec:
                    rec["fields"].update(r.get("fields") or {})
            return 200, {"code": 0, "data": {"records": []}}
        return 404, {"code": -1, "msg": "not found"}


class FakeTransport:
    def __init__(self, store):
        self.store = store

    def request(self, method, url, headers=None, body=None):
        return self.store.request(method, url, headers=headers, body=body)


SCHEMA_TABLES = ["项目知识总库", "项目版本与快照", "技术语义知识库",
                 "研究与维护任务", "同步与操作日志"]

TABLE_FIELDS = {
    "项目知识总库": ["SL_repository_id", "SL_repository", "SL_knowledge_state", "SL_fact_count",
                    "SL_claim_count", "SL_verification_count", "SL_semantic_count", "SL_sync_status"],
    "项目版本与快照": ["SL_snapshot_key", "SL_repository_id", "SL_commit_sha",
                      "SL_snapshot_asset_id", "SL_root_tree_sha", "SL_coverage_scope", "SL_is_current"],
    "技术语义知识库": ["SL_proposition_id", "SL_repository_id", "SL_commit_sha", "SL_subject",
                      "SL_knowledge_kind", "SL_support_level", "SL_verification_status",
                      "SL_coverage_state", "SL_source_category", "SL_copy_permitted",
                      "SL_distribution_allowed", "SL_evidence_ref_count", "命题正文_受限",
                      "SL_distribution_tier", "SL_policy_reason"],
    "研究与维护任务": ["SL_task_key", "SL_repository_id", "SL_task_type", "SL_subject",
                      "SL_status", "SL_owner_hint"],
    "同步与操作日志": ["SL_sync_id", "SL_repository_id", "SL_operation", "SL_local_result",
                      "SL_feishu_result", "SL_error_code", "SL_retry_count", "SL_network_requests",
                      "SL_created_count", "SL_updated_count", "SL_denied_count", "SL_policy_version"],
}

IDENTITY = {"项目知识总库": "SL_repository_id", "项目版本与快照": "SL_snapshot_key",
            "技术语义知识库": "SL_proposition_id", "研究与维护任务": "SL_task_key",
            "同步与操作日志": "SL_sync_id"}


def build_schema():
    return {"tables": [{"name": n,
                        "fields": [{"name": f, "type": "text",
                                    **({"identity": True} if f == IDENTITY[n] else {})}
                                   for f in TABLE_FIELDS[n]]}
                       for n in SCHEMA_TABLES]}


def proposition(rid, n, src="documentation_self_report", dist=True, copy=True):
    return {"proposition_id": f"SL-SEM-{rid}-{n}", "repository_id": rid,
            "commit_sha": "deadbeef", "subject": f"主题{n}", "knowledge_kind": "architecture",
            "support_level": "PARTIALLY_SUPPORTED", "verification_status": "verified",
            "coverage_state": "PARTIALLY_ANSWERABLE", "source_category": src,
            "distribution_allowed": dist, "copy_permitted": copy,
            "evidence": [{"file_path": "README.md"}],
            "proposition": f"命题正文{n}"}


class FakeReader:
    def __init__(self):
        self.repos = [{"repository_id": "1", "repository": "org/one",
                       "knowledge_state": "HAS_KNOWLEDGE", "fact_count": 10,
                       "claim_count": 3, "verification_count": 2, "commits": ["aaa"]}]
        self.props = {"1": [proposition("1", i) for i in range(3)]}

    def add_repository(self, rid, name, n_props=4, src="documentation_self_report"):
        self.repos.append({"repository_id": rid, "repository": name,
                           "knowledge_state": "HAS_KNOWLEDGE", "fact_count": 42,
                           "claim_count": 5, "verification_count": 4, "commits": ["ccc"]})
        self.props[rid] = [proposition(rid, i, src=src) for i in range(n_props)]

    def list_repositories(self):
        return list(self.repos)

    def semantic_query(self, rid):
        return list(self.props.get(rid, []))


def make_syncer(store, reader):
    creds = AD.Credentials(app_id="x", app_secret="y")
    ad = AD.FeishuBitableAdapter(credentials=creds, transport=FakeTransport(store),
                                 state_path=None, space_authorized=True)
    tids = {n: f"tid_{n}" for n in SCHEMA_TABLES}
    ad.state["app_token"] = APP
    ad.state["tables"] = tids
    return FeishuSyncer(ad, build_schema(), reader), ad


class TestNewProjectFlowsThrough(unittest.TestCase):
    def setUp(self):
        self.reader = FakeReader()
        self.store = FakeFeishu({f"tid_{n}": TABLE_FIELDS[n] for n in SCHEMA_TABLES})
        self.syncer, self.ad = make_syncer(self.store, self.reader)

    def test_first_run_creates_baseline(self):
        r = self.syncer.run_full_sync()
        self.assertEqual([x["status"] for x in r.projects], ["CREATED"])
        self.assertEqual(len(r.propositions), 3)
        # 写次数 = 项目 + 快照 + 命题 + 待办 + 审计 + 每个仓库回写一次 SL_semantic_count
        expected = (len(r.projects) + len(r.snapshots) + len(r.propositions)
                    + len(r.tasks) + len(r.audit) + len(r.projects))
        self.assertEqual(self.store.writes, expected)

    def test_new_repository_appears_everywhere(self):
        self.syncer.run_full_sync()
        before = self.store.writes
        self.reader.add_repository("9", "newcomer/repo", n_props=4)
        r = self.syncer.run_full_sync()
        proj_ids = {x["repository_id"] for x in r.projects}
        self.assertIn("9", proj_ids, "新仓库必须出现在项目知识总库的同步结果里")
        new_proj = next(x for x in r.projects if x["repository_id"] == "9")
        self.assertEqual(new_proj["status"], "CREATED")
        self.assertEqual([x["status"] for x in r.projects if x["repository_id"] == "1"],
                         ["UPDATED"], "老仓库第二轮应被识别为已存在（UPDATED）")
        # 新仓库的命题、快照、审计都到位
        props = self.store.records["tid_技术语义知识库"]
        self.assertEqual(sum(1 for x in props
                             if x["fields"]["SL_repository_id"] == "9"), 4)
        snaps = self.store.records["tid_项目版本与快照"]
        self.assertTrue(any(x["fields"]["SL_repository_id"] == "9" for x in snaps))
        audit = self.store.records["tid_同步与操作日志"]
        self.assertTrue(any(x["fields"]["SL_repository_id"] == "9" for x in audit))
        # 项目知识总库的 SL_semantic_count 被回写
        proj = next(x for x in self.store.records["tid_项目知识总库"]
                    if x["fields"]["SL_repository_id"] == "9")
        self.assertEqual(proj["fields"]["SL_semantic_count"], 4)
        self.assertGreater(self.store.writes, before)

    def test_second_run_is_idempotent(self):
        self.syncer.run_full_sync()
        n_props = len(self.store.records["tid_技术语义知识库"])
        r2 = self.syncer.run_full_sync()
        self.assertEqual(len(self.store.records["tid_技术语义知识库"]), n_props,
                         "第二轮不得新增重复命题")
        self.assertEqual(len(self.store.records["tid_项目知识总库"]), 1)
        self.assertTrue(all(x["status"] == "UPDATED" for x in r2.projects))
        self.assertTrue(all(x["status"] == "UPDATED" for x in r2.propositions))

    def test_tier_and_tasks_and_audit_written(self):
        self.reader.props["1"].append(proposition("1", 99, src="unverified",
                                                  dist=False, copy=False))
        r = self.syncer.run_full_sync()
        self.assertEqual(r.tiers[POLICY.TIER_DENY], 1)
        self.assertEqual(r.tiers[POLICY.TIER_ORG_INTERNAL], 3)
        self.assertEqual(r.body_allowed, 3)
        self.assertEqual(len(r.tasks), 1)
        task = self.store.records["tid_研究与维护任务"][0]
        self.assertEqual(task["fields"]["SL_task_type"], POLICY.TASK_VERIFY)
        denied = [x for x in self.store.records["tid_技术语义知识库"]
                  if x["fields"]["SL_distribution_tier"] == POLICY.TIER_DENY]
        self.assertEqual(len(denied), 1)
        self.assertEqual(denied[0]["fields"]["命题正文_受限"], AD.DENY_PLACEHOLDER)
        self.assertTrue(denied[0]["fields"]["SL_policy_reason"])
        allowed = [x for x in self.store.records["tid_技术语义知识库"]
                   if x["fields"]["SL_distribution_tier"] == POLICY.TIER_ORG_INTERNAL]
        self.assertTrue(all(x["fields"]["命题正文_受限"] != AD.DENY_PLACEHOLDER for x in allowed))

    def test_no_body_text_leaks_to_projection(self):
        """受限正文只允许在授权时出现；deny 条目必须是占位符。"""
        self.reader.props["1"].append(proposition("1", 7, src="unverified",
                                                  dist=True, copy=True))
        self.syncer.run_full_sync()
        for rec in self.store.records["tid_技术语义知识库"]:
            f = rec["fields"]
            if f["SL_distribution_tier"] == POLICY.TIER_DENY:
                self.assertEqual(f["命题正文_受限"], AD.DENY_PLACEHOLDER)

    def test_audit_log_counts_are_correct(self):
        self.reader.props["1"].append(proposition("1", 8, src="unverified",
                                                  dist=False, copy=False))
        r = self.syncer.run_full_sync()
        rows = [x["fields"] for x in self.store.records["tid_同步与操作日志"]
                if x["fields"]["SL_operation"] == "sync_propositions"]
        self.assertTrue(rows)
        row = rows[0]
        self.assertEqual(row["SL_updated_count"] + row["SL_created_count"], 4)
        self.assertEqual(row["SL_denied_count"], 1)
        self.assertEqual(row["SL_policy_version"], POLICY.POLICY_VERSION)

    def test_table_beyond_one_page_is_not_duplicated(self):
        """老实现只看第一页 -> 超页就重复建。分页后必须不再重复。"""
        self.reader.props["1"] = [proposition("1", i) for i in range(120)]
        r1 = self.syncer.run_full_sync()
        self.assertEqual(len(self.store.records["tid_技术语义知识库"]), 120)
        self.assertTrue(all(x["status"] == "CREATED" for x in r1.propositions))
        r2 = self.syncer.run_full_sync()
        self.assertEqual(len(self.store.records["tid_技术语义知识库"]), 120,
                         "第二轮仍应是 120 条，说明分页扫描看全了")
        self.assertTrue(all(x["status"] == "UPDATED" for x in r2.propositions))

    def test_identity_index_is_cached_per_run(self):
        """一轮同步里同一张表只应分页扫一次（老实现每条扫一次）。"""
        self.reader.props["1"] = [proposition("1", i) for i in range(30)]
        self.syncer.run_full_sync()
        self.assertLess(self.store.reads, 60,
                        f"读请求过多（{self.store.reads}），索引缓存可能失效")


class TestUnmigratedSchema(unittest.TestCase):
    def test_sync_survives_missing_new_fields(self):
        """迁移未执行（线上还没有档位字段）时，同步必须照常成功。"""
        store = FakeFeishu({f"tid_{n}": [f for f in TABLE_FIELDS[n]
                                         if f not in ("SL_distribution_tier", "SL_policy_reason",
                                                      "SL_created_count", "SL_updated_count",
                                                      "SL_denied_count", "SL_policy_version")]
                            for n in SCHEMA_TABLES})
        syncer, _ = make_syncer(store, FakeReader())
        r = syncer.run_full_sync()
        self.assertEqual(len(r.propositions), 3)
        self.assertTrue(all(x["status"] == "CREATED" for x in r.propositions))
        self.assertEqual(r.errors, [])
        rec = store.records["tid_技术语义知识库"][0]["fields"]
        self.assertNotIn("SL_distribution_tier", rec)


if __name__ == "__main__":
    unittest.main(verbosity=2)
