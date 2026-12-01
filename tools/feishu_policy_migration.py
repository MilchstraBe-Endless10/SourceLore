#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EXT-FEISHU-03 迁移：给飞书表加上「分发档位 / 审计计数」字段，并建审计视图。

默认 dry-run，只打印将要做的写操作；`--apply` 才真的调飞书 API。

新增字段
--------
技术语义知识库
    SL_distribution_tier  单选 public | org_internal | deny   （三级策略档位）
    SL_policy_reason      文本  判定理由（可直接审计"为什么这条不发"）
同步与操作日志
    SL_created_count      数字  本次新建记录数
    SL_updated_count      数字  本次更新记录数
    SL_denied_count       数字  本次被策略拦下的条数
    SL_policy_version     文本  当时生效的策略版本

视图
----
技术语义知识库 -> 「分发审计（deny 优先）」，按 SL_distribution_tier 排序。

同时把字段写回 progress/ext-feishu-schema.json，保证 schema 与线上表一致
（否则 feishu init 在新空间重建时会缺字段）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("src", "src/integrations", "src/skill_interface"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from integrations.feishu_bitable_adapter import FIELD_TYPE_MAP   # noqa: E402
import distribution_policy as POLICY                              # noqa: E402

SCHEMA_PATH = ROOT / "progress" / "ext-feishu-schema.json"
STATE_PATH = ROOT / "progress" / ".feishu_init_state.json"

NEW_FIELDS = {
    "技术语义知识库": [
        {"name": "SL_distribution_tier", "type": "single_select",
         "options": list(POLICY.TIER_ORDER), "permission": "AUTO",
         "desc": "三级分发策略档位（distribution_policy/1 判定，非人工）"},
        {"name": "SL_policy_reason", "type": "text", "permission": "AUTO",
         "desc": "档位判定理由，机器可读，供审计"},
    ],
    "同步与操作日志": [
        {"name": "SL_created_count", "type": "number", "permission": "AUTO",
         "desc": "本次新建记录数"},
        {"name": "SL_updated_count", "type": "number", "permission": "AUTO",
         "desc": "本次更新记录数"},
        {"name": "SL_denied_count", "type": "number", "permission": "AUTO",
         "desc": "本次被策略拦下（写占位符/跳过）的条数"},
        {"name": "SL_policy_version", "type": "text", "permission": "AUTO",
         "desc": "当时生效的分发策略版本"},
    ],
}

AUDIT_VIEW = {"table": "技术语义知识库", "name": "分发审计（deny 优先）",
              "sort_field": "SL_distribution_tier"}


def _make_adapter():
    sys.path.insert(0, str(ROOT / "src" / "skill_interface"))
    import feishu_cli
    return feishu_cli._make_adapter()


def plan() -> list[dict]:
    steps = []
    for tname, fields in NEW_FIELDS.items():
        for f in fields:
            steps.append({"op": "create_field", "table": tname, "field": f["name"],
                          "type": f["type"], "options": f.get("options")})
    steps.append({"op": "create_view", "table": AUDIT_VIEW["table"], "view": AUDIT_VIEW["name"]})
    steps.append({"op": "patch_view_sort", "table": AUDIT_VIEW["table"],
                  "sort_field": AUDIT_VIEW["sort_field"]})
    steps.append({"op": "update_schema_json", "path": str(SCHEMA_PATH)})
    return steps


def apply(adapter, *, yes: bool) -> dict:
    out = {"ok": True, "created_fields": [], "views": [], "errors": []}
    if not adapter.state.get("app_token"):
        return {"ok": False, "error": "FEISHU_NOT_INITIALIZED"}
    app = adapter.state["app_token"]
    tables = adapter.state.get("tables", {})
    for tname, fields in NEW_FIELDS.items():
        tid = tables.get(tname)
        if not tid:
            out["errors"].append({"table": tname, "error": "TABLE_NOT_INITIALIZED"})
            continue
        existing = {f.get("field_name") for f in adapter.list_fields(app, tid)}
        for f in fields:
            if f["name"] in existing:
                out["created_fields"].append({"table": tname, "field": f["name"],
                                              "status": "ALREADY_EXISTS"})
                continue
            prop = None
            if f["type"] == "single_select":
                prop = {"options": [{"name": o} for o in f.get("options") or []]}
            try:
                fid = adapter.create_field(app, tid, f["name"], FIELD_TYPE_MAP[f["type"]],
                                           property_=prop,
                                           idempotency_key=f"ext03:{tname}:{f['name']}")
                out["created_fields"].append({"table": tname, "field": f["name"],
                                              "status": "CREATED", "field_id": fid})
            except Exception as e:
                out["errors"].append({"table": tname, "field": f["name"],
                                      "error": f"{type(e).__name__}: {e}"})
                out["ok"] = False
    # 审计视图
    tid = tables.get(AUDIT_VIEW["table"])
    if tid:
        try:
            views = adapter.list_views(app, tid)
            have = {v.get("view_name") for v in views}
            if AUDIT_VIEW["name"] in have:
                vid = next(v.get("view_id") for v in views
                           if v.get("view_name") == AUDIT_VIEW["name"])
                out["views"].append({"name": AUDIT_VIEW["name"], "status": "ALREADY_EXISTS"})
            else:
                vid = adapter.create_view(app, tid, AUDIT_VIEW["name"], "grid",
                                          idempotency_key="ext03:audit_view")
                out["views"].append({"name": AUDIT_VIEW["name"], "status": "CREATED",
                                     "view_id": vid})
            if vid:
                # 视图排序：官方只有 PATCH（PUT 返回 404，实测）
                adapter._request(
                    "PATCH", f"/bitable/v1/apps/{app}/tables/{tid}/views/{vid}",
                    body={"sort": [{"field_name": AUDIT_VIEW["sort_field"], "desc": False}],
                          "view_name": AUDIT_VIEW["name"]}, write=True)
                out["views"].append({"status": "SORT_SET", "view_id": vid})
        except Exception as e:
            out["errors"].append({"op": "view", "error": f"{type(e).__name__}: {e}"})
            out["ok"] = False
    return out


def update_schema(*, apply_write: bool) -> dict:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    by_name = {t["name"]: t for t in schema["tables"]}
    changed = []
    for tname, fields in NEW_FIELDS.items():
        t = by_name.get(tname)
        if not t:
            continue
        have = {f["name"] for f in t["fields"]}
        for f in fields:
            if f["name"] in have:
                continue
            spec = {"name": f["name"], "type": f["type"], "permission": f["permission"],
                    "desc": f["desc"]}
            if f.get("options"):
                spec["options"] = f["options"]
            t["fields"].append(spec)
            changed.append(f"{tname}.{f['name']}")
    if "distribution_policy" not in schema:
        schema["distribution_policy"] = {}
    schema["distribution_policy"] = {
        "version": POLICY.POLICY_VERSION,
        "tiers": [{"tier": t, "label": POLICY.TIER_LABEL[t]} for t in POLICY.TIER_ORDER],
        "fail_closed": True,
        "decided_by": "src/integrations/distribution_policy.py",
        "note": "档位由代码判定，人工只改授权位（distribution_allowed/copy_permitted），不改档位。",
    }
    if changed or "distribution_policy" in schema:
        if apply_write:
            SCHEMA_PATH.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
    return {"schema_version": schema.get("schema_version"),
            "fields_added_to_schema": changed,
            "distribution_policy": schema["distribution_policy"],
            "written": apply_write}


def main() -> int:
    ap = argparse.ArgumentParser(description="EXT-FEISHU-03 字段/视图迁移")
    ap.add_argument("--apply", action="store_true", help="真正调用飞书写 API")
    ap.add_argument("--schema-only", action="store_true", help="只更新本地 schema JSON")
    a = ap.parse_args()

    result = {"tool": "feishu_policy_migration/1", "dry_run": not a.apply,
              "space_authorized": os.environ.get(
                  "SOURCELORE_FEISHU_SPACE_AUTHORIZED", "").lower() in ("1", "true", "yes")}
    result["plan"] = plan()

    if a.apply:
        ad = _make_adapter()
        chk = ad.check_config()
        if not chk.get("ok"):
            print(json.dumps({"ok": False, "config": chk}, ensure_ascii=False, indent=2))
            return 4
        result["feishu"] = apply(ad, yes=True)
        result["write_requests"] = ad.write_requests
        result["schema"] = update_schema(apply_write=result["feishu"]["ok"])
    else:
        result["feishu"] = "DRY_RUN（未调用任何写 API）"
        result["schema"] = update_schema(apply_write=a.schema_only)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok", True) else 4


if __name__ == "__main__":
    sys.exit(main())
