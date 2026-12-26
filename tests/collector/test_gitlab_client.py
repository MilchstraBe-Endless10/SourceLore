#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitLab collector 离线确定性测试（零网络、零主库写入）。"""
import base64
import hashlib
import json
import sys
import unittest
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT / "src" / "collector"), str(ROOT / "src" / "storage"),
          str(ROOT / "src" / "runtime")):
    if p not in sys.path:
        sys.path.insert(0, p)

import gitlab_client as GC
import gitlab_tree_collector as GTC
import gitlab_blob_fetcher as GBF
from github_client import GhResponse, GhError
from tree_collector import COMPLETE, PARTIAL, INCOMPLETE


def ok(data=None, headers=None, status=200, raw=None):
    return GhResponse(ok=True, status=status, data=data, headers=headers or {},
                      body_bytes=len(raw or b""))


def err(code, status=0, headers=None, retry_after=None):
    return GhResponse(ok=False, status=status, headers=headers or {},
                      error=GhError(error_code=code, request_stage="test",
                                    retry_after=retry_after))


class FakeGitLab:
    """按 URL 路由返回固定响应，并记录请求 URL。"""

    def __init__(self, router):
        self.router = router
        self.calls = []

    def __call__(self, url, stage, repository_id, commit_sha, accept):
        self.calls.append(url)
        return self.router(url, stage)


class TestGitLabClient(unittest.TestCase):
    def test_host_and_api_prefix_whitelist(self):
        c = GC.GitLabClient(token=None)
        self.assertEqual(c._build_url("/api/v4/projects/122"),
                         "https://gitlab.futo.org/api/v4/projects/122")
        for bad in ("/api/v3/projects/122", "/projects/122",
                    "/api/v4/projects/../../etc/passwd", "//evil/api/v4/x"):
            with self.assertRaises(PermissionError):
                c._build_url(bad)
        with self.assertRaises(PermissionError):
            GC.GitLabClient(host="gitlab.example.com", token=None)

    def test_project_path_is_url_encoded(self):
        c = GC.GitLabClient(token=None)
        u = c._build_url("/api/v4/projects/" + __import__("urllib.parse", fromlist=["quote"]).quote(
            "videostreaming/grayjay", safe=""))
        self.assertEqual(u, "https://gitlab.futo.org/api/v4/projects/videostreaming%2Fgrayjay")

    def test_token_never_in_url(self):
        fake = FakeGitLab(lambda url, stage: ok({"id": 122}))
        c = GC.GitLabClient(token="secret-never-log", transport=fake)
        c.project("videostreaming/grayjay")
        self.assertNotIn("secret-never-log", fake.calls[0])
        self.assertEqual(c._headers("application/json")["PRIVATE-TOKEN"],
                         "secret-never-log")

    def test_hard_request_budget(self):
        fake = FakeGitLab(lambda url, stage: ok({"id": 122}))
        c = GC.GitLabClient(token=None, limits={"max_requests": 2},
                            transport=fake)
        self.assertTrue(c.project(122).ok)
        self.assertTrue(c.project(122).ok)
        r3 = c.project(122)
        self.assertFalse(r3.ok)
        self.assertEqual(r3.error.error_code, "BUDGET_EXCEEDED")
        self.assertEqual(len(fake.calls), 2)

    def test_rate_limit_classification(self):
        c = GC.GitLabClient(token=None)
        code, ra, detail = c._classify_http(
            429, {"ratelimit-remaining": "0", "retry-after": "12"}, b'{"message":"too many"}')
        self.assertEqual(code, "RATE_LIMITED")
        self.assertEqual(ra, 12)
        code, _, _ = c._classify_http(
            403, {"ratelimit-remaining": "0"}, b'{"message":"rate limit"}')
        self.assertEqual(code, "RATE_LIMITED")
        code, _, _ = c._classify_http(403, {}, b'{"message":"forbidden"}')
        self.assertEqual(code, GC.FORBIDDEN)

    def test_remote_disconnected_triggers_curl_fallback_without_extra_request(self):
        import http.client
        import unittest.mock as mock

        c = GC.GitLabClient(token=None, limits={"max_requests": 1})
        seen = {}

        def fake_fallback(url, stage, repository_id, commit_sha, accept,
                          *, parse_json=True):
            seen["url"] = url
            return ok({"id": 122})

        with mock.patch.object(GC.urllib.request, "urlopen",
                               side_effect=http.client.RemoteDisconnected("closed")), \
             mock.patch.object(c, "_curl_fallback", side_effect=fake_fallback) as fb:
            r = c.project(122)
        self.assertTrue(r.ok)
        self.assertEqual(r.data, {"id": 122})
        self.assertEqual(c.request_count, 1)
        self.assertEqual(fb.call_count, 1)
        self.assertEqual(seen["url"], "https://gitlab.futo.org/api/v4/projects/122")

    def test_tree_query_uses_fixed_commit_and_pagination(self):
        def router(url, stage):
            q = parse_qs(urlsplit(url).query)
            self.assertEqual(q["recursive"], ["true"])
            self.assertEqual(q["ref"], ["a" * 40])
            return ok([{"id": "b" * 40, "path": "README.md", "type": "blob", "mode": "100644"}],
                      headers={"x-next-page": "2", "x-total": "2", "x-total-pages": "2"})
        fake = FakeGitLab(router)
        c = GC.GitLabClient(token=None, transport=fake)
        self.assertTrue(c.tree(122, "a" * 40, page=1).ok)
        self.assertIn("page=1", fake.calls[0])


class TestGitLabTreeCollector(unittest.TestCase):
    def _collector(self, pages, *, max_entries=20000):
        calls = []

        def router(url, stage):
            q = parse_qs(urlsplit(url).query)
            page = int(q["page"][0])
            calls.append(page)
            return ok(pages.get(page, []), headers=pages.get("headers", {}).get(page, {}))

        c = GC.GitLabClient(token=None, limits={"max_tree_entries": max_entries},
                            transport=FakeGitLab(router))
        return GTC.GitLabTreeCollector(client=c, project_id=122, ref="a" * 40,
                                       repository_id="gitlab:122", commit_sha="a" * 40), calls

    def test_complete_pagination(self):
        pages = {
            1: [{"id": "1" * 40, "path": "README.md", "type": "blob", "mode": "100644"}],
            2: [{"id": "2" * 40, "path": "src/app.py", "type": "blob", "mode": "100644"}],
            "headers": {
                1: {"x-next-page": "2", "x-total": "2", "x-total-pages": "2"},
                2: {"x-next-page": "", "x-total": "2", "x-total-pages": "2"},
            },
        }
        tc, calls = self._collector(pages)
        res = tc.collect()
        self.assertEqual(calls, [1, 2])
        self.assertEqual(res["completeness_status"], COMPLETE)
        self.assertEqual(res["entry_count"], 2)
        self.assertEqual(res["header_total"], 2)
        self.assertTrue(res["entries"][0]["size"] is None)
        self.assertEqual(res["entries"][1]["depth"], 1)
        self.assertEqual(res["tree_query_refs"], ["a" * 40 + "@page:1", "a" * 40 + "@page:2"])

    def test_total_mismatch_never_complete(self):
        pages = {
            1: [{"id": "1" * 40, "path": "README.md", "type": "blob", "mode": "100644"}],
            "headers": {1: {"x-next-page": "", "x-total": "3", "x-total-pages": "1"}},
        }
        tc, _ = self._collector(pages)
        res = tc.collect()
        self.assertEqual(res["completeness_status"], PARTIAL)
        self.assertEqual(res["reason"], "TOTAL_COUNT_MISMATCH")

    def test_entry_limit_incomplete_or_partial(self):
        pages = {
            1: [{"id": "1" * 40, "path": f"f{i}", "type": "blob", "mode": "100644"}
                for i in range(3)],
            "headers": {1: {"x-next-page": "", "x-total": "3", "x-total-pages": "1"}},
        }
        tc, _ = self._collector(pages, max_entries=2)
        res = tc.collect()
        self.assertEqual(res["completeness_status"], PARTIAL)
        self.assertEqual(res["reason"], "TREE_ENTRY_LIMIT_EXCEEDED")

    def test_error_is_incomplete(self):
        def router(url, stage):
            return err("RATE_LIMITED", status=429, retry_after=5)
        c = GC.GitLabClient(token=None, transport=FakeGitLab(router))
        tc = GTC.GitLabTreeCollector(client=c, project_id=122, ref="a" * 40)
        res = tc.collect()
        self.assertEqual(res["completeness_status"], INCOMPLETE)
        self.assertEqual(res["reason"], "RATE_LIMITED")


class TestGitLabBlobFetcher(unittest.TestCase):
    def _payload(self, raw=b"hello grayjay\n", *, sha=None, size=None):
        oid = sha or GBF.git_blob_oid(raw)
        return {"size": len(raw) if size is None else size,
                "encoding": "base64",
                "content": base64.b64encode(raw).decode("ascii"),
                "sha": oid}

    def test_decode_and_verify_ok(self):
        raw = b"# Grayjay\n"
        got = GBF.decode_and_verify(response_payload=self._payload(raw),
                                    expected_oid=GBF.git_blob_oid(raw),
                                    expected_size=len(raw))
        self.assertEqual(got["status"], GBF.OK)
        self.assertEqual(got["raw"], raw)
        self.assertEqual(got["git_blob_oid"], GBF.git_blob_oid(raw))
        self.assertEqual(got["content_sha256"], "sha256:" + hashlib.sha256(raw).hexdigest())

    def test_oid_and_size_mismatch_rejected(self):
        raw = b"hello"
        p = self._payload(raw, sha="0" * 40)
        got = GBF.decode_and_verify(response_payload=p, expected_oid="0" * 40)
        self.assertEqual(got["status"], GBF.OID_MISMATCH)
        p2 = self._payload(raw, size=len(raw) + 1)
        p2["sha"] = GBF.git_blob_oid(raw)
        got2 = GBF.decode_and_verify(response_payload=p2, expected_oid=GBF.git_blob_oid(raw))
        self.assertEqual(got2["status"], GBF.SIZE_MISMATCH)

    def test_byte_budget_rejected(self):
        raw = b"x" * 100
        got = GBF.decode_and_verify(response_payload=self._payload(raw),
                                    expected_oid=GBF.git_blob_oid(raw), max_bytes=10)
        self.assertEqual(got["status"], GBF.TOO_LARGE)

    def test_verify_raw_bytes_headers(self):
        raw = b"raw bytes"
        oid = GBF.git_blob_oid(raw)
        sha = "sha256:" + hashlib.sha256(raw).hexdigest()
        got = GBF.verify_raw_bytes(raw=raw, expected_oid=oid, expected_sha256=sha,
                                   header_blob_id=oid, header_sha256=sha.split(":")[1],
                                   header_commit="a" * 40, expected_commit="a" * 40)
        self.assertEqual(got["status"], GBF.OK)
        bad = GBF.verify_raw_bytes(raw=raw, expected_oid=oid,
                                   header_commit="b" * 40, expected_commit="a" * 40)
        self.assertEqual(bad["status"], GBF.OID_MISMATCH)
        self.assertIn("COMMIT_MISMATCH", bad["reasons"])

    def test_fetch_gitlab_blob_uses_injected_client(self):
        raw = b"canonical content"
        oid = GBF.git_blob_oid(raw)
        called = []

        def router(url, stage):
            called.append(url)
            return ok(self._payload(raw), headers={"ratelimit-remaining": "100"})
        c = GC.GitLabClient(token=None, transport=FakeGitLab(router))
        got = GBF.fetch_gitlab_blob(c, project_id=122, blob_sha=oid,
                                    commit_sha="a" * 40, repository_id="gitlab:122")
        self.assertEqual(got["status"], GBF.OK)
        self.assertEqual(got["raw"], raw)
        self.assertEqual(got["source_provider"], "gitlab")
        self.assertEqual(len(called), 1)
        self.assertEqual(c.request_count, 1)


if __name__ == "__main__":
    unittest.main()
