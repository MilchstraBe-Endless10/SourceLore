#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""飞书同步器：把 SourceLore 本地经授权元数据投影到飞书多维表格。

真实只读入口调用：
    sourcelore.py --data-root <root> repositories    -> 全部仓库元数据
    sourcelore.py --data-root <root> semantic-query <rid> -> 某仓库已落库语义命题
    sourcelore.py --data-root <root> semantic-evidence ... -> 不主动调用（默认只读）

字段级门禁：REVIEW 字段未显式授权 -> DENY_PLACEHOLDER；HUMAN 字段永不覆盖；
            distribution_allowed=false / copy_permitted=false 的命题 -> 强制占位。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

from .feishu_bitable_adapter import (
    FeishuBitableAdapter, FeishuError, DENY_PLACEHOLDER)


class SourceLoreReader:
    """封装正式 CLI 的只读调用。"""

    def __init__(self, launcher_path: str, data_root: str):
        self.launcher = launcher_path
        self.data_root = data_root

    def _run(self, *args: str, timeout: int = 30) -> dict[str, Any]:
        env = os.environ.copy()
        env["SOURCELORE_DATA_ROOT"] = self.data_root
        env.pop("SOURCELORE_PROJECT_ROOT", None)
        # 确保 PYTHONPATH 指向工程 src（如果 launcher 是 cli.py 形式）
        if self.launcher.endswith("cli.py"):
            # 从 launcher 路径反推工程根
            cli_path = Path(self.launcher).resolve()
            proj_root = cli_path.parent.parent
            extra_path = ":".join([
                str(proj_root / "src"), str(proj_root / "src" / "skill_interface"),
                str(proj_root / "src" / "integrations"), str(proj_root / "src" / "storage"),
                str(proj_root / "src" / "semantic_knowledge"), str(proj_root / "src" / "views"),
            ])
            env["PYTHONPATH"] = extra_path + ":" + env.get("PYTHONPATH", "")
            cmd = [sys.executable, self.launcher, *args]
        else:
            cmd = [self.launcher, *args]
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
        if result.returncode != 0:
            return {"ok": False, "error": result.stderr.strip(), "exit_code": result.returncode}
        try:
            return json.loads(result.stdout) if result.stdout else {"ok": True}
        except json.JSONDecodeError:
            return {"ok": False, "error": "invalid_json", "stdout": result.stdout[:500]}

    def list_repositories(self) -> list[dict[str, Any]]:
        out = self._run("repositories")
        if not out.get("ok"):
            raise FeishuError("LOCAL_READ_FAILED", f"repositories 读取失败: {out}", {"result": out})
        return out.get("repositories", [])

    def semantic_query(self, repo_id: str) -> list[dict[str, Any]]:
        out = self._run("semantic-query", repo_id, timeout=60)
        if not out.get("ok"):
            return []   # 语义命题可能未建立，返回空
        return out.get("propositions") or out.get("items") or []


class FeishuSyncResult:
    def __init__(self):
        self.projects = []      # [repo_id -> {created, updated, failed}]
        self.snapshots = []
        self.propositions = []
        self.retry_count = 0
        self.errors = []

    def summary(self) -> dict[str, Any]:
        return {
            "projects": len(self.projects),
            "snapshots": len(self.snapshots),
            "propositions": len(self.propositions),
            "retry_count": self.retry_count,
            "errors": self.errors,
        }


class FeishuSyncer:
    """同步引擎：AUTO 字段 upsert + HUMAN 字段保留 + REVIEW/受限字段门禁。"""

    MAX_RETRIES = 3

    def __init__(self, adapter: FeishuBitableAdapter, schema: dict[str, Any],
                 reader: SourceLoreReader):
        self.adapter = adapter
        self.schema = schema
        self.reader = reader
        self.tids = adapter.state.get("tables", {})

    # ---------- 工具 ----------
    def _table(self, name: str) -> dict[str, Any]:
        for t in self.schema["tables"]:
            if t["name"] == name:
                return t
        raise FeishuError("TABLE_NOT_IN_SCHEMA", name)

    def _upsert_with_retry(self, table_name: str, unique_key: str, fields: dict[str, Any],
                           identity_field: str) -> tuple[str, str | None]:
        tid = self.tids.get(table_name)
        if not tid:
            raise FeishuError("TABLE_NOT_INITIALIZED", table_name)
        last_err: Exception | None = None
        for attempt in range(1, self.MAX_RETRIES + 1):
            try:
                status, rid = self.adapter.upsert(
                    self.adapter.state["app_token"], tid, unique_key,
                    fields, identity_field=identity_field)
                return status, rid
            except FeishuError as e:
                last_err = e
                if e.code in ("AUTH_DENIED", "CREDENTIALS_MISSING", "RESTRICTED_LEAK_BLOCKED"):
                    raise   # 这几类错误重试无意义
                if "rate" in e.message.lower() or "99991400" in str(e.detail):
                    time.sleep(1.5 * attempt)
                    self.adapter.write_requests = getattr(self.adapter, "write_requests", 0)
                    continue
                if e.code in ("API_ERROR", "HTTP_ERROR") and attempt < self.MAX_RETRIES:
                    time.sleep(0.5 * attempt)
                    continue
                raise
        raise last_err  # type: ignore[misc]

    # ---------- 1) 项目知识总库 ----------
    def sync_projects(self) -> list[dict[str, Any]]:
        table = self._table("项目知识总库")
        identity_field = next(f["name"] for f in table["fields"] if f.get("identity"))
        results = []
        for repo in self.reader.list_repositories():
            rid = str(repo.get("repository_id", ""))
            fields = {
                "SL_repository_id": rid,
                "SL_repository": repo.get("repository") or "(本地)",
                "SL_knowledge_state": repo.get("knowledge_state", "UNKNOWN"),
                "SL_fact_count": repo.get("fact_count", 0),
                "SL_claim_count": repo.get("claim_count", 0),
                "SL_verification_count": repo.get("verification_count", 0),
                "SL_semantic_count": 0,   # 稍后在 sync_propositions 统计
                "SL_sync_status": "SUCCESS",
            }
            try:
                status, record_id = self._upsert_with_retry(
                    "项目知识总库", f"repo:{rid}", fields, identity_field)
                results.append({"repository_id": rid, "status": status, "record_id": record_id})
            except FeishuError as e:
                results.append({"repository_id": rid, "status": "FAILED", "error": e.to_dict()})
        return results

    # ---------- 2) 项目版本与快照 ----------
    def sync_snapshots(self) -> list[dict[str, Any]]:
        table = self._table("项目版本与快照")
        identity_field = next(f["name"] for f in table["fields"] if f.get("identity"))
        results = []
        for repo in self.reader.list_repositories():
            rid = str(repo.get("repository_id", ""))
            for sha in repo.get("commits", []):
                snapshot_key = f"{rid}:{sha}"
                fields = {
                    "SL_snapshot_key": snapshot_key,
                    "SL_repository_id": rid,
                    "SL_commit_sha": sha,
                    "SL_snapshot_asset_id": DENY_PLACEHOLDER,   # CAS OID 不允许外发
                    "SL_root_tree_sha": DENY_PLACEHOLDER,
                    "SL_coverage_scope": DENY_PLACEHOLDER,
                    "SL_is_current": True,
                }
                try:
                    status, record_id = self._upsert_with_retry(
                        "项目版本与快照", f"snap:{snapshot_key}", fields, identity_field)
                    results.append({"snapshot_key": snapshot_key, "status": status})
                except FeishuError as e:
                    results.append({"snapshot_key": snapshot_key, "status": "FAILED", "error": e.to_dict()})
        return results

    # ---------- 3) 技术语义知识库（受限字段门禁） ----------
    def sync_propositions(self) -> list[dict[str, Any]]:
        table = self._table("技术语义知识库")
        identity_field = next(f["name"] for f in table["fields"] if f.get("identity"))
        results = []
        for repo in self.reader.list_repositories():
            rid = str(repo.get("repository_id", ""))
            sem_items = self.reader.semantic_query(rid)
            # 顺手回写项目知识总库的 SL_semantic_count
            tid = self.tids.get("项目知识总库")
            if tid:
                try:
                    self._upsert_with_retry(
                        "项目知识总库", f"repo:{rid}",
                        {"SL_repository_id": rid, "SL_semantic_count": len(sem_items),
                         "SL_sync_status": "SUCCESS"},
                        "SL_repository_id")
                except FeishuError:
                    pass
            for prop in sem_items:
                # 字段级门禁：受限元数据
                dist_allowed = bool(prop.get("distribution_allowed", False))
                copy_ok = bool(prop.get("copy_permitted", False))
                fields = {
                    "SL_proposition_id": prop.get("proposition_id") or prop.get("semantic_asset_id") or prop.get("asset_id", ""),
                    "SL_repository_id": rid,
                    "SL_commit_sha": prop.get("commit_sha", DENY_PLACEHOLDER),
                    "SL_subject": prop.get("subject", DENY_PLACEHOLDER),
                    "SL_knowledge_kind": prop.get("knowledge_kind", "OTHER"),
                    "SL_support_level": prop.get("support_level", "PARTIALLY_SUPPORTED"),
                    "SL_verification_status": prop.get("review_status", "pending_review"),
                    "SL_coverage_state": prop.get("coverage_state", "INSUFFICIENT_EVIDENCE"),
                    "SL_source_category": prop.get("source_category", "derived"),
                    "SL_copy_permitted": copy_ok,
                    "SL_distribution_allowed": dist_allowed,
                    "SL_evidence_ref_count": prop.get("evidence_ref_count") or len(prop.get("evidence_indices") or prop.get("evidence_refs") or []),
                    # 正文_受限：门禁拦截
                    "命题正文_受限": DENY_PLACEHOLDER if not (dist_allowed and copy_ok)
                                    else prop.get("proposition", prop.get("text", DENY_PLACEHOLDER)),
                }
                try:
                    status, record_id = self._upsert_with_retry(
                        "技术语义知识库",
                        f"prop:{fields['SL_proposition_id']}",
                        fields, identity_field)
                    results.append({"proposition_id": fields["SL_proposition_id"],
                                    "repository_id": rid, "status": status})
                except FeishuError as e:
                    results.append({"proposition_id": fields["SL_proposition_id"],
                                    "repository_id": rid, "status": "FAILED", "error": e.to_dict()})
        return results

    # ---------- 全量 ----------
    def run_full_sync(self) -> FeishuSyncResult:
        result = FeishuSyncResult()
        result.projects = self.sync_projects()
        result.snapshots = self.sync_snapshots()
        result.propositions = self.sync_propositions()
        # 全部项目都有 FAILED 时不抛整体异常（失败隔离）
        return result
