#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地生成「溯典 · 知识资产总览看板」（自包含 HTML + 指标 JSON）。

为什么不用飞书仪表盘
--------------------
官方 OpenAPI 无从零创建仪表盘/图表的接口（POST /bitable/v1/apps/{app}/dashboards
对 tenant 与 user 两种 token 均 404，权限清单里也没有 chart scope），
飞书侧只能走「多维表格 AI 侧边栏」，而它按 token 消耗租户 AI 额度。
本工具改用本地权威数据 + 纯 stdlib 渲染，零额度、可 cron、口径由代码保证。

用法：
  python3 tools/knowledge_dashboard.py                      # 输出到 <data_root>/派生视图/dashboard
  python3 tools/knowledge_dashboard.py --out /tmp/dash      # 指定输出目录
  python3 tools/knowledge_dashboard.py --print-metrics      # 只打印指标 JSON，不落盘
  python3 tools/knowledge_dashboard.py --check              # 只校验能否生成（cron 健康检查用）

合规：只读正式 CLI；输出不含命题正文与证据原文（见 ext-feishu-schema.json 的 dashboard.note）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

CST = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for sub in ("", "integrations", "skill_interface", "storage", "semantic_knowledge", "views"):
    p = str(SRC / sub) if sub else str(SRC)
    if p not in sys.path:
        sys.path.insert(0, p)

DEFAULT_DATA_ROOT = os.environ.get("SOURCELORE_DATA_ROOT") or str(
    ROOT.parent / "SourceLore_Data")


def _launcher() -> str:
    """正式 CLI 入口（技能内脚本），存在则优先。"""
    for cand in (ROOT / "skill" / "sourcelore" / "scripts" / "sourcelore.py",
                 Path.home() / ".agents" / "skills" / "sourcelore" / "scripts" / "sourcelore.py"):
        if cand.exists():
            return str(cand)
    return str(ROOT / "skill" / "sourcelore" / "scripts" / "sourcelore.py")


def build(data_root: str, *, with_feishu_state: bool = True) -> dict:
    from integrations.feishu_sync import SourceLoreReader
    from integrations import dashboard_render as DR

    reader = SourceLoreReader(_launcher(), data_root)
    state = None
    if with_feishu_state:
        sp = ROOT / "progress" / ".feishu_init_state.json"
        if sp.exists():
            try:
                state = json.loads(sp.read_text(encoding="utf-8"))
            except Exception:
                state = None
    return DR.collect_metrics(reader, feishu_state=state)


def main() -> int:
    ap = argparse.ArgumentParser(description="生成溯典知识资产总览看板（本地，零飞书额度）")
    ap.add_argument("--data-root", default=DEFAULT_DATA_ROOT)
    ap.add_argument("--out", default=None, help="输出目录，缺省 <data_root>/派生视图/dashboard")
    ap.add_argument("--print-metrics", action="store_true", help="把指标 JSON 打到 stdout")
    ap.add_argument("--no-feishu-state", action="store_true", help="不读取投影层状态（纯本地）")
    ap.add_argument("--check", action="store_true", help="只校验可生成性，不落盘")
    a = ap.parse_args()

    result: dict = {"ok": True, "tool": "knowledge_dashboard/1",
                    "data_root": a.data_root, "launcher": _launcher()}
    try:
        m = build(a.data_root, with_feishu_state=not a.no_feishu_state)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"},
                         ensure_ascii=False, indent=2))
        return 4

    result["generated_at"] = m["generated_at"]
    result["kpi"] = m["kpi"]
    result["distribution"] = {
        "policy_version": m["distribution"]["policy_version"],
        "tiers": m["distribution"]["tiers"],
        "body_allowed": m["distribution"]["body_allowed"],
    }

    if a.check:
        result["check"] = "PASS"
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    from integrations import dashboard_render as DR
    out = a.out or str(Path(a.data_root) / "派生视图" / "dashboard")
    paths = DR.write_dashboard(m, out)
    result["outputs"] = paths
    result["html_size_bytes"] = Path(paths["html"]).stat().st_size
    if a.print_metrics:
        print(json.dumps(m, ensure_ascii=False, indent=1))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
