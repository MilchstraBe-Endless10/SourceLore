#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitLab Blob 获取与字节级校验。

★ 与 blob_fetcher 同口径：
  - git_blob_oid = SHA1("blob " + len + "\\0" + raw)（与 GitLab 返回的 sha 比对）
  - content_sha256 = "sha256:" + sha256(raw)
  - 字节长度、Git OID、SHA-256、来源身份、固定 Commit 全部可回查

GitLab tree API 不含 size，因此前置无法按声明大小拦截；改用响应内 `size`
与 base64 传输预算先行核验，再解码校验，绝不把超限字节落盘。
"""

import base64
import binascii
import hashlib

from blob_fetcher import (git_blob_oid, content_sha256, transport_budget,
                          OK, TOO_LARGE, BAD_BASE64, SIZE_MISMATCH,
                          OID_MISMATCH, HTTP_ERROR, UNKNOWN_SIZE)


def decode_and_verify(*, response_payload, expected_oid, expected_size=None,
                      max_bytes=256 * 1024, git_object_format="sha1",
                      expected_commit=None):
    """校验 GitLab blobs 响应。

    GitLab 响应形如 {"size": N, "encoding": "base64", "content": "...", "sha": "..."}
    """
    reasons = []
    if not isinstance(response_payload, dict):
        return {"status": HTTP_ERROR, "raw": None, "reasons": ["响应不是 JSON 对象"]}
    enc = response_payload.get("encoding")
    if enc != "base64":
        return {"status": BAD_BASE64, "raw": None,
                "reasons": [f"encoding={enc}，只接受 base64"]}
    sha = response_payload.get("sha")
    if expected_oid and sha != expected_oid:
        reasons.append("RESPONSE_SHA_MISMATCH")

    declared = response_payload.get("size")
    if declared is not None:
        try:
            declared = int(declared)
        except (TypeError, ValueError):
            reasons.append("DECLARED_SIZE_INVALID")
            declared = None
    if expected_size is not None and declared is not None and declared != int(expected_size):
        reasons.append("DECLARED_SIZE_MISMATCH")
    if declared is not None and declared > max_bytes:
        return {"status": TOO_LARGE, "raw": None,
                "reasons": reasons + [f"声明大小 {declared} > 预算 {max_bytes}"]}

    b64 = response_payload.get("content")
    if not isinstance(b64, str):
        return {"status": BAD_BASE64, "raw": None,
                "reasons": reasons + ["content 字段缺失"]}
    budget = transport_budget(max_bytes)
    if len(b64) > budget:
        return {"status": TOO_LARGE, "raw": None,
                "reasons": reasons + [f"base64 长度 {len(b64)} > 传输预算 {budget}"]}
    compact = "".join(b64.split())
    try:
        raw = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError) as e:
        return {"status": BAD_BASE64, "raw": None,
                "reasons": reasons + [f"base64 解码失败: {e}"]}
    if declared is not None and declared != len(raw):
        reasons.append("SIZE_MISMATCH")
    if len(raw) > max_bytes:
        return {"status": TOO_LARGE, "raw": None,
                "reasons": reasons + [f"解码长度 {len(raw)} > 预算 {max_bytes}"]}
    if git_object_format not in ("sha1", "sha256"):
        return {"status": UNKNOWN_SIZE, "raw": None,
                "reasons": reasons + [f"不支持的 Git 对象格式 {git_object_format}"]}

    computed = git_blob_oid(raw, fmt=git_object_format)
    if expected_oid and computed != expected_oid:
        reasons.append("COMPUTED_OID_MISMATCH")
    if reasons:
        status = OID_MISMATCH if any("OID" in r or "SHA_MISMATCH" in r for r in reasons) \
            else SIZE_MISMATCH
        return {"status": status, "raw": None, "reasons": reasons,
                "computed_oid": computed, "byte_length": len(raw)}
    return {"status": OK, "raw": raw, "byte_length": len(raw),
            "content_sha256": content_sha256(raw),
            "git_blob_oid": computed, "reasons": [],
            "response_sha": sha, "declared_size": declared}


def verify_raw_bytes(*, raw, expected_oid=None, expected_sha256=None,
                     expected_commit=None, header_blob_id=None,
                     header_sha256=None, header_commit=None,
                     max_bytes=256 * 1024, git_object_format="sha1"):
    """校验 `/repository/files/<path>/raw` 原始字节与 GitLab 响应头。"""
    reasons = []
    if not isinstance(raw, (bytes, bytearray)):
        return {"status": HTTP_ERROR, "raw": None, "reasons": ["响应不是字节串"]}
    raw = bytes(raw)
    if len(raw) > max_bytes:
        return {"status": TOO_LARGE, "raw": None,
                "reasons": [f"字节长度 {len(raw)} > 预算 {max_bytes}"]}
    oid = git_blob_oid(raw, fmt=git_object_format)
    sha256 = content_sha256(raw)
    if expected_oid and oid != expected_oid:
        reasons.append("COMPUTED_OID_MISMATCH")
    if header_blob_id and header_blob_id != oid:
        reasons.append("HEADER_BLOB_ID_MISMATCH")
    if expected_sha256 and sha256 != expected_sha256:
        reasons.append("SHA256_MISMATCH")
    if header_sha256 and ("sha256:" + header_sha256) != sha256:
        reasons.append("HEADER_SHA256_MISMATCH")
    if expected_commit and header_commit and header_commit != expected_commit:
        reasons.append("COMMIT_MISMATCH")
    if reasons:
        joined = " ".join(reasons)
        status = SIZE_MISMATCH if joined == "SIZE_MISMATCH" else OID_MISMATCH
        return {"status": status, "raw": None, "reasons": reasons,
                "computed_oid": oid, "byte_length": len(raw)}
    return {"status": OK, "raw": raw, "byte_length": len(raw),
            "content_sha256": sha256, "git_blob_oid": oid, "reasons": []}


def fetch_gitlab_blob(client, *, project_id, blob_sha, commit_sha,
                      repository_id, expected_size=None, max_bytes=256 * 1024):
    """用 GitLabClient 取 Blob。★ 不新建网络客户端。"""
    resp = client.blob(project_id, blob_sha, commit_sha,
                       repository_id=repository_id, commit_sha=commit_sha)
    if not getattr(resp, "ok", False):
        err = getattr(resp, "error", None)
        return {"status": HTTP_ERROR, "raw": None,
                "error_code": getattr(err, "error_code", "UNKNOWN"),
                "http_status": getattr(resp, "status", 0),
                "reasons": [f"HTTP 失败: {getattr(err, 'error_code', 'UNKNOWN')}"],
                "headers": dict(getattr(resp, "headers", None) or {}),
                "network_requests": 1}
    got = decode_and_verify(response_payload=getattr(resp, "data", None) or {},
                            expected_oid=blob_sha, expected_size=expected_size,
                            max_bytes=max_bytes)
    got["headers"] = dict(getattr(resp, "headers", None) or {})
    got["http_status"] = getattr(resp, "status", 200)
    got["network_requests"] = 1
    got["source_provider"] = "gitlab"
    got["source_project_id"] = str(project_id)
    got["commit_sha"] = str(commit_sha)
    return got
