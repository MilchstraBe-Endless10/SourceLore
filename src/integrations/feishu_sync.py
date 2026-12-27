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
from . import distribution_policy as POLICY


class SourceLoreReader:
    """封装正式 CLI 的只读调用。"""

    def __init__(self, launcher_path: str, data_root: str):
        self.launcher = launcher_path
        self.data_root = data_root
        self._repos_cache: list[dict[str, Any]] | None = None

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
        try:
            result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": f"timeout after {timeout}s", "timeout": True}
        if result.returncode != 0:
            return {"ok": False, "error": result.stderr.strip(), "exit_code": result.returncode}
        try:
            return json.loads(result.stdout) if result.stdout else {"ok": True}
        except json.JSONDecodeError:
            return {"ok": False, "error": "invalid_json", "stdout": result.stdout[:500]}

    def list_repositories(self) -> list[dict[str, Any]]:
        if self._repos_cache is not None:
            return self._repos_cache
        out = self._run("repositories", timeout=180)
        if not out.get("ok"):
            raise FeishuError("LOCAL_READ_FAILED", f"repositories 读取失败: {out}", {"result": out})
        self._repos_cache = out.get("repositories", [])
        return self._repos_cache

    def semantic_query(self, repo_id: str) -> list[dict[str, Any]]:
        out = self._run("semantic-query", repo_id, timeout=180)
        if not out.get("ok"):
            return []   # 语义命题可能未建立，返回空
        return out.get("propositions") or out.get("items") or []


class FeishuSyncResult:
    def __init__(self):
        self.projects = []      # [repo_id -> {created, updated, failed}]
        self.snapshots = []
        self.propositions = []
        self.tasks = []         # 研究与维护任务 upsert 结果（P3）
        self.audit = []         # 同步与操作日志写入结果（P3）
        self.tiers = {t: 0 for t in POLICY.TIER_ORDER}   # 三档计数
        self.policy_version = POLICY.POLICY_VERSION
        self.body_allowed = 0
        self.retry_count = 0
        self.errors = []

    def summary(self) -> dict[str, Any]:
        return {
            "projects": len(self.projects),
            "snapshots": len(self.snapshots),
            "propositions": len(self.propositions),
            "tasks": len(self.tasks),
            "audit_rows": len(self.audit),
            "tiers": dict(self.tiers),
            "body_allowed": self.body_allowed,
            "policy_version": self.policy_version,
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
    def _fields_of(self, table_name: str) -> set[str]:
        """线上表实际存在的字段名（缓存）。

        迁移（tools/feishu_policy_migration.py）未执行时，新字段还不存在；
        写入不存在的字段会让飞书报 FieldNameNotFound 并整批失败。
        所以这里把未知字段剔掉，保证向后兼容：先跑通同步，再补迁移。
        """
        cache = getattr(self, "_field_cache", None)
        if cache is None:
            cache = self._field_cache = {}
        if table_name not in cache:
            tid = self.tids.get(table_name)
            names: set[str] = set()
            if tid:
                try:
                    names = {f.get("field_name") for f in
                             self.adapter.list_fields(self.adapter.state["app_token"], tid)}
                except FeishuError:
                    names = set()
            cache[table_name] = names
        return cache[table_name] or set()

    def _prune(self, table_name: str, fields: dict[str, Any]) -> dict[str, Any]:
        have = self._fields_of(table_name)
        if not have:
            return fields
        return {k: v for k, v in fields.items() if k in have}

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

    # ---------- 3) 技术语义知识库（三级策略 + 字段级门禁） ----------
    def sync_propositions(self, result: "FeishuSyncResult | None" = None) -> list[dict[str, Any]]:
        table = self._table("技术语义知识库")
        identity_field = next(f["name"] for f in table["fields"] if f.get("identity"))
        results = []
        self._last_tasks = []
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
                verdict = POLICY.classify(prop)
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
                    # 正文_受限：由策略判定（deny 一律占位，其他档仍需两个授权位为真）
                    "命题正文_受限": DENY_PLACEHOLDER if not verdict["body_allowed"]
                                    else prop.get("proposition", prop.get("text", DENY_PLACEHOLDER)),
                    # P3 新增（字段不存在时由 _prune 剔掉，保证未迁移也能跑）
                    "SL_distribution_tier": verdict["tier"],
                    "SL_policy_reason": verdict["reason"],
                }
                if verdict["needs_task"]:
                    self._last_tasks.append(
                        POLICY.make_task_fields(prop, verdict) | {"_rid": rid})
                if result is not None:
                    result.tiers[verdict["tier"]] = result.tiers.get(verdict["tier"], 0) + 1
                    if verdict["body_allowed"]:
                        result.body_allowed += 1
                try:
                    status, record_id = self._upsert_with_retry(
                        "技术语义知识库",
                        f"prop:{fields['SL_proposition_id']}",
                        self._prune("技术语义知识库", fields), identity_field)
                    results.append({"proposition_id": fields["SL_proposition_id"],
                                    "repository_id": rid, "status": status,
                                    "tier": verdict["tier"],
                                    "body": "ALLOW" if verdict["body_allowed"] else "DENY"})
                except FeishuError as e:
                    results.append({"proposition_id": fields["SL_proposition_id"],
                                    "repository_id": rid, "status": "FAILED", "error": e.to_dict()})
        return results

    # ---------- 4) 研究与维护任务（P3：策略自动生成待办） ----------
    def sync_tasks(self) -> list[dict[str, Any]]:
        """把「该补证据 / 该复核授权」的命题写成待办任务。

        只写元数据（task_key / 类型 / 主题 / 状态），不写命题正文。
        """
        table = self._table("研究与维护任务")
        identity_field = next(f["name"] for f in table["fields"] if f.get("identity"))
        results = []
        for task in getattr(self, "_last_tasks", []):
            fields = {k: v for k, v in task.items() if not k.startswith("_")}
            try:
                status, rid = self._upsert_with_retry(
                    "研究与维护任务", fields["SL_task_key"],
                    self._prune("研究与维护任务", fields), identity_field)
                results.append({"task_key": fields["SL_task_key"], "status": status})
            except FeishuError as e:
                results.append({"task_key": fields.get("SL_task_key"), "status": "FAILED",
                                "error": e.to_dict()})
        return results

    # ---------- 5) 同步与操作日志（P3：审计视图的数据源） ----------
    def write_audit_log(self, result: "FeishuSyncResult") -> list[dict[str, Any]]:
        """每个操作一行审计记录（含计数、策略版本、网络请求数）。

        SL_time 是 created_time，由飞书自动生成，不写。
        备注_人工 是 HUMAN 权限字段，结对不写。
        """
        table = self._table("同步与操作日志")
        identity_field = next(f["name"] for f in table["fields"] if f.get("identity"))
        run_id = int(time.time() * 1000)
        net = getattr(self.adapter, "write_requests", 0)
        ops = [
            ("sync_projects", result.projects, "repository_id"),
            ("sync_snapshots", result.snapshots, "snapshot_key"),
            ("sync_propositions", result.propositions, "repository_id"),
            ("sync_tasks", result.tasks, "task_key"),
        ]
        rows = []
        for op, items, key in ops:
            per_repo: dict[str, dict[str, int]] = {}
            for it in items:
                rid = str(it.get(key) or "(aggregate)")
                st = str(it.get("status") or "")
                d = per_repo.setdefault(rid, {"created": 0, "updated": 0, "failed": 0, "other": 0})
                if st == "CREATED":
                    d["created"] += 1
                elif st == "UPDATED":
                    d["updated"] += 1
                elif st == "FAILED":
                    d["failed"] += 1
                else:
                    d["other"] += 1
            if not per_repo:
                per_repo = {"(none)": {"created": 0, "updated": 0, "failed": 0, "other": 0}}
            for rid, c in sorted(per_repo.items()):
                err = next((str(i.get("error", {}).get("code", ""))
                            for i in items if str(i.get(key) or "") == rid and i.get("status") == "FAILED"), "")
                fields = POLICY.audit_fields(
                    repository_id=rid, operation=op,
                    local_result="SUCCESS",
                    feishu_result="FAILED" if c["failed"] else "SUCCESS",
                    error_code=err, retry_count=result.retry_count,
                    network_requests=net)
                fields["SL_created_count"] = c["created"]
                fields["SL_updated_count"] = c["updated"] + c["other"]
                # denied = 本次被策略/授权位拦下正文的条数（仅命题同步有意义）
                fields["SL_denied_count"] = (max(0, len(result.propositions) - result.body_allowed)
                                             if op == "sync_propositions" else 0)
                fields["SL_policy_version"] = result.policy_version
                fields["SL_sync_id"] = f"{op}:{rid}:{run_id}"
                try:
                    status, rec = self._upsert_with_retry(
                        "同步与操作日志", fields["SL_sync_id"],
                        self._prune("同步与操作日志", fields), identity_field)
                    rows.append({"sync_id": fields["SL_sync_id"], "status": status})
                except FeishuError as e:
                    rows.append({"sync_id": fields["SL_sync_id"], "status": "FAILED",
                                 "error": e.to_dict()})
        return rows

    # ---------- 全量 ----------
    def run_full_sync(self) -> FeishuSyncResult:
        result = FeishuSyncResult()
        # 身份索引每轮重建：上一轮新建的记录必须重新分页扫到
        reset = getattr(self.adapter, "reset_identity_index", None)
        if callable(reset):
            reset()
        result.projects = self.sync_projects()
        result.snapshots = self.sync_snapshots()
        result.propositions = self.sync_propositions(result)
        result.tasks = self.sync_tasks()
        # 审计日志失败不影响主同步（失败隔离）
        try:
            result.audit = self.write_audit_log(result)
        except FeishuError as e:
            result.errors.append({"op": "write_audit_log", "error": e.to_dict()})
        # 全部项目都有 FAILED 时不抛整体异常（失败隔离）
        return result
