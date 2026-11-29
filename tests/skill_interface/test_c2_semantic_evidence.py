#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""P2-D4-C2 语义证据包专项测试：入口/绑定/授权/越界/幂等/零写入。"""
import os
import sys
import json
import shutil
import sqlite3
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.dirname(os.path.dirname(HERE))
for _p in ("semantic_knowledge", "views", "storage"):
    sp = os.path.join(WT, "src", _p)
    if sp not in sys.path:
        sys.path.insert(0, sp)

import semantic_evidence as SE  # noqa: E402
from knowledge_store import KnowledgeStore  # noqa: E402

RID = "1209343409"
COMMIT = "efe1c95962b33935fe9c53851566211074efe147"
Q = "这个项目的架构是什么？"
def _real_data_root():
    """从安装态 marker 推断真实数据根，避免在源码里硬编码本机私有路径。"""
    import glob
    for base in (os.path.expanduser("~/.agents/skills/sourcelore"),
                 os.path.expanduser("~/.hermes/skills/sourcelore")):
        for mf in glob.glob(os.path.join(base, ".sourcelore-*.json")):
            try:
                d = json.load(open(mf, encoding="utf-8"))
                pr = d.get("project_root") or ""
                if pr and os.path.isdir(pr):
                    # 在工程根及其兄弟目录里找含 kb.db 的真实数据根，不写死任何本机目录名
                    parent = os.path.dirname(os.path.normpath(pr))
                    for cand in (pr, parent):
                        if os.path.exists(os.path.join(cand, "kb.db")):
                            return cand
                        try:
                            for sub in os.listdir(parent):
                                d = os.path.join(parent, sub)
                                if os.path.exists(os.path.join(d, "kb.db")):
                                    return d
                        except OSError:
                            pass
            except Exception:
                pass
    return os.environ.get("SOURCELORE_DATA_ROOT", "")


REAL = _real_data_root()


def make_iso():
    """用真实库 VACUUM INTO 建只读隔离副本（只读原库，不写真库）。"""
    tmp = tempfile.mkdtemp(prefix="c2_test_")
    db = os.path.join(tmp, "kb.db")
    if not REAL or not os.path.exists(os.path.join(REAL, "kb.db")):
        raise unittest.SkipTest("真实数据根不可见，跳过隔离副本构建")
    src = sqlite3.connect("file:" + os.path.join(REAL, "kb.db") + "?mode=ro", uri=True)
    try:
        src.execute("VACUUM INTO ?", (db,))
    finally:
        src.close()
    return tmp, db


def a_layer_fp(db):
    c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
    rows = c.execute(
        "select asset_id,logical_identity,content_hash from assets order by asset_id").fetchall()
    import hashlib
    h = hashlib.sha256()
    for r in rows:
        h.update(("|".join(str(x) for x in r) + "\n").encode())
    n = c.execute("select count(*) from assets").fetchone()[0]
    sem = c.execute(
        "select count(*) from assets where asset_type='semantic_proposition'").fetchone()[0]
    c.close()
    return {"assets": n, "semantic": sem, "fp": h.hexdigest()}


class SemanticEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.db = make_iso()
        cls.st = KnowledgeStore(cls.db, create=False)

    @classmethod
    def tearDownClass(cls):
        cls.st.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_g1_packet_shape(self):
        p = SE.build_evidence_packet(self.st, repository_id=RID, commit_sha=COMMIT, question=Q)
        self.assertTrue(p["ok"])
        self.assertEqual(p["schema_version"], SE.PACKET_SCHEMA_VERSION)
        self.assertIsInstance(p["packet_id"], str) and len(p["packet_id"]) == 64
        self.assertEqual(p["repository_id"], RID)
        self.assertEqual(p["commit_sha"], COMMIT)
        self.assertEqual(p["evidence_count"], len(p["evidence"]))
        self.assertEqual(p["network_requests"], 0)
        self.assertEqual(p["wrote_assets"], 0)
        # 每条证据都有稳定下标/section_id/完整引用
        for i, e in enumerate(p["evidence"]):
            self.assertEqual(e["index"], i)
            self.assertTrue(e.get("section_id"))
            self.assertTrue(e["ref_complete"])

    def test_g2_no_auth_upgrade(self):
        p = SE.build_evidence_packet(self.st, repository_id=RID, commit_sha=COMMIT, question=Q)
        for e in p["evidence"]:
            # 受限证据默认不出正文、授权标志不被升级
            if not (e["copy_permitted"] and e["distribution_allowed"]):
                self.assertEqual(e["excerpt"], "")
                self.assertEqual(e.get("excerpt_withheld"), "UNAUTHORIZED_SOURCE")
            self.assertFalse(e["distribution_allowed"])
            self.assertFalse(e["copy_permitted"])
        self.assertFalse(p["distribution_allowed"])
        self.assertEqual(p["authorized_evidence_count"], 0)

    def test_g3_fact_refs_kept(self):
        p = SE.build_evidence_packet(self.st, repository_id=RID, commit_sha=COMMIT, question=Q)
        self.assertTrue(any(e.get("fact_refs") for e in p["evidence"]))

    def test_g4_include_restricted(self):
        p = SE.build_evidence_packet(self.st, repository_id=RID, commit_sha=COMMIT,
                                     question=Q, include_restricted=True)
        self.assertTrue(any(e.get("excerpt") for e in p["evidence"]))
        # 即使带出正文，授权标志仍不被升级
        for e in p["evidence"]:
            self.assertFalse(e["copy_permitted"])

    def test_g5_binding_correct_and_wrong(self):
        p = SE.build_evidence_packet(self.st, repository_id=RID, commit_sha=COMMIT, question=Q)
        pid = p["packet_id"]
        good = SE.verify_packet_binding(self.st, repository_id=RID, commit_sha=COMMIT,
                                        packet_id=pid, questions=[{"question": Q}])
        self.assertTrue(good["ok"]) and good["state"] == "BOUND"
        for rid, cs, qs in [
            ("42283287", COMMIT, [{"question": Q}]),
            (RID, "dbeba0d59bb59260ea4a90c5adf9f5a29d43cdab", [{"question": Q}]),
            (RID, COMMIT, [{"question": "这个项目如何隐藏浏览器指纹？"}]),
        ]:
            bad = SE.verify_packet_binding(self.st, repository_id=rid, commit_sha=cs,
                                           packet_id=pid, questions=qs)
            self.assertFalse(bad["ok"])
        bad_limit = SE.verify_packet_binding(self.st, repository_id=RID, commit_sha=COMMIT,
                                             packet_id=pid, questions=[{"question": Q}], limit=10)
        self.assertFalse(bad_limit["ok"])

    def test_g6_content_change_invalidates(self):
        p1 = SE.build_evidence_packet(self.st, repository_id=RID, commit_sha=COMMIT, question=Q)
        sid = p1["evidence"][0]["section_id"]
        orig = self.st.conn.execute(
            "select byte_end from section_fts where section_id=?", (sid,)).fetchone()[0]
        try:
            self.st.conn.execute(
                "update section_fts set byte_end=? where section_id=?", (orig + 999, sid))
            self.st.conn.commit()
            p2 = SE.build_evidence_packet(self.st, repository_id=RID, commit_sha=COMMIT, question=Q)
            self.assertNotEqual(p1["packet_id"], p2["packet_id"])
        finally:
            self.st.conn.execute(
                "update section_fts set byte_end=? where section_id=?", (orig, sid))
            self.st.conn.commit()

    def test_g7_index_validation(self):
        p = SE.build_evidence_packet(self.st, repository_id=RID, commit_sha=COMMIT, question=Q)
        bad = SE.validate_evidence_indices(p, [{"proposition": "x", "evidence_indices": [0, 99]}])
        self.assertTrue(bad)
        good = SE.validate_evidence_indices(p, [{"proposition": "x", "evidence_indices": [0]}])
        self.assertFalse(good)

    def test_g8_real_library_readonly(self):
        if not REAL or not os.path.exists(os.path.join(REAL, "kb.db")):
            self.skipTest("真实数据根不可见，跳过真库只读校验")
        before = a_layer_fp(os.path.join(REAL, "kb.db"))
        SE.build_evidence_packet(self.st, repository_id=RID, commit_sha=COMMIT, question=Q)
        SE.verify_packet_binding(self.st, repository_id=RID, commit_sha=COMMIT,
                                 packet_id="0" * 64, questions=[{"question": Q}])
        after = a_layer_fp(os.path.join(REAL, "kb.db"))
        self.assertEqual(before, after)
        self.assertEqual(after["semantic"], 0)

    def test_g9_no_packet_id_skips(self):
        r = SE.verify_packet_binding(self.st, repository_id=RID, commit_sha=COMMIT,
                                     packet_id=None, questions=[{"question": Q}])
        self.assertTrue(r["ok"]) and r["state"] == "NO_PACKET_ID"


if __name__ == "__main__":
    unittest.main(verbosity=2)
