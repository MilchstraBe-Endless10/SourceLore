#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitLab REST 客户端：受限主机、请求预算、限流门禁、错误分类。

★ 与 github_client 同构，但**绝不**把 GitLab 请求伪装成 GitHub 请求：
  - 只访问经验证的 ALLOWED_HOST（默认 gitlab.futo.org）的 /api/v4/ 路径
  - token 从 GITLAB_TOKEN 读取，绝不进入日志 / checkpoint / snapshot
  - 401/403/404/429/5xx 分类，不把限流折成"空仓库"
  - 有界请求/字节预算；IncompleteRead 走同一 URL 的 curl 重读，不额外增加请求数

GitLab 限流响应头与 GitHub 不同：
  ratelimit-limit / ratelimit-remaining / ratelimit-reset / retry-after
"""

import base64
import http.client
import json
import os
import re
import shutil
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from github_client import (GhError, GhResponse, OK, NOT_FOUND, FORBIDDEN,
                           UNAUTHORIZED, RATE_LIMITED, SECONDARY_RATE_LIMITED,
                           TIMEOUT, NETWORK_ERROR, SERVER_ERROR, MALFORMED,
                           BUDGET_EXCEEDED, RETRYABLE, USER_AGENT)

ALLOWED_HOST = "gitlab.futo.org"
ALLOWED_HOSTS = frozenset({ALLOWED_HOST})
ALLOWED_SCHEME = "https"
API_PREFIX = "/api/v4"


@dataclass
class GitLabRawResponse:
    """非 JSON 的 /repository/files/.../raw 响应。"""
    ok: bool
    status: int = 0
    raw: bytes = b""
    error: object = None
    headers: dict = field(default_factory=dict)
    body_bytes: int = 0

DEFAULT_LIMITS = {
    "request_timeout": 20,
    "max_requests": 40,          # 单次采集硬上限（与 GitHub 同口径）
    "max_retries": 0,            # Skill 场景限流即快失败，不重试
    "max_retry_after": 120,
    "max_tree_entries": 20000,
    "max_blob_bytes": 1_000_000,
    "max_total_bytes": 4_000_000,
    "max_tree_bytes": 8_000_000,
    "per_page": 100,
}


class GitLabClient:
    """受限 GitLab v4 客户端。

    `transport` 仅供离线测试注入；生产路径恒为 None（走真实 HTTPS）。
    """

    def __init__(self, *, token=None, limits=None, host=None, transport=None):
        self.host = host or ALLOWED_HOST
        if self.host not in ALLOWED_HOSTS:
            raise PermissionError(f"非白名单 GitLab 主机: {self.host!r}")
        self.limits = dict(DEFAULT_LIMITS)
        if limits:
            self.limits.update(limits)
        self._token = token if token is not None else os.environ.get("GITLAB_TOKEN")
        self.request_count = 0
        self.total_bytes = 0
        self.tree_bytes = 0
        self._sleep = time.sleep
        self._transport = transport

    # ── 安全 URL 构造 ───────────────────────────────────────────
    def _build_url(self, path: str, params=None) -> str:
        if not path.startswith(API_PREFIX + "/"):
            raise PermissionError(f"路径必须以 {API_PREFIX}/ 开头: {path!r}")
        if path.startswith("//") or "//" in path:
            raise PermissionError(f"路径含空段或协议相对前缀: {path!r}")
        if ".." in path.split("/"):
            raise PermissionError(f"路径含父目录穿越: {path!r}")
        url = f"{ALLOWED_SCHEME}://{self.host}{path}"
        if params:
            q = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}"
                         for k, v in params.items())
            url += "?" + q
        parts = urlsplit(url)
        if parts.hostname != self.host or parts.scheme != ALLOWED_SCHEME:
            raise PermissionError(f"拒绝非 GitLab API 目标: {url}")
        return url

    # ── 单次请求（含预算与有界重试）─────────────────────────────
    def get(self, path: str, *, params=None, stage="generic",
            repository_id=None, commit_sha=None, accept="application/json",
            parse_json=True):
        if self.request_count >= self.limits["max_requests"]:
            return GhResponse(ok=False, error=GhError(
                error_code=BUDGET_EXCEEDED, request_stage=stage,
                repository_id=repository_id, commit_sha=commit_sha,
                detail=f"已用请求数 {self.request_count} 达到上限 "
                       f"{self.limits['max_requests']}"))
        url = self._build_url(path, params)
        attempts = 0
        last = None
        while attempts <= self.limits["max_retries"]:
            attempts += 1
            self.request_count += 1
            if self._transport is not None:
                resp = self._transport(url, stage, repository_id, commit_sha, accept)
            else:
                resp = self._do_request(url, stage, repository_id, commit_sha,
                                        accept, parse_json=parse_json)
            last = resp
            if resp.ok:
                return resp
            err = resp.error
            if err is None or not err.retryable:
                return resp
            if attempts > self.limits["max_retries"]:
                break
            wait = err.retry_after
            if wait is None:
                wait = min(2 ** (attempts - 1), 8)
            wait = min(wait, self.limits["max_retry_after"])
            self._sleep(wait)
        return last

    def _account_bytes(self, size: int, stage: str):
        if stage == "tree_fetch":
            self.tree_bytes += size
            limit = self.limits["max_tree_bytes"]
            if self.tree_bytes > limit:
                return f"tree_bytes={self.tree_bytes} tree_limit={limit}"
            return None
        self.total_bytes += size
        limit = self.limits["max_total_bytes"]
        if self.total_bytes > limit:
            return f"total_bytes={self.total_bytes} total_limit={limit}"
        return None

    def _headers(self, accept):
        h = {"Accept": accept, "User-Agent": USER_AGENT}
        if self._token:
            h["PRIVATE-TOKEN"] = self._token
        return h

    def _do_request(self, url, stage, repository_id, commit_sha, accept,
                    *, parse_json=True):
        req = urllib.request.Request(url, method="GET", headers=self._headers(accept))
        ctx = ssl.create_default_context()
        try:
            with urllib.request.urlopen(req, timeout=self.limits["request_timeout"],
                                        context=ctx) as r:
                raw = r.read()
                budget = self._account_bytes(len(raw), stage)
                if budget:
                    return GhResponse(ok=False, status=r.status, error=GhError(
                        error_code=BUDGET_EXCEEDED, request_stage=stage,
                        repository_id=repository_id, commit_sha=commit_sha,
                        http_status=r.status, detail=budget))
                hdrs = {k.lower(): v for k, v in r.headers.items()}
                if not parse_json:
                    return GitLabRawResponse(ok=True, status=r.status, raw=raw,
                                             headers=hdrs, body_bytes=len(raw))
                parsed = self._parse_json(raw, hdrs, stage, repository_id,
                                          commit_sha, r.status)
                if isinstance(parsed, GhResponse):
                    return parsed
                return GhResponse(ok=True, status=r.status, data=parsed,
                                  headers=hdrs, body_bytes=len(raw))
        except (http.client.IncompleteRead, http.client.RemoteDisconnected,
                http.client.BadStatusLine):
            fallback = self._curl_fallback(url, stage, repository_id,
                                           commit_sha, accept, parse_json=parse_json)
            if fallback is not None:
                return fallback
            return GhResponse(ok=False, error=GhError(
                error_code=NETWORK_ERROR, request_stage=stage,
                repository_id=repository_id, commit_sha=commit_sha,
                retryable=True, detail="响应读取不完整"))
        except urllib.error.HTTPError as e:
            hdrs = {k.lower(): v for k, v in (e.headers or {}).items()}
            body = b""
            try:
                body = e.read()
            except Exception:
                pass
            self._account_bytes(len(body), stage)
            code, retry_after, detail = self._classify_http(e.code, hdrs, body)
            return GhResponse(ok=False, status=e.code, headers=hdrs,
                              body_bytes=len(body),
                              error=GhError(error_code=code, request_stage=stage,
                                            repository_id=repository_id,
                                            commit_sha=commit_sha,
                                            retryable=(code in RETRYABLE),
                                            retry_after=retry_after,
                                            http_status=e.code, detail=detail))
        except urllib.error.URLError as e:
            reason = getattr(e, "reason", e)
            low = str(reason).lower()
            code = TIMEOUT if ("timed out" in low or "timeout" in low) else NETWORK_ERROR
            return GhResponse(ok=False, error=GhError(
                error_code=code, request_stage=stage,
                repository_id=repository_id, commit_sha=commit_sha,
                retryable=True, detail=str(reason)[:200]))
        except (TimeoutError, OSError) as e:
            low = str(e).lower()
            code = TIMEOUT if ("timed out" in low or "timeout" in low) else NETWORK_ERROR
            return GhResponse(ok=False, error=GhError(
                error_code=code, request_stage=stage,
                repository_id=repository_id, commit_sha=commit_sha,
                retryable=True, detail=str(e)[:200]))

    def _parse_json(self, raw, hdrs, stage, repository_id, commit_sha, status):
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception as e:
            return GhResponse(ok=False, status=status, headers=hdrs,
                              body_bytes=len(raw), error=GhError(
                                  error_code=MALFORMED, request_stage=stage,
                                  repository_id=repository_id,
                                  commit_sha=commit_sha, http_status=status,
                                  detail=f"JSON 解析失败: {e}"))

    def _curl_fallback(self, url, stage, repository_id, commit_sha, accept,
                       *, parse_json=True):
        """环境代理截断 urllib 流时，用 curl 重读同一已验证 URL。

        不增加 request_count，不绕过任何预算/限流门禁。
        """
        if shutil.which("curl") is None:
            return None
        hf = tempfile.NamedTemporaryFile(prefix="sourcelore-gl-", delete=False)
        header_path = hf.name
        hf.close()
        try:
            cmd = [
                "curl", "--fail", "--silent", "--show-error", "--compressed",
                "--max-time", str(self.limits["request_timeout"]),
                "--max-redirs", "0", "--dump-header", header_path,
                "--output", "-",
            ]
            for k, v in self._headers(accept).items():
                cmd += ["-H", f"{k}: {v}"]
            # 代理偶发截断：同一个已验证 URL 最多重读两次，不增加 request_count
            last_err = None
            for _ in range(2):
                proc = subprocess.run(cmd + [url], stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, check=False)
                raw_headers = open(header_path, "rb").read()
                blocks = re.split(br"\r?\n\r?\n", raw_headers)
                block = next((b for b in reversed(blocks) if b.startswith(b"HTTP/")), b"")
                first = block.splitlines()[0].decode("latin-1", "replace") if block else ""
                m = re.match(r"HTTP/\S+\s+(\d+)", first)
                status = int(m.group(1)) if m else 0
                hdrs = {}
                for line in block.decode("latin-1", "replace").splitlines()[1:]:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        hdrs[k.lower().strip()] = v.strip()
                raw = proc.stdout
                if proc.returncode == 0 and raw:
                    break
                last_err = proc.stderr.decode("utf-8", "replace")[:200]
            else:
                return GhResponse(ok=False, status=status, headers=hdrs,
                                  error=GhError(error_code=NETWORK_ERROR,
                                                request_stage=stage,
                                                repository_id=repository_id,
                                                commit_sha=commit_sha,
                                                retryable=True,
                                                http_status=status or None,
                                                detail=last_err))
            budget = self._account_bytes(len(raw), stage)
            if budget:
                return GhResponse(ok=False, status=status, headers=hdrs,
                                  error=GhError(error_code=BUDGET_EXCEEDED,
                                                request_stage=stage,
                                                repository_id=repository_id,
                                                commit_sha=commit_sha,
                                                http_status=status, detail=budget))
            parsed = self._parse_json(raw, hdrs, stage, repository_id,
                                      commit_sha, status)
            if not parse_json:
                return GitLabRawResponse(ok=True, status=status, raw=raw,
                                         headers=hdrs, body_bytes=len(raw))
            if isinstance(parsed, GhResponse):
                return parsed
            return GhResponse(ok=True, status=status, data=parsed,
                              headers=hdrs, body_bytes=len(raw))
        finally:
            try:
                os.unlink(header_path)
            except OSError:
                pass

    # ── 错误分类（GitLab 响应头口径）────────────────────────────
    @staticmethod
    def _classify_http(status, hdrs, body):
        msg = ""
        try:
            j = json.loads(body.decode("utf-8"))
            msg = str(j.get("message", "") or j.get("error", ""))
        except Exception:
            msg = body[:200].decode("utf-8", "replace")
        remaining = hdrs.get("ratelimit-remaining")
        retry_after_h = hdrs.get("retry-after")
        reset = hdrs.get("ratelimit-reset")

        def _ra():
            if retry_after_h:
                try:
                    return int(retry_after_h)
                except Exception:
                    pass
            if reset:
                try:
                    return max(0, int(reset) - int(time.time()))
                except Exception:
                    pass
            return None

        low = msg.lower()
        if status == 401:
            return UNAUTHORIZED, None, f"认证失败: {msg[:120]}"
        if status == 404:
            return NOT_FOUND, None, f"资源不存在: {msg[:120]}"
        if status == 429:
            return RATE_LIMITED, _ra(), f"GitLab 429 限流: {msg[:120]}"
        if status == 403:
            if remaining is not None and str(remaining).strip() == "0":
                return RATE_LIMITED, _ra(), f"GitLab 主限流耗尽: {msg[:120]}"
            if "rate limit" in low or "throttle" in low:
                return SECONDARY_RATE_LIMITED, _ra(), f"GitLab 限流: {msg[:120]}"
            return FORBIDDEN, None, f"权限不足: {msg[:120]}"
        if 500 <= status < 600:
            return SERVER_ERROR, _ra(), f"服务端错误 {status}: {msg[:120]}"
        return MALFORMED, None, f"意外状态 {status}: {msg[:120]}"

    # ── 端点 ───────────────────────────────────────────────────
    def project(self, project_id, *, repository_id=None):
        # GitLab 要求路径形式 ID（namespace/name）整体 URL 编码为 %2F
        return self.get(f"{API_PREFIX}/projects/"
                        f"{urllib.parse.quote(str(project_id), safe='')}",
                        stage="repo_identity", repository_id=repository_id)

    def branch(self, project_id, branch, *, repository_id=None, commit_sha=None):
        return self.get(f"{API_PREFIX}/projects/{project_id}/repository/branches/"
                        f"{urllib.parse.quote(str(branch), safe='')}",
                        stage="resolve_ref", repository_id=repository_id,
                        commit_sha=commit_sha)

    def commit(self, project_id, sha, *, repository_id=None, commit_sha=None):
        return self.get(f"{API_PREFIX}/projects/{project_id}/repository/commits/"
                        f"{urllib.parse.quote(str(sha), safe='')}",
                        stage="resolve_ref", repository_id=repository_id,
                        commit_sha=commit_sha)

    def tree(self, project_id, ref, *, page=1, per_page=100,
             repository_id=None, commit_sha=None):
        return self.get(f"{API_PREFIX}/projects/{project_id}/repository/tree",
                        params={"recursive": "true", "per_page": per_page,
                                "page": page, "ref": ref},
                        stage="tree_fetch", repository_id=repository_id,
                        commit_sha=commit_sha)

    def blob(self, project_id, blob_sha, ref, *, repository_id=None,
             commit_sha=None):
        return self.get(f"{API_PREFIX}/projects/{project_id}/repository/blobs/"
                        f"{urllib.parse.quote(str(blob_sha), safe='')}",
                        params={"ref": ref}, stage="blob_fetch",
                        repository_id=repository_id, commit_sha=commit_sha)

    def raw_file(self, project_id, file_path, ref, *, repository_id=None,
                 commit_sha=None):
        """按路径读取原始字节；以 base64 形式装进 GhResponse.data，复用同一验签器。"""
        resp = self.get(f"{API_PREFIX}/projects/{project_id}/repository/files/"
                        f"{urllib.parse.quote(str(file_path), safe='')}/raw",
                        params={"ref": ref}, stage="blob_fetch",
                        repository_id=repository_id, commit_sha=commit_sha,
                        accept="application/octet-stream", parse_json=False)
        return resp
