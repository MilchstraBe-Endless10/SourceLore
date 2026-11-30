#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SourceLore CLI 的 `feishu` 子命令组。

只在用户显式运行 `sourcelore feishu ...` 时被导入。
普通只读 answer/query/semantic-query 永不触发本模块。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

from result import emit_ok, emit_error, SkillError


INTEGRATIONS_DIR = Path(__file__).resolve().parent.parent / "integrations"
INTEGRATIONS_SRC = INTEGRATIONS_DIR
if str(INTEGRATIONS_SRC) not in sys.path:
    sys.path.insert(0, str(INTEGRATIONS_SRC))


def _resolve_project_root() -> str:
    """找到 SourceLore 工程根（CLI 调用点）。"""
    env = os.environ.get("SOURCELORE_PROJECT_ROOT")
    if env and (Path(env) / "src" / "skill_interface" / "cli.py").exists():
        return env
    p = Path(__file__).resolve().parent.parent.parent
    if (p / "src" / "skill_interface" / "cli.py").exists():
        return str(p)
    return str(Path(__file__).resolve().parent.parent.parent.parent)


def _state_path() -> str:
    root = _resolve_project_root()
    state_dir = Path(root) / "progress"
    state_dir.mkdir(parents=True, exist_ok=True)
    return str(state_dir / ".feishu_init_state.json")


def _schema_path() -> str:
    root = _resolve_project_root()
    return str(Path(root) / "progress" / "ext-feishu-schema.json")


def _space_authorized_from_env() -> bool:
    return os.environ.get("SOURCELORE_FEISHU_SPACE_AUTHORIZED", "").lower() in ("1", "true", "yes")


def _resolve_data_root(arg_value: str | None) -> str:
    v = arg_value or os.environ.get("SOURCELORE_DATA_ROOT") or ""
    if not v:
        # 兜底默认
        return str(Path.home() / ".sourcelore")
    return v


def _make_adapter():
    from integrations.feishu_bitable_adapter import (
        FeishuBitableAdapter, Credentials, HttpTransport)
    return FeishuBitableAdapter(
        credentials=Credentials(),
        transport=HttpTransport(),
        state_path=_state_path(),
        space_authorized=_space_authorized_from_env(),
    )


def _default_launcher() -> str:
    root = _resolve_project_root()
    p = Path(root) / "scripts" / "sourcelore.py"
    if p.exists():
        return str(p)
    # 安装态兜底
    for cand in [
        os.path.expanduser("~/.agents/skills/sourcelore/scripts/sourcelore.py"),
        "/usr/local/bin/sourcelore.py",
    ]:
        if Path(cand).exists():
            return cand
    return str(p)  # 即便不存在也返回（launcher 侧会 fail-fast）


def _cmd_config_check(args):
    ad = _make_adapter()
    return emit_ok(ad.check_config())


def _cmd_init(args):
    ad = _make_adapter()
    chk = ad.check_config()
    if not chk.get("ok"):
        return emit_error(SkillError(
            f"初始化前配置不完整：{chk}",
            code=chk.get("reason") or "CONFIG_MISSING"))
    from integrations.feishu_init import FeishuInitializer
    sp = Path(_schema_path())
    if not sp.exists():
        return emit_error(SkillError(
            f"Schema 文件不存在: {_schema_path()}", code="SCHEMA_NOT_FOUND"))
    fi = FeishuInitializer(ad, str(sp))
    try:
        result = fi.phase_init(dashboard_template=getattr(args, "dashboard_template", None))
        return emit_ok({"ok": True, "result": result,
                        "write_requests": ad.write_requests,
                        "dashboard_note": "官方 API 无从零创建仪表盘接口；见 phases.6_dashboard"})
    except Exception as e:
        ad.state["last_error"] = {"type": type(e).__name__, "message": str(e)}
        ad.save_state()
        tb = traceback.format_exc()
        return emit_error(SkillError(
            f"{type(e).__name__}: {e}", code="INIT_FAILED",
            detail={"last_state_phase": ad.state.get("phase"),
                    "completed_steps": ad.state.get("completed_steps"),
                    "traceback_tail": tb.strip().splitlines()[-3:]}))


def _cmd_sync_preview(args):
    from integrations.feishu_sync import SourceLoreReader
    launcher = args.launcher or _default_launcher()
    reader = SourceLoreReader(launcher, _resolve_data_root(getattr(args, "data_root", None)))
    repos = reader.list_repositories()
    proj_preview, snap_preview, prop_preview = [], [], []
    total_dist_deny, total_copy_deny = 0, 0
    for r in repos:
        rid = str(r.get("repository_id", ""))
        proj_preview.append({
            "repository_id": rid,
            "repository": r.get("repository") or "(本地)",
            "knowledge_state": r.get("knowledge_state"),
            "fact_count": r.get("fact_count", 0),
            "claim_count": r.get("claim_count", 0),
            "verification_count": r.get("verification_count", 0),
            "sync_status": "AUTO_OK",
        })
        for sha in r.get("commits", []):
            snap_preview.append({
                "snapshot_key": f"{rid}:{sha}",
                "SL_snapshot_asset_id": "NOT_SYNCED_DENY",
                "SL_root_tree_sha": "NOT_SYNCED_DENY",
            })
        for prop in reader.semantic_query(rid):
            dist = bool(prop.get("distribution_allowed", False))
            copy = bool(prop.get("copy_permitted", False))
            if not dist:
                total_dist_deny += 1
            if not copy:
                total_copy_deny += 1
            prop_preview.append({
                "proposition_id": prop.get("proposition_id") or prop.get("asset_id"),
                "repository_id": rid,
                "subject": prop.get("subject"),
                "support_level": prop.get("support_level"),
                "distribution_allowed": dist,
                "copy_permitted": copy,
                "SL_命题正文_受限": "NOT_SYNCED_DENY" if not (dist and copy) else "AUTO_SYNC_AFTER_AUTH",
            })
    return emit_ok({
        "schema": "feishu-sync-preview/1",
        "SAFE_PREVIEW_ONLY": True,
        "feishu_space_authorized": _space_authorized_from_env(),
        "projects": proj_preview,
        "snapshots": snap_preview,
        "propositions": prop_preview,
        "summary": {
            "project_count": len(proj_preview),
            "snapshot_count": len(snap_preview),
            "proposition_count": len(prop_preview),
            "distribution_denied": total_dist_deny,
            "copy_denied": total_copy_deny,
            "network_requests": 0,
        },
        "deny_reasons": {
            "命题正文_受限": "distribution_allowed=false 或 copy_permitted=false -> NOT_SYNCED_DENY",
            "SL_snapshot_asset_id": "CAS OID 含 SHA256 路径 -> DENY_PLACEHOLDER",
            "SL_root_tree_sha": "同上",
        },
    })


def _cmd_sync(args):
    ad = _make_adapter()
    chk = ad.check_config()
    if not chk.get("ok"):
        return emit_error(SkillError(
            f"同步前配置不完整：{chk}", code=chk.get("reason") or "CONFIG_MISSING"))
    if not ad.state.get("app_token"):
        return emit_error(SkillError(
            "尚未初始化飞书多维表格，先执行 sourcelore feishu init",
            code="FEISHU_NOT_INITIALIZED"))
    from integrations.feishu_sync import SourceLoreReader, FeishuSyncer
    launcher = args.launcher or _default_launcher()
    data_root = _resolve_data_root(getattr(args, "data_root", None))
    reader = SourceLoreReader(launcher, data_root)
    with open(_schema_path(), encoding="utf-8") as f:
        schema = json.load(f)
    syncer = FeishuSyncer(ad, schema, reader)
    if getattr(args, "repository_id", None):
        wanted = str(args.repository_id)
        syncer.reader.list_repositories = lambda: [
            r for r in SourceLoreReader(launcher, data_root).list_repositories()
            if str(r.get("repository_id")) == wanted]
    result = syncer.run_full_sync()
    return emit_ok({"ok": True, "summary": result.summary(),
                    "write_requests": ad.write_requests,
                    "projects": result.projects})


def _cmd_status(args):
    ad = _make_adapter()
    return emit_ok({
        "config": ad.check_config(),
        "state": ad.state,
        "write_requests": ad.write_requests,
        "schema_path": _schema_path(),
        "state_path": _state_path(),
        "feishu_space_authorized": _space_authorized_from_env(),
    })


def _cmd_retry(args):
    ad = _make_adapter()
    if not ad.state.get("app_token"):
        return emit_error(SkillError(
            "尚未初始化飞书多维表格，先执行 sourcelore feishu init",
            code="FEISHU_NOT_INITIALIZED"))
    return _cmd_sync(args)


def add_feishu_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]):
    f = sub.add_parser("feishu", help="飞书知识管理中心（经授权投影层）")
    feishu_sub = f.add_subparsers(dest="feishu_cmd", required=True)

    feishu_sub.add_parser("config-check", help="检查飞书凭据与空间授权是否齐备")

    fi = feishu_sub.add_parser("init", help="自动创建飞书八表知识管理中心")
    fi.add_argument("--dashboard-template", default=None,
                    help="仪表盘复制源 block_id（官方 API 无从零创建；需用户提供模板）")

    fp = feishu_sub.add_parser("sync-preview", help="只读预览：将同步哪些项目/快照/命题（不发网络）")
    fp.add_argument("--launcher", default=None)

    fs = feishu_sub.add_parser("sync", help="执行飞书同步（全量或单项目）")
    fs.add_argument("--repository-id", default=None, help="仅同步指定仓库；缺省全量")
    fs.add_argument("--launcher", default=None)

    feishu_sub.add_parser("status", help="飞书初始化/同步状态")
    feishu_sub.add_parser("retry", help="重试上次失败的同步（简化为全量重试）")


def dispatch(cmd, args):
    """_dispatch 中 feishu 分支调用本函数。"""
    sub = getattr(args, "feishu_cmd", None)
    try:
        if sub == "config-check":
            return _cmd_config_check(args)
        if sub == "init":
            return _cmd_init(args)
        if sub == "sync-preview":
            return _cmd_sync_preview(args)
        if sub == "sync":
            return _cmd_sync(args)
        if sub == "status":
            return _cmd_status(args)
        if sub == "retry":
            return _cmd_retry(args)
        return emit_error(SkillError(f"未知 feishu 子命令: {sub}", code="UNKNOWN_CMD"))
    except SkillError:
        raise
    except Exception as e:
        tb = traceback.format_exc()
        return emit_error(SkillError(
            f"{type(e).__name__}: {e}", code="FEISHU_INTERNAL_ERROR",
            detail={"traceback_tail": tb.strip().splitlines()[-5:]}))
