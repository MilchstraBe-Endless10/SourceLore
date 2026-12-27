#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""内容采集：Skill CLI 的唯一入口。

★ 只走既有 GitHubClient；不新建网络客户端。
★ 授权不过 → 不发请求、不写字节，只报阻断原因。
"""

import os

from paths import ensure_import_path, db_path, guard_inside_project_db
from result import SkillError

ensure_import_path()

MAX_BLOB_BYTES = int(os.environ.get("SOURCELORE_MAX_BLOB_BYTES", 256 * 1024))
MAX_BATCH_BYTES = int(os.environ.get("SOURCELORE_MAX_BATCH_BYTES", 2 * 1024 * 1024))
MAX_PATHS = 32

# ★ P2-D2 / D2-D：真实 GitHub 采集入口的来源等级。
#   本模块只通过 GitHubClient（BF.fetch_blob 已校验 Git OID/SHA）采集真实远程 blob，
#   写入的是 captured_blob_content 资产层 provenance。真实远程 blob 的既定值见
#   src/collector/github_knowledge_extract.py:110-118 —— 抽取产物继承被抽取 blob 的
#   provenance，真实远程 blob 为 AUTHORIZED_REMOTE_SOURCE。硬编码 SYNTHETIC_FIXTURE
#   会把真实字节谎报为合成夹具（P2-D1 PROVENANCE_DEFECT），必须纠正。
#   注意：这与 ref_observer 的观测层三值（REAL_LIVE_API/HISTORICAL_REAL_DATA/
#   SYNTHETIC_FIXTURE）是两套体系，不要混用；合成夹具只在显式传入时产生。
PROVENANCE_AUTHORIZED_REMOTE = "AUTHORIZED_REMOTE_SOURCE"
PROVENANCE_UNVERIFIED_REMOTE = "UNVERIFIED_REMOTE_SOURCE"
PROVENANCE_SYNTHETIC = "SYNTHETIC_FIXTURE"


def resolve_provenance(explicit=None):
    """决定本次采集写入资产层的来源等级（无证据不宣称已授权）。

    ★ 根因修复（D3-00 §1.2）：来源等级必须由实际授权判定与字节校验决定，
      不能无条件硬编码。P2-D2 曾把硬编码 SYNTHETIC_FIXTURE 换成硬编码
      AUTHORIZED_REMOTE_SOURCE，属于"一种默认值替换另一种"：即使全部 blob
      被授权门禁阻断，report 仍宣称已授权，违反来源/授权独立。

    规则：
      - 显式传入（如 SYNTHETIC_FIXTURE）始终保留，不因门禁而改写；
      - 未显式声明时默认 UNVERIFIED_REMOTE_SOURCE，不预先宣称已授权；
      - 只有某个 blob 实际通过 FETCH/PERSIST 授权门禁且 Git OID/SHA 校验
        成功后，才在写入时升级为 AUTHORIZED_REMOTE_SOURCE（见 capture 内
        blob_prov）；哈希匹配本身不等于来源真实性，须叠加授权门禁。
    """
    return explicit or PROVENANCE_UNVERIFIED_REMOTE


def capture(*, repository_id, commit_sha, data_root=None, paths=None,
            owner=None, repo=None, license_known=False,
            repo_looks_third_party=True, max_requests=20,
            use_token=True, offline=False, dry_run=False,
            authorization_kind=None, extract_facts=False,
            budget=None, provenance_level=None):
    """采集并入库。返回逐路径独立结果。

    ★ F2-P6F：`budget` 为外部（验收编排器）预检通过后的 GitHubRequestBudget。
    传入时每个 blob 采集前都要过一次 can_spend，采完用真实响应头 consume。
    不传则保留原行为（内部自建 client 自限流）。
    """
    import content_acquisition_policy as POL
    import blob_fetcher as BF
    import content_ingest_coordinator as CIC
    from knowledge_store import KnowledgeStore
    from github_client import GitHubClient
    from paths import DEFAULT_DATA_ROOT

    p = db_path(data_root)
    guard_inside_project_db(p)
    if not p.exists():
        raise SkillError("知识库未建立", code="KNOWLEDGE_DB_MISSING", exit_code=3)

    store = KnowledgeStore(str(p), create=False)
    try:
        snap = _pick_snapshot(store, repository_id, commit_sha)
        if not snap:
            raise SkillError(f"本地无该 Commit 快照：{commit_sha[:12]}",
                             code="SNAPSHOT_NOT_FOUND", exit_code=3)

        entries = snap["payload"].get("tree_entries") or []
        eligible, blocked = POL.candidate_paths(entries, explicit=paths,
                                                allow_conditional=True)

        base_prov = resolve_provenance(provenance_level)
        report = {
        "authorization_basis": (POL.AUTH_LICENSE_OBSERVED if license_known
                                and not authorization_kind
                                else authorization_kind),
            "ok": True, "repository_id": repository_id,
            "commit_sha": commit_sha, "offline": offline,
            "selected_paths": len(paths or []), "eligible_paths": len(eligible),
            "blocked_paths": blocked, "results": [],
            "fetched_blobs": 0, "verified_blobs": 0, "persisted_blobs": 0,
            "reused_blobs": 0, "skipped_blobs": 0,
            "network_requests": 0, "content_bytes_stored": 0,
            "distribution_allowed": False,
            "provenance": base_prov,
            "provenance_basis": ("explicit" if provenance_level
                                 else "derived_from_authorization_and_hash_check"),
        }

        if not eligible and not blocked:
            report["ok"] = False
            report["error"] = "NO_ELIGIBLE_CONTENT_PATHS"
            report["note"] = "快照中没有匹配白名单的根目录文件"
            return report

        # 离线：只读状态，不联网
        if offline:
            for item in eligible:
                got = _status_only(store, data_root, repository_id,
                                   commit_sha, item["file_path"])
                report["results"].append(got)
            report["note"] = "离线模式：未发起任何网络请求"
            return report

        # ★ D2/FIX-B3：批次字节/文件计数与外部 GitHubRequestBudget 严格分离。
        #   此前本行用 budget 覆盖外部预算对象，随后的 can_spend/consume 触发 INTERNAL_ERROR。
        byte_budget = {"used_bytes": 0, "paths": 0}
        client = None
        if not dry_run:
            _tok = __import__("os").environ.get("GITHUB_TOKEN") if use_token else None
            client = GitHubClient(token=_tok if use_token else "", limits={
                "max_requests": max_requests, "max_retries": 0,
                "max_retry_after": 0, "request_timeout": 20})

        for item in eligible:
            fp = item["file_path"]
            entry = item["entry"]

            if byte_budget["paths"] >= MAX_PATHS:
                report["results"].append({"file_path": fp,
                                          "status": "BATCH_PATH_LIMIT"})
                continue
            byte_budget["paths"] += 1

            # ★ D-52：已有完整本地资产 → 直接复用，绝不重新下载。
            #   （此前会无条件发请求，撞限流后把已存好的内容标记为失败。）
            _have = CIC.find_content_asset(store,
                                           repository_id=str(repository_id),
                                           commit_sha=str(commit_sha),
                                           file_path=fp)
            if _have is not None and \
                    (_have.get("completeness_status") or "").upper() == "COMPLETE":
                checked = _status_only(store, data_root, repository_id, commit_sha, fp)
                if checked["status"] == "CONTENT_AVAILABLE_VERIFIED":
                    checked.update(status="ALREADY_CAPTURED", reused=True, network_requests=0)
                    report["reused_paths"] = report.get("reused_paths", 0) + 1
                # Keep integrity failures visible; don't silently replace existing assets.
                report["results"].append(checked)
                continue

            otype = entry.get("type") or "blob"
            # ★ F2-P5E：五维分别判，不再用含糊的单一状态
            # ★ D-46：license_known 原本是"声明式空参数"，接收但从不使用。
            #   现在把它落到真实授权依据 LICENSE_OBSERVED_AND_APPLICABLE。
            authz = None
            _kind = authorization_kind
            if not _kind and license_known:
                _kind = POL.AUTH_LICENSE_OBSERVED
            if _kind:
                authz = POL.build_authorization_ref(
                    authorization_kind=_kind,
                    repository_id=repository_id, scope=[fp],
                    source="cli-declared" if authorization_kind else "cli-license-known",
                    verification_status=POL.VERIFIED)
            dec = POL.evaluate_all(repository_id=repository_id,
                                   commit_sha=commit_sha, file_path=fp,
                                   authorization=authz, object_type=otype,
                                   allow_conditional=True)
            if dec["FETCH_DECISION"]["decision"] != POL.ALLOW:
                report["results"].append({
                    "file_path": fp, "status": "FETCH_BLOCKED",
                    "reason": dec["FETCH_DECISION"]["reason_code"],
                    "note": dec["FETCH_DECISION"]["limitations"],
                    "bytes_written": 0, "decisions": dec})
                report["skipped_blobs"] += 1
                continue
            persist_ok = dec["PERSIST_DECISION"]["decision"] == POL.ALLOW
            if not persist_ok and not dry_run:
                # 允许临时读取但不允许持久化 → 不发请求，避免采集无用数据
                report["results"].append({
                    "file_path": fp, "status": "PERSIST_BLOCKED",
                    "reason": dec["PERSIST_DECISION"]["reason_code"],
                    "note": "读取可允许但持久化被阻断；不发起请求",
                    "bytes_written": 0, "decisions": dec})
                report["skipped_blobs"] += 1
                continue
            st, code = dec["PERSIST_DECISION"]["decision"], "AUTHORIZED"
            # ★ D3-00 根因修复：写入资产层的 provenance 由本 blob 的实际
            #   授权门禁结果决定。未显式声明时，只有走过 FETCH/PERSIST ALLOW
            #   且随后 Git OID/SHA 校验成功的 blob 才是 AUTHORIZED_REMOTE_SOURCE；
            #   显式声明（含 SYNTHETIC_FIXTURE）始终保留，不被门禁改写。
            blob_prov = (provenance_level if provenance_level
                         else PROVENANCE_AUTHORIZED_REMOTE)

            size = entry.get("size")
            allow, why = BF.declared_size_gate(size, MAX_BLOB_BYTES)
            if not allow:
                report["results"].append({"file_path": fp, "status": why,
                                          "declared_size": size,
                                          "note": "前置预算拒绝，未发请求"})
                report["skipped_blobs"] += 1
                continue
            if byte_budget["used_bytes"] + int(size) > MAX_BATCH_BYTES:
                report["results"].append({"file_path": fp,
                                          "status": "BATCH_BYTE_LIMIT"})
                report["skipped_blobs"] += 1
                continue

            if dry_run:
                report["results"].append({"file_path": fp, "status": "DRY_RUN_OK",
                                          "declared_size": size,
                                          "note": "计划可采集，未发请求"})
                continue

            # ★ F2-P6F：编排器预检通过后，每个 blob 仍要单独过闸门。
            #   预算不够就停，已落盘的照常保留（逐 blob 独立完成）。
            if budget is not None and not dry_run:
                _ok, _why = budget.can_spend(1)
                if not _ok:
                    report["results"].append({
                        "file_path": fp, "status": "BUDGET_BLOCKED",
                        "reason": _why,
                        "note": "预算不足，未发请求；此前已落盘的不受影响"})
                    report["skipped_blobs"] += 1
                    report["budget_blocked"] = report.get("budget_blocked", 0) + 1
                    continue

            got = BF.fetch_blob(client, owner=owner, name=repo,
                                blob_sha=entry.get("sha"),
                                expected_size=size,
                                max_bytes=MAX_BLOB_BYTES,
                                repository_id=repository_id,
                                commit_sha=commit_sha)
            report["network_requests"] += got.get("network_requests", 0)
            if budget is not None and got.get("network_requests"):
                budget.consume(headers=got.get("headers") or {},
                               status=got.get("http_status") or 200,
                               result="SUCCESS" if got["status"] == BF.OK else "ERROR",
                               at=__import__("time").time())

            if got["status"] != BF.OK:
                report["results"].append({
                    "file_path": fp, "status": got["status"],
                    "reasons": got.get("reasons"),
                    "error_code": got.get("error_code")})
                report["skipped_blobs"] += 1
                continue

            if fp.rsplit("/", 1)[-1].lower() == ".npmrc" and \
                    not POL.npmrc_content_is_safe(got["raw"]):
                report["results"].append({
                    "file_path": fp, "status": "CONTENT_SECRET_BLOCKED",
                    "note": "unsafe .npmrc content; not persisted"})
                report["skipped_blobs"] += 1
                continue

            report["fetched_blobs"] += 1
            report["verified_blobs"] += 1
            byte_budget["used_bytes"] += got["byte_length"]

            ing = CIC.ingest_captured_blob(
                store, data_root=data_root or DEFAULT_DATA_ROOT,
                repository_id=repository_id, commit_sha=commit_sha,
                source_snapshot_id=snap["asset_id"], file_path=fp,
                git_blob_oid=got["git_blob_oid"],
                git_object_format="sha1", raw=got["raw"],
                source_declared_size=size,
                acquisition_policy=st, acquisition_policy_ref=code,
                provenance_level=blob_prov,
                )
            if not ing.get("ok"):
                report["results"].append({"file_path": fp,
                                          "status": "PERSIST_FAILED",
                                          "error": ing.get("error")})
                continue

            if ing.get("reused"):
                report["reused_blobs"] += 1
            else:
                report["persisted_blobs"] += 1
                report["content_bytes_stored"] += got["byte_length"]

            report["results"].append({
                "file_path": fp, "status": "CAPTURED_VERIFIED",
                "git_blob_oid": got["git_blob_oid"],
                "content_sha256": got["content_sha256"],
                "byte_length": got["byte_length"],
                "content_asset_id": ing.get("content_asset_id"),
                "reused": ing.get("reused"),
                "acquisition_policy": st})

        # 最终 provenance 反映实际写入：有任一 blob 经授权+校验成功落盘，
        # 才报 AUTHORIZED_REMOTE_SOURCE；否则保持未验证，绝不靠默认值虚报。
        if provenance_level:
            report["provenance"] = provenance_level
        elif report["persisted_blobs"] > 0 or report["reused_blobs"] > 0:
            report["provenance"] = PROVENANCE_AUTHORIZED_REMOTE
        else:
            report["provenance"] = PROVENANCE_UNVERIFIED_REMOTE
        report["budget"] = {"used_bytes": byte_budget["used_bytes"], "paths": byte_budget["paths"],
                            "max_blob": MAX_BLOB_BYTES, "max_batch": MAX_BATCH_BYTES}
        return report
    finally:
        store.close()


def _pick_snapshot(store, repository_id, commit_sha):
    """选择该仓库/Commit 的当前快照，而不是依赖历史 index_rows 顺序。

    同一固定 Commit 可能保留旧的 PARTIAL/ROOT_ONLY 快照以及后续修复的
    COMPLETE 快照。按 index_rows 插入顺序取第一条会把正文采集错误地绑定到
    旧的 2000 条根层清单，导致核心路径被误报 PATH_NOT_IN_SNAPSHOT。优先读取
    current_view 中最新的快照指针，并逐个校验 payload 的 Commit；历史库没有
    current_view 时再按 index_rows 的 rowid 倒序回退。只读，不改资产。
    """
    rid, cid = str(repository_id), str(commit_sha)
    candidates = []
    try:
        candidates = store.conn.execute(
            "SELECT current_asset_id AS asset_id FROM current_view "
            "WHERE repository_id=? AND logical_identity LIKE 'SL-SNAP-%' "
            "ORDER BY updated_at DESC", (rid,)).fetchall()
    except Exception:
        candidates = []
    if not candidates:
        candidates = store.conn.execute(
            "SELECT asset_id FROM index_rows "
            "WHERE asset_type='repository_snapshot' AND repository_id=? "
            "ORDER BY rowid DESC", (rid,)).fetchall()
    for r in candidates:
        aid = r["asset_id"]
        got = store.get_asset(aid, verify=True)
        if not got.get("ok"):
            continue
        pl = (got["asset"] or {}).get("payload") or {}
        if str(pl.get("commit_sha")) == cid:
            return {"asset_id": aid, "payload": pl}
    return None


def _status_only(store, data_root, repository_id, commit_sha, file_path):
    from paths import DEFAULT_DATA_ROOT
    import captured_blob_loader as L
    got = L.load_captured_blob(
        store=store, data_root=data_root or DEFAULT_DATA_ROOT,
        repository_id=repository_id, commit_sha=commit_sha,
        file_path=file_path, verify=True)
    return {"file_path": file_path, "status": got["status"],
            "content_asset_id": got.get("content_asset_id"),
            "git_blob_oid": got.get("git_blob_oid"),
            "byte_length": got.get("byte_length")}


def require_complete_capture(output, requested_paths):
    """Only an explicit capture command requires every selected path to succeed."""
    from result import SkillError
    cap = output.get("content") or {}
    rows = cap.get("results") or []
    ok_status = {"CAPTURED_VERIFIED", "ALREADY_CAPTURED", "CONTENT_AVAILABLE_VERIFIED"}
    completed = {r["file_path"] for r in rows if r.get("status") in ok_status and r.get("content_asset_id")}
    missing = sorted(set(requested_paths or ()) - completed)
    failed = [r for r in rows if r.get("file_path") not in completed or r.get("status") not in ok_status]
    if (cap.get("ok") is True and not cap.get("blocked_by_preflight") and completed
            and not cap.get("blocked_paths") and not missing and not failed):
        return
    blocked = bool(cap.get("blocked_by_preflight"))
    raise SkillError("快照登记不等于正文采集完成；已保存的数据保留，不自动重试。",
                     code="CONTENT_PREFLIGHT_BLOCKED" if blocked else "CONTENT_CAPTURE_INCOMPLETE",
                     exit_code=3, detail={
                         "repository_id": output.get("repository_id"), "commit_sha": output.get("commit_sha"),
                         "snapshot_asset_id": output.get("snapshot_asset_id"),
                         "budget_preflight": output.get("budget_preflight"), "content": cap,
                         "completed_paths": sorted(completed), "missing_requested_paths": missing,
                     })
