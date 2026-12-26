#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitLab canonical 接入闭环离线测试（零网络、隔离临时数据根）。"""
import base64
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote

ROOT = Path(__file__).resolve().parents[2]
for p in ("research", "views", "storage", "collector", "facts",
          "evidence_claims", "runtime", "renderer", "skill_interface"):
    if str(ROOT / "src" / p) not in sys.path:
        sys.path.insert(0, str(ROOT / "src" / p))

import gitlab_analyze as GA
import gitlab_blob_fetcher as GBF
from github_client import GhResponse, GhError
from result import SkillError
from knowledge_store import KnowledgeStore
from paths import db_path

COMMIT = "d14a96fc9db93fe225ff4622aa0091e1a5d0e1ac"
README = b"# Grayjay\nA YouTube alternative.\n"
LICENSE = b"MIT License\n"
README_OID = GBF.git_blob_oid(README)
LICENSE_OID = GBF.git_blob_oid(LICENSE)


def ok(data=None, headers=None):
    return GhResponse(ok=True, status=200, data=data, headers=headers or {})


def err(code, status=0, retry_after=None):
    return GhResponse(ok=False, status=status,
                      error=GhError(error_code=code, request_stage="test",
                                    retry_after=retry_after))


class FakeTransport:
    def __init__(self, *, entries=None, blobs=None, project=None, rate_limit=False):
        self.entries = entries if entries is not None else [
            {"id": README_OID, "name": "README.md", "type": "blob",
             "path": "README.md", "mode": "100644"},
            {"id": LICENSE_OID, "name": "LICENSE", "type": "blob",
             "path": "LICENSE", "mode": "100644"},
        ]
        self.blobs = blobs if blobs is not None else {
            README_OID: README, LICENSE_OID: LICENSE}
        self.project = project if project is not None else {
            "id": 122, "path_with_namespace": "videostreaming/grayjay",
            "default_branch": "master", "visibility": "public",
            "web_url": "https://gitlab.futo.org/videostreaming/grayjay",
            "license": None,
        }
        self.rate_limit = rate_limit
        self.calls = []

    def __call__(self, url, stage, repository_id, commit_sha, accept):
        self.calls.append(url)
        assert url.startswith("https://gitlab.futo.org/api/v4/")
        if self.rate_limit:
            return err("RATE_LIMITED", status=429, retry_after=30)
        p = urlsplit(url)
        path = unquote(p.path)
        q = parse_qs(p.query)
        if path == "/api/v4/projects/videostreaming/grayjay":
            return ok(self.project, {"ratelimit-remaining": "100"})
        if path == "/api/v4/projects/122/repository/branches/master":
            return ok({"commit": {"id": COMMIT}}, {"ratelimit-remaining": "99"})
        if path == "/api/v4/projects/122/repository/commits/" + COMMIT:
            return ok({"id": COMMIT}, {"ratelimit-remaining": "99"})
        if path == "/api/v4/projects/122/repository/tree":
            page = int(q["page"][0])
            assert q["recursive"] == ["true"]
            assert q["ref"] == [COMMIT]
            if page == 1:
                return ok(self.entries[:1], {
                    "x-next-page": "2" if len(self.entries) > 1 else "",
                    "x-total": str(len(self.entries)), "x-total-pages": "2"})
            return ok(self.entries[1:], {
                "x-next-page": "", "x-total": str(len(self.entries)),
                "x-total-pages": "2"})
        if "/repository/blobs/" in path:
            oid = path.rsplit("/", 1)[1]
            raw = self.blobs[oid]
            return ok({"size": len(raw), "encoding": "base64",
                       "content": base64.b64encode(raw).decode("ascii"),
                       "sha": oid}, {"ratelimit-remaining": "90"})
        raise AssertionError("unexpected URL: " + url)


class TestGitLabUrlAndIdentity(unittest.TestCase):
    def test_url_whitelist(self):
        self.assertEqual(
            GA.parse_gitlab_url("https://gitlab.futo.org/videostreaming/grayjay")["canonical"],
            "https://gitlab.futo.org/videostreaming/grayjay")
        self.assertEqual(
            GA.parse_gitlab_url("https://gitlab.futo.org/videostreaming/grayjay.git")["path"],
            "videostreaming/grayjay")
        for bad in ("https://github.com/videostreaming/grayjay",
                    "https://gitlab.com/videostreaming/grayjay",
                    "http://gitlab.futo.org:8080/videostreaming/grayjay",
                    "https://gitlab.futo.org/",
                    "https://evil.example/?u=https://gitlab.futo.org/x/y"):
            with self.assertRaises(SkillError):
                GA.parse_gitlab_url(bad)

    def test_identity_only_zero_db_write(self):
        tmp = Path(tempfile.mkdtemp(prefix="sl-gl-id-"))
        try:
            fake = FakeTransport()
            out = GA.analyze_gitlab(
                url="https://gitlab.futo.org/videostreaming/grayjay",
                data_root=str(tmp), identity_only=True,
                use_token=False, transport=fake)
            self.assertEqual(out["repository_id"], "gitlab:122")
            self.assertEqual(out["commit_sha"], COMMIT)
            self.assertIsNone(out["license"])
            self.assertEqual(out["network_requests"], 2)
            self.assertFalse((tmp / "sourcelore.db").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_rate_limit_fail_fast(self):
        tmp = Path(tempfile.mkdtemp(prefix="sl-gl-rl-"))
        try:
            fake = FakeTransport(rate_limit=True)
            with self.assertRaises(SkillError) as ctx:
                GA.analyze_gitlab(
                    url="https://gitlab.futo.org/videostreaming/grayjay",
                    data_root=str(tmp), identity_only=True,
                    use_token=False, transport=fake)
            self.assertEqual(ctx.exception.code, "RATE_LIMITED")
            self.assertEqual(len(fake.calls), 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestGitLabFullIntake(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sl-gl-full-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_full_analyze_and_namespace_isolation(self):
        fake = FakeTransport()
        out = GA.analyze_gitlab(
            url="https://gitlab.futo.org/videostreaming/grayjay",
            data_root=str(self.tmp), commit=COMMIT, max_requests=40,
            use_token=False, include_content=True,
            content_paths=["README.md"], license_known=True,
            transport=fake)
        self.assertTrue(out["ok"])
        self.assertEqual(out["repository_id"], "gitlab:122")
        self.assertEqual(out["root_tree_sha"], None)
        self.assertEqual(out["tree_query_ref"], COMMIT)
        self.assertEqual(out["tree_entry_count"], 2)
        self.assertEqual(out["tree_pages"], 2)
        self.assertEqual(out["completeness_status"], "COMPLETE")
        self.assertEqual(out["network_requests"], 5)  # project + commit + 2 tree + 1 blob
        self.assertEqual(out["content"]["distribution_allowed"], False)
        self.assertEqual(out["content"]["persisted_blobs"], 1)
        self.assertEqual(out["content"]["results"][0]["git_blob_oid"], README_OID)

        # 资产严格归属 gitlab:122；绝不混入 GitHub 数字 ID 642515637
        store = KnowledgeStore(str(db_path(str(self.tmp))), create=False)
        try:
            rows = store.conn.execute(
                "SELECT DISTINCT repository_id FROM index_rows WHERE repository_id IN (?, ?)",
                ("gitlab:122", "642515637")).fetchall()
            ids = {r["repository_id"] for r in rows}
            self.assertEqual(ids, {"gitlab:122"})
        finally:
            store.close()

        # 离线复用：命中缓存后零网络请求
        fake2 = FakeTransport()
        cached = GA.analyze_gitlab(
            url="https://gitlab.futo.org/videostreaming/grayjay",
            data_root=str(self.tmp), commit=COMMIT,
            use_token=False, offline=True, transport=fake2)
        self.assertTrue(cached["reused"])
        self.assertEqual(cached["network_requests"], 0)
        self.assertEqual(len(fake2.calls), 0)

    def test_content_capture_denied_without_license_known(self):
        fake = FakeTransport()
        out = GA.analyze_gitlab(
            url="https://gitlab.futo.org/videostreaming/grayjay",
            data_root=str(self.tmp), commit=COMMIT, use_token=False,
            include_content=True, content_paths=["README.md"],
            license_known=False, transport=fake)
        self.assertEqual(out["content"]["persisted_blobs"], 0)
        self.assertEqual(out["content"]["results"][0]["status"], "FETCH_BLOCKED")
        # 无授权依据时不得发出 blob 请求
        self.assertFalse(any("/repository/blobs/" in u for u in fake.calls))
