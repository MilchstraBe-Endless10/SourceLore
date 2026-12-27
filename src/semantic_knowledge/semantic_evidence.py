#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""正式宿主证据包入口（P2-D4-C2）。

只读召回：从 section_fts（已按 repository_id + commit_sha 隔离）取回与主题
相关的正文片段，给每条证据稳定下标，并计算绑定仓库身份、固定 Commit、
question、limit 与证据内容的指纹 `packet_id`。

宿主模型读本证据包 → 生成候选命题 → 用 semantic-produce --tasks-file 落库；
落库时用 --packet-id 回传，程序重算比对，防止错仓库 / 错版本 / 错主题 /
证据下标变化 / 内容变化导致的错用。

★ 下标对齐不变量：evidence[] 必须与 semantic_pipeline.produce 内部调用
  SI.query_sections(question, limit) 后 _evidence_packet(matches) 的结果
  逐项同序、同下标。因此本模块复用同一召回函数和同一 _evidence_packet，
  不做去重、不过滤 ref_complete、不改变顺序。

硬约束：
  - 零网络、零权威写入、零 CAS 写入；只读 section_fts 与 semantic_proposition。
  - 授权只降不升：copy_permitted / distribution_allowed / provenance_level
    原样透传；受限证据默认不导出正文（--include-restricted 才带，标志不变）。
"""

import hashlib
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _p in ("semantic_knowledge", "views", "storage"):
    _sp = str(_ROOT / _p)
    if _sp not in sys.path:
        sys.path.insert(0, _sp)

import semantic_models as SM          # noqa: E402
import semantic_pipeline as SP        # noqa: E402
import section_index as SI            # noqa: E402

PACKET_SCHEMA_VERSION = "semantic-evidence/1"
DEFAULT_LIMIT = 5  # 必须与 semantic_pipeline.produce 的 limit_per_question 默认值一致


def compute_packet_id(repository_id, commit_sha, question, limit, items):
    """稳定指纹：绑定身份 + Commit + question + limit + 每条证据的精确引用。"""
    core = {
        "schema": PACKET_SCHEMA_VERSION,
        "repository_id": str(repository_id),
        "commit_sha": str(commit_sha),
        "question": str(question or ""),
        "limit": int(limit),
        "evidence": [
            {
                "index": it.get("index"),
                "section_id": it.get("section_id", ""),
                "content_asset_id": it.get("content_asset_id", ""),
                "content_sha256": it.get("content_sha256", ""),
                "git_blob_oid": it.get("git_blob_oid", ""),
                "file_path": it.get("file_path", ""),
                "byte_start": it.get("byte_start", 0),
                "byte_end": it.get("byte_end", 0),
            }
            for it in items
        ],
    }
    return hashlib.sha256(
        json.dumps(core, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")).hexdigest()


def build_evidence_packet(store, *, repository_id, commit_sha, question,
                          limit=DEFAULT_LIMIT, include_restricted=False) -> dict:
    """构造单 question 证据包。evidence 与 produce 内部逐项同序同下标。"""
    rid, cs = str(repository_id), str(commit_sha)
    limit = max(1, min(int(limit), 50))
    question = str(question or "")

    recall = SI.query_sections(store, repository_id=rid, commit_sha=cs,
                               question=question, limit=limit)
    if not recall.get("ok"):
        return {
            "ok": False, "state": recall.get("error", "RECALL_ERROR"),
            "repository_id": rid, "commit_sha": cs, "question": question,
            "note": recall.get("note", ""), "network_requests": 0,
            "wrote_assets": 0,
        }

    matches = recall.get("matches") or []
    # ★ 复用 produce 内部同一函数，保证下标/顺序/字段完全一致。
    items = SP._evidence_packet(matches)
    for i, it in enumerate(items):
        m = matches[i]
        refs = m.get("refs") or []
        it["section_id"] = str(m.get("section_id") or "")
        it["content_asset_id"] = str(m.get("content_asset_id") or "")
        it["fact_refs"] = refs
        it["authorized_for_export"] = bool(
            it["copy_permitted"] and it["distribution_allowed"])
        if not it["authorized_for_export"] and not include_restricted:
            it["excerpt"] = ""
            it["excerpt_withheld"] = "UNAUTHORIZED_SOURCE"

    known = []
    try:
        import semantic_store as SS
        k = SS.load_propositions(store, repository_id=rid, commit_sha=cs, limit=1000)
        if k.get("ok"):
            known = [{"proposition_id": p.get("proposition_id"),
                      "subject": p.get("subject"),
                      "proposition": p.get("proposition"),
                      "knowledge_kind": p.get("knowledge_kind"),
                      "support_level": p.get("support_level")}
                     for p in (k.get("propositions") or [])]
    except Exception:
        known = []

    authorized = sum(1 for e in items if e["authorized_for_export"])
    return {
        "ok": True,
        "schema_version": PACKET_SCHEMA_VERSION,
        "packet_id": compute_packet_id(rid, cs, question, limit, items),
        "repository_id": rid,
        "commit_sha": cs,
        "question": question,
        "limit": limit,
        "terms": recall.get("terms", []),
        "scanned_sections": recall.get("scanned", 0),
        "evidence_count": len(items),
        "evidence": items,
        "known_semantic_propositions": known,
        "coverage_gap": (
            "NO_EVIDENCE" if not items else
            "ALL_EVIDENCE_UNAUTHORIZED" if authorized == 0 else
            "OPEN_SOURCE_FACTS_NOT_ANALYZED"
        ),
        "authorized_evidence_count": authorized,
        "distribution_allowed": all(e["distribution_allowed"] for e in items),
        "copy_permitted": all(e["copy_permitted"] for e in items),
        "include_restricted": bool(include_restricted),
        "note": (
            "片段命中仅表示正文含检索词；技术结论须按 source_category 区分"
            "文档自述/配置声明/源码事实，不等于已验证事实。packet_id 绑定仓库+"
            "Commit+question+limit+证据内容，回传给 semantic-produce --packet-id "
            "做防错校验。"
        ),
        "network_requests": 0,
        "wrote_assets": 0,
    }


def verify_packet_binding(store, *, repository_id, commit_sha, packet_id,
                          questions, limit=DEFAULT_LIMIT) -> dict:
    """落库前重算比对：任一 question 的 packet_id 命中即判 BOUND。

    错 repo / 错 Commit / 错 question / 证据内容变化都会使重算值变化 → 拒绝。
    """
    if not packet_id:
        return {"ok": True, "checked": False, "state": "NO_PACKET_ID"}
    rid, cs = str(repository_id), str(commit_sha)
    tried = []
    for q in (questions or []):
        question = q.get("question") if isinstance(q, dict) else q
        try:
            pkt = build_evidence_packet(store, repository_id=rid, commit_sha=cs,
                                        question=question, limit=limit)
        except Exception as e:
            return {"ok": False, "checked": True, "state": "REBUILD_FAILED",
                    "detail": repr(e)}
        if not pkt.get("ok"):
            continue
        actual = pkt.get("packet_id")
        tried.append({"question": str(question or ""), "packet_id": actual})
        if actual == packet_id:
            return {"ok": True, "checked": True, "state": "BOUND",
                    "matched_question": str(question or ""), "tried": tried}
    return {"ok": False, "checked": True, "state": "PACKET_BINDING_MISMATCH",
            "expected": packet_id, "tried": tried}


def validate_evidence_indices(packet, candidates) -> list:
    """检查候选命题引用的 evidence_indices 是否越界/非法，返回违规列表。"""
    n = len((packet or {}).get("evidence") or [])
    bad = []
    for cand in (candidates or []):
        if not isinstance(cand, dict):
            bad.append({"reason": "BAD_CANDIDATE"})
            continue
        for idx in (cand.get("evidence_indices") or []):
            if not isinstance(idx, int) or isinstance(idx, bool) or idx < 0 or idx >= n:
                bad.append({"proposition": str(cand.get("proposition") or "")[:80],
                            "bad_index": idx, "evidence_count": n})
    return bad
