#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三级分发策略（EXT-FEISHU-03 / P3）：把「一条知识能不能外发、发到哪一层」变成纯函数判定。

背景
----
EXT-FEISHU-02 的授权位是逐条人工点的（33 条 granted / 2 条 deny），不可持续，也无法审计。
本模块把决策规则固化下来，供三处复用：

1. `feishu_sync.sync_propositions` —— 写飞书前决定正文/受众；
2. `dashboard_render` —— 看板上的「分发档位」图表与待办队列；
3. `feishu policy-preview` / `feishu audit` —— 离线预览与审计输出。

三档
----
    public         源码级证据（source_code_evidence / source_literal）
                   -> 可公开分发；正文仍需 copy_permitted 才随附
    org_internal   文档自述 / 配置声明 / 派生（documentation_self_report 等）
                   -> 只发到组织内；批量授权，无需逐条点
    deny           未验证（unverified）或任何未知来源
                   -> 永不外发，只留本地，并自动生成研究任务

设计约束
--------
* 纯函数、无网络、无副作用；同输入必同输出（可写进审计）。
* **fail-closed**：拿不准就 deny。
* 判定只看元数据，绝不读取命题正文之外的内容；正文是否随附由 `body_allowed` 单独表达。
"""

from __future__ import annotations

import time
from typing import Any, Iterable

POLICY_VERSION = "distribution-policy/1"

TIER_PUBLIC = "public"
TIER_ORG_INTERNAL = "org_internal"
TIER_DENY = "deny"

#: 档位 -> 人类可读受众（写进飞书字段与看板）
TIER_LABEL = {
    TIER_PUBLIC: "公开分发",
    TIER_ORG_INTERNAL: "组织内分发",
    TIER_DENY: "不分发（仅本地）",
}

#: 档位 -> 排序权重（看板漏斗按此排序）
TIER_ORDER = (TIER_PUBLIC, TIER_ORG_INTERNAL, TIER_DENY)

# 源码级证据：可直接观察、可复核 -> 允许公开
SOURCE_CODE_EVIDENCE = frozenset({
    "source_code_evidence",
    "source_literal",
})

# 文档/配置自述：只能证明"文档这么说" -> 限组织内
SELF_REPORT = frozenset({
    "documentation_self_report",
    "config_declaration",
    "derived",
    "other",
})

# 永不外发
NEVER_DISTRIBUTE = frozenset({
    "unverified",
    "speculation",
    "third_party_unverified",
})

# 这些验证状态一律降级为 deny（即便来源看着可靠）
DENY_VERIFICATION_STATUS = frozenset({
    "insufficient_evidence",
    "unverified",
    "contradicted",
    "rejected",
})

# support_level 里明确不支持的，一律 deny（数据侧是大写枚举，这里统一小写比对）
DENY_SUPPORT_LEVEL = frozenset({"unsupported", "refuted", "not_supported", "contradicted"})

TASK_VERIFY = "verify_evidence"
TASK_RECHECK = "recheck_distribution"


def _s(v: Any) -> str:
    return str(v if v is not None else "").strip().lower()


def classify(prop: dict[str, Any]) -> dict[str, Any]:
    """单条命题 -> 分发判定。

    返回字段：
        tier            public | org_internal | deny
        tier_label      中文受众
        reason          判定依据（机器可读，进审计）
        body_allowed    正文可否随附（False 时写 NOT_SYNCED_DENY 占位）
        audience        同 tier_label，便于直接写表
        needs_task      是否需要生成研究/维护任务
        task_type       verify_evidence | recheck_distribution | ""
        policy_version  规则版本，便于回溯"当时按哪版规则判的"
    """
    src = _s(prop.get("source_category"))
    ver = _s(prop.get("verification_status") or prop.get("review_status"))
    sup = _s(prop.get("support_level"))
    dist = bool(prop.get("distribution_allowed", False))
    copy_ok = bool(prop.get("copy_permitted", False))
    evidence_n = int(prop.get("evidence_ref_count")
                     or len(prop.get("evidence") or prop.get("evidence_indices")
                          or prop.get("evidence_refs") or []))

    # 1) 未验证 / 未知来源 -> deny（fail-closed）
    if src in NEVER_DISTRIBUTE:
        tier, reason = TIER_DENY, f"source_category={src} 属永不外发清单"
    elif not src:
        tier, reason = TIER_DENY, "source_category 缺失 -> fail-closed"
    elif src not in SOURCE_CODE_EVIDENCE and src not in SELF_REPORT:
        tier, reason = TIER_DENY, f"source_category={src} 未归类 -> fail-closed"
    elif sup in DENY_SUPPORT_LEVEL:
        tier, reason = TIER_DENY, f"support_level={sup} 明确不支持"
    # 2) 源码级证据 -> 公开
    elif src in SOURCE_CODE_EVIDENCE:
        if ver in DENY_VERIFICATION_STATUS and evidence_n == 0:
            tier, reason = TIER_ORG_INTERNAL, (
                f"来源可靠但 verification_status={ver} 且零证据引用 -> 降为组织内")
        else:
            tier, reason = TIER_PUBLIC, f"source_category={src} 为源码级证据"
    # 3) 文档/配置自述 -> 组织内
    else:
        tier = TIER_ORG_INTERNAL
        reason = f"source_category={src} 属自述类，限组织内"
        if ver in DENY_VERIFICATION_STATUS:
            reason += f"；verification_status={ver}（待补证据）"

    # 正文可否随附：档位不是 deny，且显式授权位为真
    body_allowed = tier != TIER_DENY and dist and copy_ok
    if tier == TIER_DENY:
        # 不发出去的那些，必须补证据才能升级
        needs_task, task_type = True, TASK_VERIFY
    elif tier == TIER_PUBLIC and ver in DENY_VERIFICATION_STATUS:
        # 自相矛盾：源码级证据却标 insufficient_evidence -> 复核
        needs_task, task_type = True, TASK_VERIFY
    elif not dist or not copy_ok:
        # 可发但授权位未开 -> 提醒走批量授权（而不是逐条点）
        needs_task, task_type = True, TASK_RECHECK
    else:
        needs_task, task_type = False, ""

    return {
        "tier": tier,
        "tier_label": TIER_LABEL[tier],
        "reason": reason,
        "body_allowed": body_allowed,
        "audience": TIER_LABEL[tier],
        "needs_task": needs_task,
        "task_type": task_type,
        "policy_version": POLICY_VERSION,
    }


def classify_all(props: Iterable[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """保持输入顺序的 (prop, verdict) 列表。"""
    return [(p, classify(p)) for p in props]


def summarize(props: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """按档位/原因汇总，供看板与审计直接消费。"""
    props = list(props)
    tiers = {t: 0 for t in TIER_ORDER}
    body_ok = 0
    tasks = {TASK_VERIFY: 0, TASK_RECHECK: 0}
    reasons: dict[str, int] = {}
    per_repo: dict[str, dict[str, int]] = {}
    for p in props:
        v = classify(p)
        tiers[v["tier"]] += 1
        if v["body_allowed"]:
            body_ok += 1
        if v["needs_task"]:
            tasks[v["task_type"]] = tasks.get(v["task_type"], 0) + 1
        reasons[v["reason"]] = reasons.get(v["reason"], 0) + 1
        rid = str(p.get("repository_id") or "(unknown)")
        per_repo.setdefault(rid, {t: 0 for t in TIER_ORDER})
        per_repo[rid][v["tier"]] += 1
    total = len(props)
    return {
        "policy_version": POLICY_VERSION,
        "total": total,
        "tiers": tiers,
        "body_allowed": body_ok,
        "body_denied": total - body_ok,
        "tasks_needed": tasks,
        "per_repo_tiers": per_repo,
        "reasons": dict(sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))),
    }


def make_task_fields(prop: dict[str, Any], verdict: dict[str, Any]) -> dict[str, Any]:
    """研究与维护任务 表的一行（只含元数据，不含正文）。"""
    pid = str(prop.get("proposition_id") or prop.get("asset_id") or "")
    return {
        "SL_task_key": f"{verdict['task_type']}:{pid}",
        "SL_repository_id": str(prop.get("repository_id") or ""),
        "SL_task_type": verdict["task_type"],
        "SL_subject": str(prop.get("subject") or prop.get("question") or "")[:200],
        "SL_status": "pending",
        "SL_owner_hint": "auto:distribution_policy",
    }


def audit_fields(*, repository_id: str, operation: str, local_result: str,
                 feishu_result: str, error_code: str = "", retry_count: int = 0,
                 network_requests: int = 0, note: str = "") -> dict[str, Any]:
    """同步与操作日志 表的一行。

    SL_time 是 created_time 类型，由飞书端自动生成，不写。
    """
    return {
        "SL_sync_id": f"{operation}:{repository_id}:{int(time.time()*1000)}",
        "SL_repository_id": str(repository_id or ""),
        "SL_operation": operation,
        "SL_local_result": local_result,
        "SL_feishu_result": feishu_result,
        "SL_error_code": str(error_code or ""),
        "SL_retry_count": int(retry_count),
        "SL_network_requests": int(network_requests),
        "备注_人工": "",
    }


def policy_table() -> list[dict[str, str]]:
    """给看板/文档用的规则表（人类可读）。"""
    return [
        {"tier": TIER_LABEL[TIER_PUBLIC], "when": "source_category ∈ {source_code_evidence, source_literal}",
         "body": "copy_permitted=true 时随附正文", "why": "源码可直接复核，证据等级最高"},
        {"tier": TIER_LABEL[TIER_ORG_INTERNAL], "when": "source_category ∈ {documentation_self_report, config_declaration, derived, other}",
         "body": "distribution_allowed 且 copy_permitted 时随附", "why": "文档只能证明「文档这么说」，不外发"},
        {"tier": TIER_LABEL[TIER_DENY], "when": "source_category ∈ {unverified, speculation} 或未归类 / support_level 明确不支持",
         "body": "永不随附，写 NOT_SYNCED_DENY", "why": "fail-closed，并自动生成 verify_evidence 任务"},
    ]

