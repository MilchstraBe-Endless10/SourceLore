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



def _preview_scope(reader, args):
    """Restrict local projection reads to a repo/commit; never change permission flags."""
    rid = getattr(args, "repository_id", None)
    sha = getattr(args, "commit", None)
    if sha and not rid:
        raise SkillError("--commit 需要 --repository-id", code="REPOSITORY_ID_REQUIRED")
    if not rid:
        return reader
    rid = str(rid)
    class Scoped:
        def list_repositories(self):
            rows = [r for r in reader.list_repositories() if str(r.get("repository_id")) == rid]
            if sha:
                rows = [dict(r, commits=[sha]) for r in rows if sha in (r.get("commits") or [])]
            if not rows:
                raise SkillError("目标仓或固定提交未登记", code="SNAPSHOT_NOT_FOUND")
            return rows
        def semantic_query(self, key):
            if str(key) != rid:
                raise SkillError("超出指定仓", code="REPOSITORY_SCOPE_MISMATCH")
            if not sha:
                return reader.semantic_query(rid)
            out = reader._run("semantic-query", rid, "--commit", sha, timeout=60)
            if not out.get("ok"):
                raise SkillError("正式本地查询失败", code="LOCAL_READ_FAILED")
            rows = out.get("propositions") or []
            if any(str(r.get("repository_id")) != rid or r.get("commit_sha") != sha for r in rows):
                raise SkillError("命题归属和指定范围不符", code="REPOSITORY_SCOPE_MISMATCH")
            return rows
    return Scoped()


def _cmd_sync_preview(args):
    from integrations.feishu_sync import SourceLoreReader
    launcher = args.launcher or _default_launcher()
    reader = SourceLoreReader(launcher, _resolve_data_root(getattr(args, "data_root", None)))
    reader = _preview_scope(reader, args)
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
        repos = reader.list_repositories()
        syncer.reader.list_repositories = lambda: [
            r for r in repos if str(r.get("repository_id")) == wanted]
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


def _collect_props(reader, repository_id=None) -> list[dict]:
    props: list[dict] = []
    for r in reader.list_repositories():
        rid = str(r.get("repository_id") or "")
        if repository_id and rid != str(repository_id):
            continue
        for p in reader.semantic_query(rid):
            p.setdefault("repository_id", rid)
            props.append(p)
    return props


def _cmd_policy_preview(args):
    """离线预览三级分发策略会怎么判（零网络、零额度、不写正文）。"""
    from integrations.feishu_sync import SourceLoreReader
    import integrations.distribution_policy as POLICY
    reader = SourceLoreReader(args.launcher or _default_launcher(),
                              _resolve_data_root(getattr(args, "data_root", None)))
    reader = _preview_scope(reader, args)
    props = _collect_props(reader)
    decisions = []
    for p in props:
        v = POLICY.classify(p)
        decisions.append({
            "proposition_id": p.get("proposition_id") or p.get("asset_id"),
            "repository_id": p.get("repository_id"),
            "source_category": p.get("source_category"),
            "verification_status": p.get("verification_status"),
            "distribution_allowed": bool(p.get("distribution_allowed")),
            "copy_permitted": bool(p.get("copy_permitted")),
            "tier": v["tier"], "tier_label": v["tier_label"],
            "body": "ALLOW" if v["body_allowed"] else "DENY",
            "reason": v["reason"],
            "task": v["task_type"] or "",
        })
    return emit_ok({
        "schema": "feishu-policy-preview/1",
        "policy_version": POLICY.POLICY_VERSION,
        "SAFE_LOCAL_ONLY": True,
        "network_requests": 0,
        "summary": POLICY.summarize(props),
        "rules": POLICY.policy_table(),
        "decisions": decisions,
        "note": "档位由代码判定；人工只改 distribution_allowed / copy_permitted，不改档位。",
    })


def _cmd_dashboard(args):
    """本地生成知识资产总览看板（自包含 HTML，零飞书 AI 额度）。"""
    from integrations.feishu_sync import SourceLoreReader
    import integrations.dashboard_render as DR
    data_root = _resolve_data_root(getattr(args, "data_root", None))
    reader = SourceLoreReader(args.launcher or _default_launcher(), data_root)
    ad = None
    state = None
    if not getattr(args, "no_feishu_state", False):
        try:
            ad = _make_adapter()
            state = ad.state
        except Exception:
            state = None
    m = DR.collect_metrics(reader, feishu_state=state)
    out = args.out or str(Path(data_root) / "派生视图" / "dashboard")
    paths = DR.write_dashboard(m, out)
    return emit_ok({
        "schema": "feishu-dashboard/1",
        "generated_at": m["generated_at"],
        "kpi": m["kpi"],
        "distribution": {"policy_version": m["distribution"]["policy_version"],
                         "tiers": m["distribution"]["tiers"],
                         "body_allowed": m["distribution"]["body_allowed"]},
        "outputs": paths,
        "html_size_bytes": Path(paths["html"]).stat().st_size,
        "network_requests": (ad.write_requests if ad else 0),
        "compliance_note": m["compliance_note"],
    })


def _iter_records(ad, app_token: str, table_id: str, page_size: int = 100,
                  limit: int | None = None):
    """分页读记录。adapter.list_records 只返回 items（无 page_token），所以走 _request。"""
    pt, n = "", 0
    while True:
        params = {"page_size": min(page_size, 500)}
        if pt:
            params["page_token"] = pt
        data = ad._request("GET", f"/bitable/v1/apps/{app_token}/tables/{table_id}/records",
                           params=params)
        for rec in data.get("items") or []:
            yield rec
            n += 1
            if limit and n >= limit:
                return
        if not data.get("has_more"):
            return
        pt = data.get("page_token", "")


def _cmd_audit(args):
    """对账：本地策略期望 vs 飞书实际内容，加最近审计日志。"""
    from integrations.feishu_sync import SourceLoreReader
    import integrations.distribution_policy as POLICY
    ad = _make_adapter()
    cfg = ad.check_config()
    if not cfg.get("ok"):
        return emit_error(SkillError("飞书凭据或空间授权缺失，未访问远端",
                                     code=cfg.get("reason") or "CONFIG_MISSING"))
    if not ad.state.get("app_token"):
        return emit_error(SkillError("尚未初始化飞书多维表格", code="FEISHU_NOT_INITIALIZED"))
    reader = SourceLoreReader(args.launcher or _default_launcher(),
                              _resolve_data_root(getattr(args, "data_root", None)))
    rid_filter = getattr(args, "repository_id", None)
    props = _collect_props(reader, repository_id=rid_filter)
    local = {str(p.get("proposition_id") or p.get("asset_id")): POLICY.classify(p)
             for p in props}
    app = ad.state["app_token"]
    tables = ad.state.get("tables", {})
    remote: dict[str, dict] = {}
    tid = tables.get("技术语义知识库")
    if tid:
        for rec in _iter_records(ad, app, tid):
            f = rec.get("fields") or {}
            rec_rid = f.get("SL_repository_id")
            if isinstance(rec_rid, dict):
                rec_rid = rec_rid.get("text")
            if rid_filter and str(rec_rid) != str(rid_filter):
                continue
            pid = f.get("SL_proposition_id")
            if isinstance(pid, dict):
                pid = pid.get("text")
            body = f.get("命题正文_受限")
            if isinstance(body, dict):
                body = body.get("text")
            remote[str(pid)] = {
                "tier": f.get("SL_distribution_tier"),
                "source_category": f.get("SL_source_category"),
                "distribution_allowed": bool(f.get("SL_distribution_allowed")),
                "body_is_placeholder": (str(body or "").strip() == "NOT_SYNCED_DENY"),
                "body_len": len(str(body or "")),
            }
    diffs = []
    for pid, v in local.items():
        r = remote.get(pid)
        if r is None:
            diffs.append({"proposition_id": pid, "issue": "MISSING_IN_FEISHU",
                          "expected_tier": v["tier"]})
            continue
        if v["tier"] == POLICY.TIER_DENY and not r["body_is_placeholder"]:
            diffs.append({"proposition_id": pid, "issue": "LEAK_DENY_BODY_PRESENT"})
        if v["body_allowed"] and r["body_is_placeholder"]:
            diffs.append({"proposition_id": pid, "issue": "ALLOWED_BUT_PLACEHOLDER"})
        if r.get("tier") and r["tier"] != v["tier"]:
            diffs.append({"proposition_id": pid, "issue": "TIER_MISMATCH",
                          "local": v["tier"], "remote": r["tier"]})
    log_rows = []
    lid = tables.get("同步与操作日志")
    if lid:
        for rec in _iter_records(ad, app, lid, limit=20):
            f = rec.get("fields") or {}
            log_rows.append({k: v for k, v in f.items() if k.startswith("SL_")})
    return emit_ok({
        "schema": "feishu-audit/1",
        "repository_id": rid_filter,
        "policy_version": POLICY.POLICY_VERSION,
        "local_total": len(local),
        "remote_total": len(remote),
        "local_tiers": POLICY.summarize(props),
        "diff_count": len(diffs),
        "diffs": diffs[:60],
        "recent_audit_log": log_rows[:20],
        "network_requests": ad.write_requests,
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
    fp.add_argument("--repository-id")
    fp.add_argument("--commit")

    fs = feishu_sub.add_parser("sync", help="执行飞书同步（全量或单项目）")
    fs.add_argument("--repository-id", default=None, help="仅同步指定仓库；缺省全量")
    fs.add_argument("--launcher", default=None)

    feishu_sub.add_parser("status", help="飞书初始化/同步状态")
    feishu_sub.add_parser("retry", help="重试上次失败的同步（简化为全量重试）")

    fd = feishu_sub.add_parser("dashboard", help="本地生成知识资产总览看板（零飞书 AI 额度）")
    fd.add_argument("--out", default=None, help="输出目录，缺省 <data_root>/派生视图/dashboard")
    fd.add_argument("--launcher", default=None)
    fd.add_argument("--no-feishu-state", action="store_true", help="纯本地，不读投影层状态")

    fpv = feishu_sub.add_parser("policy-preview", help="离线预览三级分发策略判定（零网络）")
    fpv.add_argument("--launcher", default=None)
    fpv.add_argument("--repository-id")
    fpv.add_argument("--commit")

    fa = feishu_sub.add_parser("audit", help="对账：本地策略期望 vs 飞书实际 + 审计日志")
    fa.add_argument("--launcher", default=None)
    fa.add_argument("--repository-id", default=None, help="仅审计指定仓库；缺省全量")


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
        if sub == "dashboard":
            return _cmd_dashboard(args)
        if sub == "policy-preview":
            return _cmd_policy_preview(args)
        if sub == "audit":
            return _cmd_audit(args)
        return emit_error(SkillError(f"未知 feishu 子命令: {sub}", code="UNKNOWN_CMD"))
    except SkillError:
        raise
    except Exception as e:
        tb = traceback.format_exc()
        return emit_error(SkillError(
            f"{type(e).__name__}: {e}", code="FEISHU_INTERNAL_ERROR",
            detail={"traceback_tail": tb.strip().splitlines()[-5:]}))
