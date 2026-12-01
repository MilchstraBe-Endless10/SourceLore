#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""溯典 · 知识资产总览看板（本地生成，零飞书 AI 额度）。

为什么不用飞书仪表盘
--------------------
* 官方 OpenAPI 没有创建仪表盘/图表的接口（`POST /bitable/v1/apps/{app}/dashboards`
  对 tenant / user 两种 token 都是 404；权限清单里也没有任何 chart scope），
  飞书侧只能靠「多维表格 AI 侧边栏」搭建，而那个 AI 消耗租户 AI 额度。
* 本模块改用本地权威数据（正式 CLI 只读）+ 纯 stdlib 渲染自包含 HTML/SVG，
  不联网、不耗额度、可 cron 定时刷新，图表口径完全由代码保证。

合规红线（照 ext-feishu-schema.json 的 dashboard.note）
------------------------------------------------------
    仪表盘只展示管理元数据与计数，不展示受限命题正文 / 证据原文。
所以这里**永不**输出 `proposition` / `limitations` 正文、证据 file_path 或 heading，
只输出 id、类别、计数、档位与判定理由。

用法
----
    python3 tools/knowledge_dashboard.py                 # 默认输出到 data_root/派生视图/dashboard
    sourcelore feishu dashboard --out /path/to/dir       # 同上，走正式 CLI
"""

from __future__ import annotations

import collections
import html
import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable

try:  # 包内导入优先，失败则退回同级导入（保持 src/integrations 可直接 sys.path 使用）
    from . import distribution_policy as POLICY
except ImportError:  # pragma: no cover
    import distribution_policy as POLICY  # type: ignore

CST = timezone(timedelta(hours=8))
SCHEMA_VERSION = "sourcelore-dashboard/1"

#: 图表配色（顺序固定 -> 同一数据两次生成颜色一致）
PALETTE = ["#4C8DFF", "#34C7A0", "#F2B441", "#E4655F", "#9B7BE8",
           "#5AC8E8", "#D97BB6", "#8FBF5A", "#B08968", "#7A8B99"]


# --------------------------------------------------------------------------- 数据聚合
def collect_metrics(reader, *, feishu_state: dict[str, Any] | None = None,
                    now: datetime | None = None) -> dict[str, Any]:
    """从正式 CLI 只读入口聚合看板指标。

    reader 需提供 `list_repositories()` 与 `semantic_query(repo_id)`
    （即 integrations.feishu_sync.SourceLoreReader 的接口）。
    """
    now = now or datetime.now(CST)
    repos = reader.list_repositories()
    propositions: list[dict[str, Any]] = []
    per_repo_props: dict[str, list[dict[str, Any]]] = {}
    for r in repos:
        rid = str(r.get("repository_id") or "")
        try:
            ps = reader.semantic_query(rid)
        except Exception as e:  # 单仓库读取失败不影响整体看板
            ps = []
            propositions.append({"_read_error": f"{type(e).__name__}: {e}",
                                 "repository_id": rid})
        per_repo_props[rid] = ps
        propositions.extend(ps)

    clean = [p for p in propositions if "_read_error" not in p]
    verdicts = [(p, POLICY.classify(p)) for p in clean]

    def counter(key: Callable[[dict[str, Any]], str]) -> dict[str, int]:
        c: collections.Counter = collections.Counter(key(p) for p in clean)
        return dict(sorted(c.items(), key=lambda kv: (-kv[1], kv[0])))

    ev_hist: collections.Counter = collections.Counter()
    for p in clean:
        n = int(p.get("evidence_ref_count")
                or len(p.get("evidence") or p.get("evidence_indices")
                     or p.get("evidence_refs") or []))
        ev_hist["0" if n == 0 else ("1" if n == 1 else "2+")] += 1

    tier_summary = POLICY.summarize(clean)
    tasks = [POLICY.make_task_fields(p, v) for p, v in verdicts if v["needs_task"]]

    metrics: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "generated_at": now.isoformat(timespec="seconds"),
        "generated_at_epoch": int(now.timestamp()),
        "authority_statement": "本地 CAS/SQLite/Facts/Claims/Evidence/semantic_proposition 为唯一权威；"
                               "飞书为经授权投影层，不回写、不作为权威来源。",
        "compliance_note": "本看板只展示管理元数据与计数，不含命题正文与证据原文。",
        "kpi": {
            "repositories": len(repos),
            "snapshots": sum(len(r.get("commits") or []) for r in repos),
            "propositions": len(clean),
            "facts": sum(int(r.get("fact_count") or 0) for r in repos),
            "claims": sum(int(r.get("claim_count") or 0) for r in repos),
            "verifications": sum(int(r.get("verification_count") or 0) for r in repos),
            "granted_body": tier_summary["body_allowed"],
            "denied_body": tier_summary["body_denied"],
            "pending_tasks": len(tasks),
            "read_errors": len(propositions) - len(clean),
        },
        "repositories": [
            {
                "repository_id": str(r.get("repository_id") or ""),
                "repository": r.get("repository") or "(本地)",
                "knowledge_state": r.get("knowledge_state"),
                "fact_count": int(r.get("fact_count") or 0),
                "claim_count": int(r.get("claim_count") or 0),
                "verification_count": int(r.get("verification_count") or 0),
                "snapshot_count": len(r.get("commits") or []),
                "proposition_count": len(per_repo_props.get(str(r.get("repository_id") or ""), [])),
            }
            for r in repos
        ],
        "source_category": counter(lambda p: str(p.get("source_category") or "(空)")),
        "support_level": counter(lambda p: str(p.get("support_level") or "(空)")),
        "verification_status": counter(lambda p: str(p.get("verification_status") or "(空)")),
        "coverage_state": counter(lambda p: str(p.get("coverage_state") or "(空)")),
        "knowledge_kind": counter(lambda p: str(p.get("knowledge_kind") or "(空)")),
        "evidence_histogram": dict(sorted(ev_hist.items())),
        "distribution": tier_summary,
        "tasks": tasks,
        "proposition_index": [
            {
                "proposition_id": str(p.get("proposition_id") or p.get("asset_id") or ""),
                "repository_id": str(p.get("repository_id") or ""),
                "knowledge_kind": p.get("knowledge_kind"),
                "source_category": p.get("source_category"),
                "support_level": p.get("support_level"),
                "verification_status": p.get("verification_status"),
                "distribution_allowed": bool(p.get("distribution_allowed")),
                "copy_permitted": bool(p.get("copy_permitted")),
                "evidence_ref_count": int(p.get("evidence_ref_count")
                                          or len(p.get("evidence") or [])),
                "tier": v["tier"],
                "tier_label": v["tier_label"],
                "reason": v["reason"],
            }
            for p, v in verdicts
        ],
    }
    if feishu_state is not None:
        metrics["projection"] = {
            "app_token": feishu_state.get("app_token"),
            "tables": sorted((feishu_state.get("tables") or {}).keys()),
            "phase": feishu_state.get("phase"),
            "last_error": feishu_state.get("last_error"),
        }
    return metrics


# --------------------------------------------------------------------------- SVG 图元
def _esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def _items(d: dict[str, int], top: int = 0) -> list[tuple[str, int]]:
    ks = list(d.items())
    if top and len(ks) > top:
        head, tail = ks[:top], ks[top:]
        ks = head + [("其它", sum(v for _, v in tail))]
    return ks


def svg_hbar(data: dict[str, int], *, width: int = 460, top: int = 0,
             unit: str = "条") -> str:
    items = _items(data, top)
    if not items:
        return '<div class="empty">暂无数据</div>'
    row_h, gap, label_w = 26, 8, 150
    h = len(items) * (row_h + gap) + 6
    vmax = max(v for _, v in items) or 1
    bar_w = width - label_w - 62
    out = [f'<svg role="img" viewBox="0 0 {width} {h}" width="100%" height="{h}">']
    for i, (k, v) in enumerate(items):
        y = i * (row_h + gap) + 3
        w = 0 if v <= 0 else max(3, round(bar_w * v / vmax))
        out.append(
            f'<text x="{label_w - 8}" y="{y + row_h / 2 + 4}" text-anchor="end" '
            f'class="lbl">{_esc(k)}</text>')
        if w:
            out.append(f'<rect x="{label_w}" y="{y}" width="{w}" height="{row_h}" rx="4" '
                       f'fill="{PALETTE[i % len(PALETTE)]}"/>')
        else:
            out.append(f'<line x1="{label_w}" y1="{y + row_h / 2}" x2="{label_w + 3}" '
                       f'y2="{y + row_h / 2}" class="axis"/>')
        out.append(
            f'<text x="{label_w + w + 8}" y="{y + row_h / 2 + 4}" class="val">'
            f'{v}<tspan class="unit"> {unit}</tspan></text>')
    out.append("</svg>")
    return "".join(out)


def svg_vbar(data: dict[str, int], *, width: int = 460, height: int = 210,
             unit: str = "条") -> str:
    items = list(data.items())
    if not items:
        return '<div class="empty">暂无数据</div>'
    pad_l, pad_b, top_pad = 8, 46, 14
    plot_h = height - pad_b - top_pad
    vmax = max(v for _, v in items) or 1
    slot = (width - pad_l * 2) / len(items)
    bw = max(6, min(46, slot * 0.62))
    out = [f'<svg role="img" viewBox="0 0 {width} {height}" width="100%" height="{height}">']
    for i, (k, v) in enumerate(items):
        h = max(2, round(plot_h * v / vmax))
        x = pad_l + i * slot + (slot - bw) / 2
        y = top_pad + plot_h - h
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{h}" rx="3" '
                   f'fill="{PALETTE[i % len(PALETTE)]}"/>')
        out.append(f'<text x="{x + bw / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle" '
                   f'class="val">{v}</text>')
        lbl = str(k) if len(str(k)) <= 9 else str(k)[:8] + "…"
        out.append(f'<text x="{x + bw / 2:.1f}" y="{height - pad_b + 16}" text-anchor="middle" '
                   f'class="lbl small">{_esc(lbl)}</text>')
    out.append(f'<line x1="{pad_l}" y1="{top_pad + plot_h}" x2="{width - pad_l}" '
               f'y2="{top_pad + plot_h}" class="axis"/>')
    out.append(f'<text x="{pad_l}" y="{height - 6}" class="unit">{_esc(unit)}</text>')
    out.append("</svg>")
    return "".join(out)


def svg_donut(data: dict[str, int], *, size: int = 190, unit: str = "条") -> str:
    items = _items(data, 6)
    total = sum(v for _, v in items)
    if not total:
        return '<div class="empty">暂无数据</div>'
    r, cx, cy = 62, size / 2, size / 2
    c = 2 * 3.141592653589793 * r
    acc = 0.0
    out = [f'<svg role="img" viewBox="0 0 {size} {size}" width="{size}" height="{size}">']
    for i, (_, v) in enumerate(items):
        frac = v / total
        out.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{PALETTE[i % len(PALETTE)]}" '
            f'stroke-width="26" stroke-dasharray="{frac * c:.2f} {c:.2f}" '
            f'stroke-dashoffset="{-acc * c:.2f}" transform="rotate(-90 {cx} {cy})"/>')
        acc += frac
    out.append(f'<text x="{cx}" y="{cy - 2}" text-anchor="middle" class="kpi-big">{total}</text>')
    out.append(f'<text x="{cx}" y="{cy + 16}" text-anchor="middle" class="unit">合计 {unit}</text>')
    out.append("</svg>")
    legend = "".join(
        f'<li><span class="sw" style="background:{PALETTE[i % len(PALETTE)]}"></span>'
        f'{_esc(k)} <b>{v}</b></li>' for i, (k, v) in enumerate(items))
    return (f'<div class="donutwrap"><div>{"".join(out)}</div><ul class="legend">{legend}</ul></div>')


def svg_stacked(rows: list[tuple[str, dict[str, int]]], *, width: int = 460,
                 order: tuple[str, ...] = POLICY.TIER_ORDER,
                 labels: dict[str, str] | None = None) -> str:
    """每个仓库一条堆叠横条，按分发档位分段着色。"""
    labels = labels or POLICY.TIER_LABEL
    if not rows:
        return '<div class="empty">暂无数据</div>'
    row_h, gap, label_w = 24, 10, 130
    h = len(rows) * (row_h + gap) + 34
    vmax = max((sum(seg.values()) for _, seg in rows), default=1) or 1
    bar_w = width - label_w - 16
    out = [f'<svg role="img" viewBox="0 0 {width} {h}" width="100%" height="{h}">']
    for i, (name, seg) in enumerate(rows):
        y = i * (row_h + gap) + 4
        total = sum(seg.values())
        out.append(f'<text x="{label_w - 8}" y="{y + row_h / 2 + 4}" text-anchor="end" '
                   f'class="lbl">{_esc(name)}</text>')
        x = label_w
        for j, t in enumerate(order):
            v = seg.get(t, 0)
            if not v:
                continue
            w = max(1.5, bar_w * v / vmax)
            out.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{row_h}" '
                       f'fill="{PALETTE[j % len(PALETTE)]}"><title>{_esc(labels.get(t, t))}: {v}</title></rect>')
            if w > 18:
                out.append(f'<text x="{x + w / 2:.1f}" y="{y + row_h / 2 + 4}" '
                           f'text-anchor="middle" class="inbar">{v}</text>')
            x += w
        out.append(f'<text x="{x + 6:.1f}" y="{y + row_h / 2 + 4}" class="val">{total}</text>')
    ly = len(rows) * (row_h + gap) + 16
    lx = label_w
    for j, t in enumerate(order):
        out.append(f'<rect x="{lx}" y="{ly}" width="11" height="11" rx="2" '
                   f'fill="{PALETTE[j % len(PALETTE)]}"/>')
        out.append(f'<text x="{lx + 15}" y="{ly + 10}" class="lbl small">{_esc(labels.get(t, t))}</text>')
        lx += 15 + 8 * len(labels.get(t, t)) + 22
    out.append("</svg>")
    return "".join(out)


def svg_funnel(stages: list[tuple[str, int]], *, width: int = 460) -> str:
    """授权漏斗：从原始资产到可公开/组织内/禁止，逐级收窄。"""
    if not stages:
        return '<div class="empty">暂无数据</div>'
    row_h, gap = 34, 10
    h = len(stages) * (row_h + gap) + 8
    vmax = max(v for _, v in stages) or 1
    out = [f'<svg role="img" viewBox="0 0 {width} {h}" width="100%" height="{h}">']
    for i, (k, v) in enumerate(stages):
        y = i * (row_h + gap)
        w = 0 if v <= 0 else max(6, round(width * 0.62 * v / vmax))
        x = (width * 0.62 - w) / 2 + 8
        if w:
            out.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{row_h}" rx="5" '
                       f'fill="{PALETTE[i % len(PALETTE)]}"/>')
        else:
            out.append(f'<rect x="{width * 0.31:.1f}" y="{y + row_h / 2 - 1}" width="2" '
                       f'height="2" fill="{PALETTE[i % len(PALETTE)]}"/>')
        tx = x + w / 2 if w > 74 else width * 0.62 + 4
        anchor = "middle" if w > 74 else "start"
        out.append(f'<text x="{tx:.1f}" y="{y + row_h / 2 + 4}" text-anchor="{anchor}" '
                   f'class="{"inbar" if w > 74 else "val"}">{_esc(k)} {v}</text>')
        if i:
            prev = stages[i - 1][1] or 1
            out.append(f'<text x="{width - 40}" y="{y + row_h / 2 + 4}" class="val">'
                       f'{v / prev * 100:.0f}%</text>')
    out.append("</svg>")
    return "".join(out)


# --------------------------------------------------------------------------- HTML
_CSS = """
/* 主题：优先用宿主（DeepAI 主题变量），单独开文件时退到本地深浅色 */
:root{--fbg:#0f1420;--fcard:#171d2b;--fink:#e8edf7;--fmut:#9aa7bd;--fline:#26304a;
      --accent:#4c8dff;--ok:#34c7a0;--warn:#f2b441;--bad:#e4655f;--radius:14px}
@media (prefers-color-scheme:light){:root{--fbg:#f5f7fb;--fcard:#fff;--fink:#16202f;
      --fmut:#5b6a80;--fline:#dfe5ef}}
:root{--bg:var(--background,var(--fbg));--ink:var(--foreground,var(--fink));
      --mut:var(--muted-foreground,var(--fmut));--card:var(--popover,var(--fcard));
      --line:var(--border,var(--fline))}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.6 -apple-system,"Segoe UI","Noto Sans CJK SC","Source Han Sans SC",sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:24px;margin:0 0 4px}
h2{font-size:16px;margin:0 0 2px;font-weight:650}
.sub{color:var(--mut);font-size:13px}
.note{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--accent);
border-radius:var(--radius);padding:14px 16px;margin:18px 0;font-size:13px;color:var(--mut)}
.grid{display:grid;gap:14px;margin:14px 0}
.kpis{grid-template-columns:repeat(auto-fit,minmax(148px,1fr))}
.two{grid-template-columns:repeat(auto-fit,minmax(330px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:16px}
.kpi .v{font-size:30px;font-weight:700;letter-spacing:-.5px;line-height:1.15}
.kpi .k{color:var(--mut);font-size:12.5px}
.kpi .hint{color:var(--mut);font-size:11.5px;margin-top:3px}
.ok{color:var(--ok)} .warn{color:var(--warn)} .bad{color:var(--bad)}
svg{display:block;overflow:visible}
text{font-family:inherit}
.lbl{fill:var(--mut);font-size:12px} .small{font-size:11px}
.val{fill:var(--ink);font-size:12px;font-weight:600} .unit{fill:var(--mut);font-size:11px}
.inbar{fill:#0b0f18;font-size:11.5px;font-weight:700}
.kpi-big{fill:var(--ink);font-size:26px;font-weight:700}
.axis{stroke:var(--line);stroke-width:1}
.donutwrap{display:flex;gap:16px;align-items:center;flex-wrap:wrap}
.legend{list-style:none;margin:0;padding:0;font-size:12.5px;color:var(--mut)}
.legend li{margin:3px 0} .legend b{color:var(--ink);font-weight:600}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:7px}
table{width:100%;border-collapse:collapse;font-size:12.8px}
th,td{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mut);font-weight:600;font-size:12px;white-space:nowrap}
td.num{text-align:right;font-variant-numeric:tabular-nums}
code{background:rgba(127,127,127,.16);padding:1px 5px;border-radius:5px;font-size:12px}
.tag{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11.5px;
border:1px solid var(--line);color:var(--mut)}
.tag.public{color:var(--ok);border-color:var(--ok)}
.tag.org_internal{color:var(--accent);border-color:var(--accent)}
.tag.deny{color:var(--bad);border-color:var(--bad)}
.empty{color:var(--mut);font-size:13px;padding:14px 0}
footer{margin-top:26px;color:var(--mut);font-size:12px}
.scroll{max-height:420px;overflow:auto}
"""


def _kpi_card(k: str, v: Any, cls: str = "", hint: str = "") -> str:
    return (f'<div class="card kpi"><div class="v {cls}">{_esc(v)}</div>'
            f'<div class="k">{_esc(k)}</div>'
            + (f'<div class="hint">{_esc(hint)}</div>' if hint else '') + '</div>')


def _tier_tag(t: str) -> str:
    return f'<span class="tag {t}">{_esc(POLICY.TIER_LABEL.get(t, t))}</span>'


def render_html(m: dict[str, Any]) -> str:
    k = m["kpi"]
    d = m["distribution"]
    gen = m["generated_at"]

    repo_rows = "".join(
        f'<tr><td><code>{_esc(r["repository_id"])}</code></td>'
        f'<td>{_esc(r["repository"])}</td>'
        f'<td class="num">{r["proposition_count"]}</td>'
        f'<td class="num">{r["fact_count"]}</td>'
        f'<td class="num">{r["claim_count"]}</td>'
        f'<td class="num">{r["verification_count"]}</td>'
        f'<td class="num">{r["snapshot_count"]}</td>'
        f'<td>{_esc(r["knowledge_state"])}</td></tr>'
        for r in m["repositories"])

    stack_rows = [(r["repository"] or r["repository_id"],
                   d["per_repo_tiers"].get(r["repository_id"], {t: 0 for t in POLICY.TIER_ORDER}))
                  for r in m["repositories"]]

    reason_rows = "".join(
        f'<tr><td>{_esc(rr)}</td><td class="num">{n}</td></tr>'
        for rr, n in list(d["reasons"].items())[:12])

    policy_rows = "".join(
        f'<tr><td>{_esc(p["tier"])}</td><td><code>{_esc(p["when"])}</code></td>'
        f'<td>{_esc(p["body"])}</td><td class="sub">{_esc(p["why"])}</td></tr>'
        for p in POLICY.policy_table())

    tasks = m["tasks"][:60]
    task_rows = "".join(
        f'<tr><td><code>{_esc(t["SL_task_key"].split(":")[-1][:18])}…</code></td>'
        f'<td>{_esc(t["SL_task_type"])}</td><td>{_esc(t["SL_subject"])}</td>'
        f'<td>{_esc(t["SL_status"])}</td></tr>' for t in tasks) or (
        '<tr><td colspan="4" class="empty">无待办：全部命题已完成证据复核</td></tr>')

    idx = sorted(m["proposition_index"], key=lambda p: (p["tier"] != POLICY.TIER_DENY,
                                                        p["source_category"],
                                                        p["proposition_id"]))[:60]
    idx_rows = "".join(
        f'<tr><td><code>{_esc(p["proposition_id"][:22])}…</code></td>'
        f'<td>{_esc(p["source_category"])}</td><td>{_esc(p["knowledge_kind"])}</td>'
        f'<td>{_esc(p["support_level"])}</td>'
        f'<td class="num">{p["evidence_ref_count"]}</td>'
        f'<td class="num">{"✓" if p["distribution_allowed"] else "—"}</td>'
        f'<td>{_tier_tag(p["tier"])}</td></tr>' for p in idx)

    funnel = [("语义命题（当前视图）", k["propositions"]),
              ("策略允许外发（非 deny）", d["tiers"][POLICY.TIER_PUBLIC] + d["tiers"][POLICY.TIER_ORG_INTERNAL]),
              ("授权位已开（正文随附）", k["granted_body"]),
              ("可公开分发", d["tiers"][POLICY.TIER_PUBLIC])]

    proj = m.get("projection") or {}
    repo_prop_counts = {(r["repository"] or r["repository_id"]): r["proposition_count"]
                        for r in m["repositories"]}
    repo_fact_counts = {(r["repository"] or r["repository_id"]): r["fact_count"]
                        for r in m["repositories"]}
    chart_repo_props = svg_hbar(repo_prop_counts, unit="条")
    chart_repo_facts = svg_hbar(repo_fact_counts, unit="条")
    proj_html = ""
    if proj:
        proj_html = (f'<div class="card"><h2>投影层（飞书）状态</h2>'
                     f'<p class="sub">app_token <code>{_esc(proj.get("app_token") or "—")}</code>'
                     f' · 已建表 {len(proj.get("tables") or [])} 张'
                     f' · phase <code>{_esc(proj.get("phase") or "—")}</code></p>'
                     f'<p class="sub">飞书侧仪表盘由 API/AI 搭建，本看板不依赖其额度。</p></div>')

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>溯典 · 知识资产总览看板</title>
<style>{_CSS}</style></head>
<body><div class="wrap">
<h1>溯典 · 知识资产总览看板</h1>
<div class="sub">生成于 {gen} · 数据源：正式 CLI 只读（本地权威库） · 零飞书 AI 额度</div>
<div class="note"><b>权威声明</b>：{m["authority_statement"]}<br>
<b>合规</b>：{m["compliance_note"]}</div>

<div class="grid kpis">
{_kpi_card("项目（仓库）", k["repositories"], hint="已建立知识资产的空间")}
{_kpi_card("语义命题", k["propositions"], hint="当前视图，不含历史版本")}
{_kpi_card("已授权可分发", k["granted_body"], "ok", hint="正文可随附")}
{_kpi_card("不分发（待审核）", k["denied_body"], "bad" if k["denied_body"] else "ok", hint="unverified / 未归类")}
{_kpi_card("待办任务", k["pending_tasks"], "warn" if k["pending_tasks"] else "ok", hint="补证据 / 复核授权")}
{_kpi_card("提取事实", k["facts"], hint="extracted_fact")}
{_kpi_card("声明候选", k["claims"], hint="claim_candidate")}
{_kpi_card("证据裁决", k["verifications"], hint="claim_verification")}
{_kpi_card("固定快照", k["snapshots"], hint="commit 级")}
</div>

<div class="grid two">
<div class="card"><h2>分发档位 · 按项目</h2><p class="sub">堆叠条 = 三档策略下的命题数</p>
{svg_stacked(stack_rows)}</div>
<div class="card"><h2>授权漏斗</h2><p class="sub">逐级收窄：能发 ≠ 已授权</p>
{svg_funnel(funnel)}</div>
</div>

<div class="grid two">
<div class="card"><h2>来源类别分布</h2><p class="sub">source_category</p>
{svg_donut(m["source_category"])}</div>
<div class="card"><h2>知识类型分布</h2><p class="sub">knowledge_kind</p>
{svg_hbar(m["knowledge_kind"], top=9, unit="条")}</div>
</div>

<div class="grid two">
<div class="card"><h2>各项目命题数</h2><p class="sub">semantic_proposition（当前视图）</p>
{chart_repo_props}</div>
<div class="card"><h2>各项目事实数</h2><p class="sub">extracted_fact</p>
{chart_repo_facts}</div>
</div>

<div class="grid two">
<div class="card"><h2>证据引用条数分布</h2><p class="sub">每条命题挂了多少条证据引用</p>
{svg_vbar(m["evidence_histogram"], unit="条命题")}</div>
<div class="card"><h2>验证与覆盖状态</h2><p class="sub">verification_status / coverage_state</p>
{svg_hbar(m["verification_status"], unit="条")}
{svg_hbar(m["coverage_state"], unit="条")}</div>
</div>

<div class="card"><h2>三级分发策略（当前生效规则）</h2>
<p class="sub">版本 <code>{_esc(d["policy_version"])}</code> · 纯函数判定、fail-closed：拿不准就不发</p>
<table><thead><tr><th>档位</th><th>命中条件</th><th>正文</th><th>为什么</th></tr></thead>
<tbody>{policy_rows}</tbody></table></div>

<div class="grid two">
<div class="card"><h2>判定理由分布</h2><p class="sub">可直接用于审计：为什么这条是这个档位</p>
<div class="scroll"><table><thead><tr><th>理由</th><th class="num">条数</th></tr></thead>
<tbody>{reason_rows}</tbody></table></div></div>
<div class="card"><h2>待办队列（研究与维护任务）</h2>
<p class="sub">共 {k["pending_tasks"]} 项 · 由策略自动生成，同步到「研究与维护任务」表</p>
<div class="scroll"><table><thead><tr><th>命题</th><th>任务类型</th><th>主题</th><th>状态</th></tr></thead>
<tbody>{task_rows}</tbody></table></div></div>
</div>

<div class="card"><h2>命题索引（deny 优先，仅元数据）</h2>
<p class="sub">前 {len(idx)} 条 · 不含正文与证据原文</p>
<div class="scroll"><table><thead><tr><th>proposition_id</th><th>来源类别</th><th>知识类型</th>
<th>支持程度</th><th class="num">证据</th><th class="num">已授权</th><th>档位</th></tr></thead>
<tbody>{idx_rows}</tbody></table></div></div>

{proj_html}

<footer>schema {SCHEMA_VERSION} · 由 src/integrations/dashboard_render.py 生成 ·
重跑：<code>python3 tools/knowledge_dashboard.py</code></footer>
</div></body></html>"""


# --------------------------------------------------------------------------- 落盘
def write_dashboard(metrics: dict[str, Any], out_dir: str | Path,
                   *, metrics_name: str = "dashboard-metrics.json") -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    html_path = out / "index.html"
    html_path.write_text(render_html(metrics), encoding="utf-8")
    json_path = out / metrics_name
    json_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"html": str(html_path), "metrics": str(json_path)}
