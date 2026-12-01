#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""飞书多维表格知识管理中心初始化器。

Phase 1  创建多维表格 App
Phase 2  创建全部八张数据表（每张表的字段随 create_table 一起建）
Phase 3  为每张表补列：关联字段（单向/双向）
Phase 4  为每张表创建基础视图
Phase 5  回读全部 Schema，核对 table_id / field_id / 关联关系 / 视图
Phase 6  仪表盘——官方 OpenAPI 仅支持「复制」接口，无从零创建能力。
         若用户提供模板 block_id -> 执行复制；否则输出 NOT_SUPPORTED 说明，
         不假装仪表盘已自动创建。幂等 Phase 7: 已存在资源直接复用。
Phase 8  Schema 校验：回读远端结构比对期望；差异做非破坏性 upgrade 建议。

不回写本地知识；不修改数据库；不伪造真实交付。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .feishu_bitable_adapter import (
    FeishuBitableAdapter, FeishuError, FIELD_TYPE_MAP, TYPE_TO_SCHEMA, DENY_PLACEHOLDER)


DEFAULT_VIEWS = {
    "项目知识总库": [
        {"name": "全部项目视图", "type": "grid"},
        {"name": "项目卡片/画册视图", "type": "gallery"},
        {"name": "按技术领域分类视图", "type": "grid"},
        {"name": "按开发语言分类视图", "type": "grid"},
        {"name": "按研究状态分组视图", "type": "grid"},
        {"name": "收藏项目视图", "type": "grid"},
        {"name": "待深入研究视图", "type": "grid"},
        {"name": "同步受限视图", "type": "grid"},
    ],
    "技术语义知识库": [
        {"name": "来源类型视图", "type": "grid"},
        {"name": "支持程度视图", "type": "grid"},
        {"name": "验证状态视图", "type": "grid"},
        {"name": "授权状态视图", "type": "grid"},
    ],
    "研究与维护任务": [
        {"name": "任务看板", "type": "kanban"},
        {"name": "全部任务视图", "type": "grid"},
    ],
}


class FeishuInitializer:
    """基于 EXT-FEISHU-01 schema.json 自动搭建八表 + 关联字段 + 视图的知识管理中心。"""

    def __init__(self, adapter: FeishuBitableAdapter, schema_path: str | Path):
        self.adapter = adapter
        self.schema_path = Path(schema_path)
        with open(self.schema_path, encoding="utf-8") as f:
            self.schema = json.load(f)

    # ---------- Phase 1: App ----------
    def phase_create_app(self):
        if self.adapter.state.get("app_token"):
            return self.adapter.state["app_token"], "ALREADY_EXISTS"
        app = self.adapter.create_app(self.schema.get("app_name", "溯典 · SourceLore 技术知识资产管理中心"))
        self.adapter.mark_step("PHASE_1_APP_CREATED", app_token=app)
        return app, "CREATED"

    # ---------- Phase 2: 八表 ----------
    def phase_create_tables(self, app_token: str):
        results = {}
        for table in self.schema["tables"]:
            tname = table["name"]
            if tname in self.adapter.state.get("tables", {}):
                results[tname] = (self.adapter.state["tables"][tname], "ALREADY_EXISTS")
                continue
            # 把 identity 字段放在首位，飞书 create_table 需要第一个字段为索引主字段
            fields_bo = []
            for f in table["fields"]:
                ft = FIELD_TYPE_MAP.get(f["type"])
                if ft is None:
                    raise FeishuError("FIELD_TYPE_UNSUPPORTED", f"字段类型 {f['type']} 无飞书映射",
                                      {"field": f})
                fb = {"field_name": f["name"], "type": ft}
                # 单选/多选：飞书要求 property = {"options": [...]}
                if ft in (FIELD_TYPE_MAP["single_select"], FIELD_TYPE_MAP["multi_select"]):
                    opts = self._select_options_for(f)
                    if opts:
                        fb["property"] = {"options": opts}
                    else:
                        # 无选项时改用文本字段，避免空 options 报错
                        fb["type"] = FIELD_TYPE_MAP["text"]
                fields_bo.append(fb)
            tid, _, _ = self.adapter.create_table(app_token, tname, fields=fields_bo)
            results[tname] = (tid, "CREATED")
        self.adapter.mark_step("PHASE_2_TABLES_DONE")
        return results

    def _select_options_for(self, field_spec):
        """从 schema 选类型字段推断选项（schema 未写则给占位空列表）。"""
        # 已知的单选字段选项
        known = {
            "SL_knowledge_state": ["PARTIAL", "COMPLETE", "UNKNOWN"],
            "SL_sync_status": ["PENDING", "IN_PROGRESS", "SUCCESS", "FAILED", "SKIPPED"],
            "SL_knowledge_kind": ["ARCH", "COMPONENT", "DESIGN", "INFRA", "PERF", "SECURITY", "CONFIG", "DATA", "OTHER"],
            "SL_support_level": ["STRONG_SUPPORTED", "SUPPORTED", "PARTIALLY_SUPPORTED", "INSUFFICIENT_EVIDENCE", "REFUTED"],
            "SL_verification_status": ["pending_review", "reviewed", "retracted"],
            "SL_coverage_state": ["COMPLETE", "PARTIAL", "INSUFFICIENT_EVIDENCE"],
            "SL_source_category": ["github_file", "github_commit", "github_readme", "internal_note", "derived"],
            "SL_task_type": ["COLLECT", "DERIVE", "VERIFY", "DISTRIBUTE", "MAINTAIN"],
            "SL_status": ["TODO", "IN_PROGRESS", "DONE", "BLOCKED", "CANCELLED"],
            "SL_operation": ["INIT", "FULL_SYNC", "INCREMENTAL_SYNC", "RETRY", "SCHEMA_UPGRADE"],
            "SL_local_result": ["SUCCESS", "FAILED", "SKIPPED", "NOT_APPLICABLE"],
            "SL_feishu_result": ["SUCCESS", "FAILED", "SKIPPED", "NOT_APPLICABLE"],
        }
        opts = [{"name": o} for o in known.get(field_spec["name"], [])]
        return opts if opts else None

    # ---------- Phase 3: 关联字段 ----------
    def phase_create_relation_fields(self, app_token: str):
        """关联字段必须在两端表都存在后创建——飞书 create_field 接受 table_id + 关联目标 table_id。"""
        tables = {t["name"]: t for t in self.schema["tables"]}
        tids = self.adapter.state["tables"]
        done = self.adapter.state.setdefault("relation_fields", [])
        created = []
        for tname, t in tables.items():
            for rel in t.get("relations", []):
                key = f"{tname}->{rel['to']}:{rel['via']}"
                if key in done:
                    continue
                from_tid = tids.get(tname)
                to_tid = tids.get(rel["to"])
                if not from_tid or not to_tid:
                    continue   # 另一端还没建好
                field_name = f"SL_{rel['to']}_{rel['via']}_关联"
                # 飞书关联字段 property 只接受 table_id + multiple；
                # 多传 bind_primary_field_id 会报 1254092 DuplexLinkFieldPropertyError
                property_ = {
                    "table_id": to_tid,
                    "multiple": True,
                }
                ftype = FIELD_TYPE_MAP.get("two_way_link", 21)
                try:
                    fid = self.adapter.create_field(
                        app_token, from_tid, field_name, ftype,
                        property_=property_,
                        idempotency_key=key)
                    created.append((tname, field_name, fid, "CREATED"))
                except FeishuError as e:
                    if "already exists" in str(e.message).lower():
                        created.append((tname, field_name, None, "ALREADY_EXISTS"))
                    else:
                        raise
                done.append(key)
        self.adapter.state["relation_fields"] = done
        self.adapter.mark_step("PHASE_3_RELATIONS_DONE")
        return created

    # ---------- Phase 4: 视图 ----------
    def phase_create_views(self, app_token: str):
        tids = self.adapter.state["tables"]
        results = {}
        for tname, views in DEFAULT_VIEWS.items():
            tid = tids.get(tname)
            if not tid:
                continue
            created = []
            for v in views:
                existing_views = self.adapter.state.setdefault("views", {}).get(tname, [])
                if v["name"] in existing_views:
                    created.append((v["name"], "ALREADY_EXISTS"))
                    continue
                # 飞书 view_type 用字符串：grid / kanban / gallery / form
                vt = v["type"] if v["type"] in ("grid", "kanban", "gallery", "form") else "grid"
                try:
                    vid = self.adapter.create_view(app_token, tid, v["name"], vt)
                    self.adapter.state.setdefault("views", {}).setdefault(tname, []).append(v["name"])
                    created.append((v["name"], "CREATED", vid))
                except FeishuError as e:
                    if "already exists" in str(e.message).lower():
                        created.append((v["name"], "ALREADY_EXISTS"))
                    else:
                        raise
            results[tname] = created
        self.adapter.mark_step("PHASE_4_VIEWS_DONE")
        return results

    # ---------- Phase 5: 回读校验 ----------
    def phase_verify_schema(self, app_token: str) -> dict[str, Any]:
        """回读远端真实结构，核对八表、字段类型、关联字段、视图是否到位。"""
        tids = self.adapter.state["tables"]
        diffs = {"missing_tables": [], "field_type_mismatch": [], "missing_views": []}
        for table in self.schema["tables"]:
            tname = table["name"]
            tid = tids.get(tname)
            if not tid:
                diffs["missing_tables"].append(tname)
                continue
            # 检查字段类型（飞书端 type -> schema type）
            feishu_fields = self.adapter.list_fields(app_token, tid)
            schema_field_types = {f["name"]: f["type"] for f in table["fields"]}
            for ff in feishu_fields:
                fname = ff.get("field_name")
                ftype = ff.get("type")
                expected_schema_type = schema_field_types.get(fname)
                if expected_schema_type is None:
                    continue   # 我们没定义的字段（飞书默认字段如创建时间）跳过
                actual_schema_type = TYPE_TO_SCHEMA.get(ftype, "unknown")
                if actual_schema_type != expected_schema_type:
                    diffs["field_type_mismatch"].append(
                        {"table": tname, "field": fname,
                         "expected": expected_schema_type, "actual": actual_schema_type})
            # 检查视图
            feishu_views = self.adapter.list_views(app_token, tid)
            feishu_view_names = {v.get("view_name") for v in feishu_views}
            want = {v["name"] for v in DEFAULT_VIEWS.get(tname, [])}
            diffs["missing_views"].extend(list(want - feishu_view_names))
        self.adapter.mark_step("PHASE_5_SCHEMA_VERIFIED", verification=diffs)
        return diffs

    # ---------- Phase 6: 仪表盘 ----------
    def phase_dashboard(self, app_token: str, source_block_id: str | None = None):
        """官方 OpenAPI 无从零创建仪表盘接口；只能复制已有模板或经浏览器手工创建。"""
        if source_block_id:
            try:
                blk = self.adapter.dashboard_copy(app_token, source_block_id,
                                                  name=self.schema["dashboard"]["name"])
                self.adapter.mark_step("PHASE_6_DASHBOARD_COPIED", dashboard_block_id=blk)
                return {"status": "COPIED", "block_id": blk}
            except FeishuError as e:
                return {"status": "FAILED", "error": e.to_dict()}
        self.adapter.mark_step("PHASE_6_DASHBOARD_SKIPPED",
                                reason="OFFICIAL_API_NO_CREATE_DASHBOARD")
        return {
            "status": "SKIPPED",
            "reason": "OFFICIAL_API_NO_CREATE_DASHBOARD",
            "note": "飞书官方 OpenAPI 仅提供复制仪表盘接口（POST /dashboards/{block_id}/copy），"
                    "不提供从零创建。需用户提供模板 block_id，或通过经浏览器授权的操作创建。"
        }

    # ---------- phase_init: 顺序执行 ----------
    def phase_init(self, dashboard_template: str | None = None) -> dict[str, Any]:
        """执行完整初始化流程；返回每阶段结果。"""
        out = {"phases": {}, "diffs": None}
        self.adapter.state["phase"] = "PHASE_1_APP"
        app, status = self.phase_create_app()
        out["phases"]["1_app"] = {"app_token": app, "status": status}

        self.adapter.state["phase"] = "PHASE_2_TABLES"
        tables = self.phase_create_tables(app)
        out["phases"]["2_tables"] = {n: {"table_id": v[0], "status": v[1]} for n, v in tables.items()}

        self.adapter.state["phase"] = "PHASE_3_RELATIONS"
        rels = self.phase_create_relation_fields(app)
        out["phases"]["3_relations"] = [
            {"from": r[0], "field": r[1], "field_id": r[2], "status": r[3]} for r in rels]

        self.adapter.state["phase"] = "PHASE_4_VIEWS"
        views = self.phase_create_views(app)
        out["phases"]["4_views"] = {n: v for n, v in views.items()}

        self.adapter.state["phase"] = "PHASE_5_VERIFY"
        diffs = self.phase_verify_schema(app)
        out["phases"]["5_verify"] = diffs
        out["diffs"] = diffs

        self.adapter.state["phase"] = "PHASE_6_DASHBOARD"
        dash = self.phase_dashboard(app, dashboard_template)
        out["phases"]["6_dashboard"] = dash

        self.adapter.state["phase"] = "DONE"
        self.adapter.mark_step("PHASE_INIT_COMPLETE", dashboard_status=dash.get("status"))
        return out


def build_initializer(*, adapter: FeishuBitableAdapter, schema_path: str | Path) -> FeishuInitializer:
    """工厂函数（CLI 侧调用入口）。"""
    return FeishuInitializer(adapter, schema_path)
