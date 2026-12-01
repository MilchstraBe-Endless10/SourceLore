#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""方案 A · Obscura 语义命题分发授权变更工具（可回滚）

背景
----
Obscura 的 35 条语义命题全部为 `copy_permitted=false` + `distribution_allowed=false`，
继承历史 SYNTHETIC_FIXTURE 标记。FeishuSyncer 因此对 `命题正文_受限` 一律写
`NOT_SYNCED_DENY` 占位符（src/integrations/feishu_sync.py:225 的双条件门禁）。

飞书端不存在任何拦截（已用对照实验证明：写入中文技术文本返回 code=0 并成功回读）。
所以要让正文进入飞书，只能改本地授权标记。

设计约束
--------
A 层（assets 表）不可变：`assets_no_update` / `assets_no_delete` 触发器会 ABORT。
因此本工具**不就地修改任何旧资产**，而是：
  1. 读取当前指针（current_view）指向的资产 payload
  2. 复制 payload，仅改 copy_permitted / distribution_allowed 两个字段
  3. 用 semantic_store.ingest_proposition 追加一个新版本（asset_version+1）
  4. 推进 current_view 指针到新版本
旧版本字节原样保留，因此回滚 = 把指针推回旧 asset_id。

用法
----
  # 预览（默认，零写入）
  python3 scripts/grant_distribution_obscura.py --dry-run

  # 实际授权（只对 --include-verified-only 之外的清单）
  python3 scripts/grant_distribution_obscura.py --apply

  # 回滚到授权前版本
  python3 scripts/grant_distribution_obscura.py --rollback

  # 回读验证
  python3 scripts/grant_distribution_obscura.py --verify

安全
----
- 默认 --dry-run，必须显式 --apply 才写
- 只处理 repository_id=1209343409 且 source_category=documentation_self_report 的命题
- 永不处理 source_category=unverified（无证据，不应授权）
- 每次写入前记录 old_asset_id，写入后写一份 JSON 清单用于回滚
- 不删除、不修改任何旧资产
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "src" / "storage"))
sys.path.insert(0, str(PROJECT_ROOT / "src" / "semantic_knowledge"))
sys.path.insert(0, str(PROJECT_ROOT / "src" / "skill_interface"))

REPO_ID = "1209343409"
TARGET_CATEGORY = "documentation_self_report"
MANIFEST_DIR = PROJECT_ROOT / "progress"


def _data_root() -> str:
    v = os.environ.get("SOURCELORE_DATA_ROOT")
    if v:
        return v
    return str(Path.home() / ".sourcelore")


def _open_store():
    import knowledge_store  # type: ignore
    from paths import db_path  # type: ignore
    db = str(db_path(_data_root()))
    if not Path(db).exists():
        raise SystemExit(f"知识库不存在: {db}")
    return knowledge_store.KnowledgeStore(db, create=False)


def _candidates(store) -> list[dict]:
    """列出待授权命题：仅 semantic_proposition + documentation_self_report，排除 unverified。"""
    rows = store.conn.execute(
        "SELECT cv.current_asset_id, cv.logical_identity, a.payload_json, a.asset_version, a.asset_type "
        "FROM current_view cv JOIN assets a ON a.asset_id = cv.current_asset_id "
        "WHERE cv.repository_id = ? AND a.asset_type = 'semantic_proposition'",
        (REPO_ID,)).fetchall()
    out = []
    for r in rows:
        payload = json.loads(r["payload_json"])
        if payload.get("schema_version") is None and "proposition" not in payload:
            continue
        cat = payload.get("source_category")
        if cat != TARGET_CATEGORY:
            continue
        out.append({
            "asset_id": r["current_asset_id"],
            "asset_version": r["asset_version"],
            "proposition_id": payload.get("proposition_id"),
            "subject": payload.get("subject"),
            "source_category": cat,
            "support_level": payload.get("support_level"),
            "copy_permitted": payload.get("copy_permitted"),
            "distribution_allowed": payload.get("distribution_allowed"),
            "proposition_head": (payload.get("proposition") or "")[:70],
            "_payload": payload,
        })
    out.sort(key=lambda x: x["proposition_id"] or "")
    return out


def cmd_dry_run() -> int:
    store = _open_store()
    try:
        items = _candidates(store)
        total = store.conn.execute(
            "SELECT count(*) FROM current_view cv JOIN assets a ON a.asset_id = cv.current_asset_id "
            "WHERE cv.repository_id = ? AND a.asset_type = 'semantic_proposition'",
            (REPO_ID,)).fetchone()[0]
        print(json.dumps({
            "mode": "DRY_RUN",
            "repository_id": REPO_ID,
            "total_propositions_in_current_view": total,
            "eligible_for_grant": len(items),
            "excluded": {
                "source_category_unverified": total - len(items),
                "reason": "unverified 无证据支撑，不纳入授权",
            },
            "change": {
                "copy_permitted": "false -> true",
                "distribution_allowed": "false -> true",
                "other_fields": "unchanged",
            },
            "write_plan": "append new asset_version, advance current_view pointer (A layer immutable preserved)",
            "items": [{k: v for k, v in it.items() if not k.startswith("_")} for it in items],
            "network_requests": 0,
            "wrote_assets": 0,
        }, ensure_ascii=False, indent=2))
        return 0
    finally:
        store.close()


def cmd_apply() -> int:
    import semantic_store as SS  # type: ignore
    store = _open_store()
    manifest = {
        "operation": "GRANT_DISTRIBUTION",
        "repository_id": REPO_ID,
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "data_root": _data_root(),
        "changes": [],
        "skipped": [],
        "errors": [],
    }
    try:
        items = _candidates(store)
        if not items:
            print(json.dumps({"ok": True, "state": "NOTHING_TO_DO",
                              "detail": "没有符合条件的命题（可能已授权）"},
                             ensure_ascii=False, indent=2))
            return 0

        for it in items:
            payload = json.loads(json.dumps(it["_payload"]))
            if payload.get("copy_permitted") is True and payload.get("distribution_allowed") is True:
                manifest["skipped"].append({"proposition_id": it["proposition_id"],
                                            "reason": "ALREADY_GRANTED"})
                continue
            old_asset_id = it["asset_id"]
            old_version = it["asset_version"]

            # ★ 顶层的 copy_permitted / distribution_allowed 是 content_payload() 里
            #   `all(e.copy_permitted for e in evidence)` 的派生计算值，不可直接赋值
            #   （写了也会被重算覆盖）。真正的授权位在 evidence 层，必须逐条改。
            ev = payload.get("evidence") or []
            if not isinstance(ev, list) or not ev:
                manifest["errors"].append({
                    "proposition_id": it["proposition_id"],
                    "error": "EMPTY_EVIDENCE_REFUSED",
                    "detail": "evidence 为空时 all([]) 会恒真导致误授权，拒绝处理",
                })
                continue
            changed_ev = 0
            for e in ev:
                if not isinstance(e, dict):
                    continue
                if e.get("copy_permitted") is not True or e.get("distribution_allowed") is not True:
                    e["copy_permitted"] = True
                    e["distribution_allowed"] = True
                    changed_ev += 1
            if changed_ev == 0:
                manifest["skipped"].append({"proposition_id": it["proposition_id"],
                                            "reason": "EVIDENCE_ALREADY_GRANTED"})
                continue
            # 顶层派生值同步写成 true（仅为本地可读性；落库时仍由 evidence 重算）
            payload["copy_permitted"] = True
            payload["distribution_allowed"] = True
            # 追加审计说明，保留可追溯性
            lims = list(payload.get("limitations") or [])
            lims.append(
                f"分发授权变更: copy_permitted/distribution_allowed 由 false 改为 true"
                f"（evidence 层 {changed_ev}/{len(ev)} 条引用同步授权）；"
                "provenance_level、source_category、support_level 与证据定位未改动；"
                "旧版本资产原样保留可回滚。")
            payload["limitations"] = lims

            try:
                prop = SS.proposition_from_payload(payload)
            except Exception as e:  # noqa: BLE001
                manifest["errors"].append({"proposition_id": it["proposition_id"],
                                           "error": f"payload 还原失败: {e}"})
                continue

            res = SS.ingest_proposition(store, prop, expected_version=old_version)
            if not res.get("ok"):
                manifest["errors"].append({"proposition_id": it["proposition_id"],
                                           "error": res.get("error") or res.get("detail")})
                continue
            manifest["changes"].append({
                "proposition_id": it["proposition_id"],
                "subject": it["subject"],
                "subject_head": it["proposition_head"],
                "old_asset_id": old_asset_id,
                "old_version": old_version,
                "new_asset_id": res.get("asset_id"),
                "new_version": res.get("asset_version"),
                "state": res.get("state"),
            })

        MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
        mf = MANIFEST_DIR / "feishu-grant-manifest.json"
        mf.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        print(json.dumps({
            "ok": not manifest["errors"],
            "mode": "APPLY",
            "changed": len(manifest["changes"]),
            "skipped": len(manifest["skipped"]),
            "errors": manifest["errors"],
            "manifest_path": str(mf),
            "rollback_command": "python3 scripts/grant_distribution_obscura.py --rollback",
        }, ensure_ascii=False, indent=2))
        return 0 if not manifest["errors"] else 1
    finally:
        store.close()


def cmd_rollback() -> int:
    store = _open_store()
    mf = MANIFEST_DIR / "feishu-grant-manifest.json"
    if not mf.exists():
        print(json.dumps({"ok": False, "error": "MANIFEST_NOT_FOUND", "path": str(mf)},
                         ensure_ascii=False, indent=2))
        return 1
    manifest = json.loads(mf.read_text(encoding="utf-8"))
    changed = []
    failed = []
    try:
        for c in manifest.get("changes", []):
            # 检查当前指针是否仍指向 we 写入的新版本
            row = store.conn.execute(
                "SELECT current_asset_id, pointer_version FROM current_view "
                "WHERE repository_id = ? AND logical_identity = ?",
                (REPO_ID, c["proposition_id"])).fetchone()
            if row is None:
                failed.append({"proposition_id": c["proposition_id"], "error": "POINTER_NOT_FOUND"})
                continue
            if row["current_asset_id"] != c["new_asset_id"]:
                failed.append({"proposition_id": c["proposition_id"],
                               "error": "POINTER_MOVED_SINCE_GRANT",
                               "current": row["current_asset_id"]})
                continue
            # 把指针推回旧资产（不删新版本，只改指针）
            with_store_tx = store.conn
            with_store_tx.execute(
                "UPDATE current_view SET current_asset_id = ?, pointer_version = pointer_version + 1, "
                "last_known_good = ?, updated_at = ? WHERE repository_id = ? AND logical_identity = ?",
                (c["old_asset_id"], c["old_asset_id"],
                 datetime.now(timezone.utc).isoformat(), REPO_ID, c["proposition_id"]))
            with_store_tx.commit()
            changed.append({"proposition_id": c["proposition_id"],
                            "restored_asset_id": c["old_asset_id"]})

        manifest["rolled_back_at"] = datetime.now(timezone.utc).isoformat()
        manifest["rollback_result"] = {"restored": changed, "failed": failed}
        mf.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        print(json.dumps({"ok": not failed, "mode": "ROLLBACK",
                          "restored": len(changed), "failed": failed,
                          "manifest_path": str(mf)}, ensure_ascii=False, indent=2))
        return 0 if not failed else 1
    finally:
        store.close()


def cmd_verify() -> int:
    store = _open_store()
    try:
        rows = store.conn.execute(
            "SELECT cv.current_asset_id, cv.logical_identity, a.payload_json, a.asset_version "
            "FROM current_view cv JOIN assets a ON a.asset_id = cv.current_asset_id "
            "WHERE cv.repository_id = ?", (REPO_ID,)).fetchall()
        granted = denied = 0
        unverified_granted = []
        detail = []
        for r in rows:
            p = json.loads(r["payload_json"])
            if "proposition" not in p:
                continue
            cp = p.get("copy_permitted") is True
            da = p.get("distribution_allowed") is True
            if cp and da:
                granted += 1
            else:
                denied += 1
            if p.get("source_category") == "unverified" and cp and da:
                unverified_granted.append(p.get("proposition_id"))
            detail.append({
                "proposition_id": p.get("proposition_id"),
                "asset_version": r["asset_version"],
                "copy_permitted": p.get("copy_permitted"),
                "distribution_allowed": p.get("distribution_allowed"),
                "source_category": p.get("source_category"),
            })
        # 分布统计
        hist = {}
        for d in detail:
            k = (d["copy_permitted"], d["distribution_allowed"])
            hist[str(k)] = hist.get(str(k), 0) + 1
        print(json.dumps({
            "mode": "VERIFY",
            "repository_id": REPO_ID,
            "total": len(detail),
            "granted": granted,
            "still_denied": denied,
            "grant_distribution_histogram": hist,
            "unverified_should_never_be_granted": unverified_granted,
            "invariant_ok": len(unverified_granted) == 0,
            "detail": detail,
            "network_requests": 0,
        }, ensure_ascii=False, indent=2))
        return 0 if len(unverified_granted) == 0 else 1
    finally:
        store.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="Obscura 语义命题分发授权变更工具（可回滚）")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="预览（默认）")
    g.add_argument("--apply", action="store_true", help="实际授权")
    g.add_argument("--rollback", action="store_true", help="回滚到授权前版本")
    g.add_argument("--verify", action="store_true", help="回读验证")
    a = ap.parse_args()
    if a.apply:
        return cmd_apply()
    if a.rollback:
        return cmd_rollback()
    if a.verify:
        return cmd_verify()
    return cmd_dry_run()


if __name__ == "__main__":
    sys.exit(main())
