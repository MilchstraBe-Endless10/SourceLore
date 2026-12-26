#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitLab canonical 接入：身份核验 → 递归树 → 快照 → 正文采集 → 可查询资产。

★ 与 GitHub 严格身份隔离：
  - GitLab 资产使用 `gitlab:<project_id>` 命名空间（如 gitlab:122），
    绝不伪装为 GitHub 数字 ID，绝不跨仓库复用 Fact/Claim/Semantic Proposition。
  - 只访问白名单主机 gitlab.futo.org 的 /api/v4/ 端点。
  - 全流程单一请求预算（与 GitHub 同口径的 GitHubRequestBudget，不绕过预算/限流）。
  - 复用现有 source_snapshot / ingest_snapshot / captured_blob_content / CAS 契约。
  - 不修改 copy_permitted / distribution_allowed；许可证未知时如实记 None，
    原始字节采集仍需显式授权依据（--license-known）。
"""

import datetime
import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

from paths import ensure_import_path, db_path, guard_inside_project_db
from result import SkillError, EXIT_UNAVAILABLE

ensure_import_path()

SNAPSHOT_TYPE = "repository_snapshot"
CANONICAL_HOST = "gitlab.futo.org"
ALLOWED_HOSTS = frozenset({CANONICAL_HOST})
# GitLab v4 API 不暴露 commit.tree.sha：显式置 None，绝不把 commit_sha 当 root_tree_sha
ROOT_TREE_UNAVAILABLE_NOTE = "GitLab REST v4 does not expose commit.tree.sha; root_tree_sha=None"
MAX_BLOB_BYTES = 256 * 1024
MAX_BATCH_BYTES = 2 * 1024 * 1024
MAX_PATHS = 32

_REPO_PATH = re.compile(
    r"^/(?P<namespace>[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*)/"
    r"(?P<name>[A-Za-z0-9_.-]+)(?:\.git)?/?$")
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def parse_gitlab_url(url: str) -> dict:
    """严格校验：只接受 gitlab.futo.org 上的公开项目地址。"""
    if not isinstance(url, str) or not url.strip():
        raise SkillError("空 URL", code="INVALID_URL")
    u = url.strip()
    if not re.match(r"^https?://", u, re.I):
        raise SkillError(f"必须是 http(s) URL：{u}", code="INVALID_URL")
    p = urlparse(u)
    if p.scheme not in ("http", "https"):
        raise SkillError(f"不支持的协议：{p.scheme}", code="INVALID_URL")
    host = (p.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise SkillError(
            f"只允许 {CANONICAL_HOST}（收到 {host}）；拒绝内网或未知主机",
            code="HOST_NOT_ALLOWED", detail={"host": host})
    if p.port not in (None, 80, 443):
        raise SkillError(f"不支持端口：{p.port}", code="INVALID_URL")
    m = _REPO_PATH.match(p.path or "")
    if not m:
        raise SkillError(f"无法解析 GitLab 项目路径：{p.path}",
                         code="INVALID_REPO_PATH", detail={"path": p.path})
    name = m.group("name")
    if name.endswith(".git"):
        name = name[:-4]
    path = f"{m.group('namespace')}/{name}"
    return {"host": host, "path": path,
            "canonical": f"https://{CANONICAL_HOST}/{path}"}


def gitlab_repository_id(project_id) -> str:
    """GitLab 数字项目 ID → 不与 GitHub 冲突的字符串命名空间。"""
    return f"gitlab:{int(project_id)}"


def _now_iso():
    tz = datetime.timezone(datetime.timedelta(hours=8))
    return datetime.datetime.now(tz).isoformat(timespec="seconds")


def _budget_headers(headers):
    """把 GitLab 限流头映射成 budget.parse_headers 认识的权威字段。"""
    h = dict(headers or {})
    out = {}
    for src, dst in (("ratelimit-limit", "x-ratelimit-limit"),
                     ("ratelimit-remaining", "x-ratelimit-remaining"),
                     ("ratelimit-reset", "x-ratelimit-reset"),
                     ("retry-after", "retry-after")):
        if src in h and dst not in out:
            out[dst] = h[src]
    return out


def _make_client(max_requests, *, use_token=True, budget_seconds=30.0,
                 transport=None):
    from gitlab_client import GitLabClient
    tok = os.environ.get("GITLAB_TOKEN") if use_token else None
    return GitLabClient(token=tok, limits={
        "max_requests": int(max_requests),
        "max_retries": 0,
        "max_retry_after": 0,
        "request_timeout": min(20, int(budget_seconds)),
    }, transport=transport)


def _spend(budget, stage):
    ok, why = budget.can_spend(1, require_authoritative=False)
    if not ok:
        raise SkillError(f"请求预算阻断（{stage}）：{why}",
                         code=why, detail=budget.to_dict())


def _consume(budget, resp):
    budget.consume(headers=_budget_headers(getattr(resp, "headers", None) or {}),
                   status=getattr(resp, "status", 0))


def _fail_resp(stage, resp, fallback_code="GITLAB_FAILED"):
    err = getattr(resp, "error", None)
    code = getattr(err, "error_code", "UNKNOWN")
    detail = {"error_code": code, "status": getattr(resp, "status", 0),
              "retry_after": getattr(err, "retry_after", None)}
    if code in ("RATE_LIMITED", "SECONDARY_RATE_LIMITED"):
        raise SkillError(
            f"GitLab 限流：{code}，重试等待 {detail['retry_after']} 秒",
            code=code, detail=detail)
    raise SkillError(f"GitLab {stage} 请求失败：{code}",
                     code=fallback_code, detail=detail)


def resolve_gitlab_identity(client, parsed, *, commit=None, ref=None,
                            budget=None, transport=None):
    """核验项目身份、默认分支、固定 HEAD commit、许可证信息。"""
    path = parsed["path"]
    rid_pending = "gitlab:pending"
    _spend(budget, "repo_identity")
    repo_resp = client.project(path, repository_id=rid_pending)
    _consume(budget, repo_resp)
    if not repo_resp.ok:
        _fail_resp("repo_identity", repo_resp)
    d = repo_resp.data or {}
    pid = d.get("id")
    if pid is None or isinstance(pid, bool):
        raise SkillError("GitLab 未返回项目 id", code="MISSING_REPOSITORY_ID")
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        raise SkillError("GitLab 项目 id 非数字", code="MISSING_REPOSITORY_ID")
    pwns = str(d.get("path_with_namespace") or "")
    if pwns.lower() != path.lower():
        raise SkillError(
            f"GitLab 路径身份不一致：请求 {path}，返回 {pwns}",
            code="PROJECT_PATH_MISMATCH",
            detail={"requested": path, "returned": pwns})
    visibility = str(d.get("visibility") or "")
    if visibility != "public":
        raise SkillError(
            f"仅支持公开 GitLab 项目（visibility={visibility}）",
            code="PROJECT_NOT_PUBLIC", detail={"visibility": visibility})
    default_branch = str(d.get("default_branch") or "")
    if not default_branch:
        raise SkillError("GitLab 未返回 default_branch", code="MISSING_DEFAULT_BRANCH")

    rid = gitlab_repository_id(pid)
    budget.repository_id = rid if budget is not None else rid
    canonical = f"https://{CANONICAL_HOST}/{pwns}"
    # API 无 license 时如实记 None，绝不猜测
    lic = d.get("license")
    license_info = None
    if isinstance(lic, dict) and lic:
        license_info = {k: lic.get(k) for k in ("key", "name", "nickname", "html_url")
                        if lic.get(k) is not None} or None

    if commit:
        _spend(budget, "fixed_commit")
        cr = client.commit(pid, commit, repository_id=rid, commit_sha=str(commit))
        _consume(budget, cr)
        if not cr.ok:
            _fail_resp("fixed_commit", cr, "COMMIT_RESOLVE_FAILED")
        cdata = cr.data or {}
        commit_sha = str(cdata.get("id") or "")
        if commit_sha.lower() != str(commit).lower():
            raise SkillError(
                f"固定 Commit 不一致：请求 {commit}，返回 {commit_sha}",
                code="COMMIT_MISMATCH",
                detail={"requested": str(commit), "returned": commit_sha})
    else:
        branch = ref or default_branch
        if _SHA_RE.match(str(branch).lower()):
            _spend(budget, "resolve_ref")
            cr = client.commit(pid, branch, repository_id=rid, commit_sha=str(branch))
            _consume(budget, cr)
            if not cr.ok:
                _fail_resp("resolve_ref", cr, "COMMIT_RESOLVE_FAILED")
            commit_sha = str((cr.data or {}).get("id") or "")
        else:
            _spend(budget, "resolve_branch")
            br = client.branch(pid, branch, repository_id=rid)
            _consume(budget, br)
            if not br.ok:
                _fail_resp("resolve_branch", br, "COMMIT_RESOLVE_FAILED")
            commit_obj = (br.data or {}).get("commit") or {}
            commit_sha = str(commit_obj.get("id") or "")
    if not _SHA_RE.match(commit_sha.lower()):
        raise SkillError("无法取得 40 位固定 Commit SHA", code="COMMIT_RESOLVE_FAILED")
    commit_sha = commit_sha.lower()
    if budget is not None:
        budget.commit_sha = commit_sha

    return {
        "source_provider": "gitlab",
        "repository_id": rid,
        "gitlab_project_id": pid,
        "path_with_namespace": pwns,
        "canonical_url": canonical,
        "default_branch": default_branch,
        "commit_sha": commit_sha,
        "license": license_info,
        "visibility": visibility,
        "web_url": str(d.get("web_url") or canonical),
        "evidence_refs": [
            f"gitlab:projects/{pid}@{commit_sha}",
            f"gitlab:projects/{pid}/repository/branches/{default_branch}",
        ],
    }


def _slug_map_path(data_root=None):
    return Path(data_root or os.environ.get("SOURCELORE_DATA_ROOT")
                or Path.home() / ".sourcelore") / "gitlab_slugs.json"


def _remember_slug(identity, data_root=None):
    p = _slug_map_path(data_root)
    try:
        cur = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        cur = {}
    cur[identity["canonical_url"].lower()] = identity["repository_id"]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")


def _repo_ids_for(store, canonical, data_root=None):
    hits = set()
    p = _slug_map_path(data_root)
    if p.exists():
        try:
            v = json.loads(p.read_text(encoding="utf-8")).get(canonical.lower())
            if v:
                hits.add(str(v))
        except Exception:
            pass
    for r in store.conn.execute(
            "SELECT asset_id FROM index_rows WHERE asset_type=? AND repository_id LIKE 'gitlab:%'",
            (SNAPSHOT_TYPE,)).fetchall():
        got = store.get_asset(r["asset_id"], verify=True)
        if not got.get("ok"):
            continue
        pl = (got["asset"] or {}).get("payload") or {}
        if str(pl.get("requested_repository") or "").lower() == canonical.lower() \
                or str(pl.get("resolved_repository") or "").lower() == canonical.lower():
            if pl.get("repository_id"):
                hits.add(str(pl["repository_id"]))
    return hits


def _lookup_local(p, canonical, fixed_commit, data_root=None):
    import cache_policy as CP
    from knowledge_store import KnowledgeStore
    if not p.exists():
        return {"decision": CP.CACHE_MISS, "reasons": ["本地无知识库"],
                "snapshot": None, "candidates": []}
    store = KnowledgeStore(str(p), create=False, read_only=True)
    try:
        rids = _repo_ids_for(store, canonical, data_root)
        if not rids:
            return {"decision": CP.CACHE_MISS, "reasons":
                    [f"本地未登记 GitLab 项目 {canonical}"],
                    "snapshot": None, "candidates": []}
        if len(rids) > 1:
            return {"decision": CP.CACHE_INTEGRITY_FAILED,
                    "reasons": [f"本地存在多个 GitLab repository_id 候选 {sorted(rids)}"],
                    "snapshot": None, "candidates": [],
                    "candidate_repo_ids": sorted(rids)}
        rid = next(iter(rids))
        out = CP.lookup(store, repository_id=rid,
                        commit_sha=fixed_commit, requested_ref=None)
        out["repository_id"] = rid
        return out
    finally:
        store.close()


def _existing_claims(store, repo_id):
    rows = store.conn.execute(
        "SELECT asset_id FROM index_rows WHERE asset_type='claim_candidate' "
        "AND repository_id=?", (str(repo_id),)).fetchall()
    out = set()
    for r in rows:
        got = store.get_asset(r["asset_id"], verify=True)
        if got.get("ok"):
            pl = got["asset"]["payload"] or {}
            if pl.get("normalized_path"):
                out.add(pl["normalized_path"])
    return out


def _tree_summary(entries, completeness):
    kinds = {}
    for e in entries or []:
        t = e.get("type") or "unknown"
        kinds[t] = kinds.get(t, 0) + 1
    n = len(entries or [])
    return {"entry_count": n, "object_types": kinds,
            "completeness": completeness,
            "description": (f"已完整枚举 {n} 个树条目" if completeness == "COMPLETE"
                            else f"仅获得部分条目（{n} 个），不得推断未出现路径不存在")}


def _record_repository_name(store, *, repository_id, resolved, requested, commit_sha):
    if not resolved:
        return
    try:
        import asset_models as _AM
        payload = {
            "record_kind": "repository_display_name",
            "repository_id": str(repository_id),
            "resolved_repository": str(resolved),
            "requested_repository": str(requested),
            "commit_sha": str(commit_sha),
            "source_provider": "gitlab",
        }
        op = "reponame-%s-%s" % (repository_id, str(commit_sha)[:12])
        draft = _AM.AssetDraft(
            asset_type="subject_record",
            logical_identity="SL-REPONAME-%s" % repository_id,
            repository_id=str(repository_id),
            payload=payload, asset_version=1, operation_id=op)
        store.append_asset_and_advance(draft, expected_version=None,
                                       operation_id=op)
    except Exception as e:
        import sys as _s
        _s.stderr.write("WARN gitlab reponame: %s\n" % e)


def capture_gitlab_content(*, store, data_root, identity, snapshot_asset_id,
                           entries, client, budget, paths=None,
                           license_known=False, offline=False,
                           max_paths=MAX_PATHS, max_bytes=MAX_BLOB_BYTES):
    """按现有 captured_blob_content / CAS 契约采集代表性文件正文。

    ★ 与 content_capture.capture 使用同一授权门禁、同一入库函数；
      仅网络客户端换成 GitLabClient，Git OID/SHA-256/字节长度逐项校验。
    """
    import content_acquisition_policy as POL
    import gitlab_blob_fetcher as GBF
    import content_ingest_coordinator as CIC
    from content_capture import (PROVENANCE_AUTHORIZED_REMOTE,
                                 PROVENANCE_UNVERIFIED_REMOTE)

    rid = identity["repository_id"]
    commit_sha = identity["commit_sha"]
    eligible, blocked = POL.candidate_paths(entries, explicit=paths)
    report = {
        "ok": True, "repository_id": rid, "commit_sha": commit_sha,
        "source_provider": "gitlab", "offline": offline,
        "selected_paths": len(paths or []), "eligible_paths": len(eligible),
        "blocked_paths": blocked, "results": [],
        "fetched_blobs": 0, "verified_blobs": 0, "persisted_blobs": 0,
        "reused_blobs": 0, "skipped_blobs": 0,
        "network_requests": 0, "content_bytes_stored": 0,
        "distribution_allowed": False,
        "provenance": PROVENANCE_UNVERIFIED_REMOTE,
        "authorization_basis": (POL.AUTH_LICENSE_OBSERVED if license_known else None),
        "license_from_api": identity.get("license"),
    }
    if not eligible and not blocked:
        report["ok"] = False
        report["error"] = "NO_ELIGIBLE_CONTENT_PATHS"
        return report

    used_bytes = 0
    for item in eligible:
        fp = item["file_path"]
        entry = item["entry"]
        if report["eligible_paths"] and len(report["results"]) >= max_paths:
            report["results"].append({"file_path": fp, "status": "BATCH_PATH_LIMIT"})
            report["skipped_blobs"] += 1
            continue
        have = CIC.find_content_asset(store, repository_id=str(rid),
                                      commit_sha=str(commit_sha), file_path=fp)
        if have and (have.get("completeness_status") or "").upper() == "COMPLETE":
            report["results"].append({
                "file_path": fp, "status": "ALREADY_CAPTURED", "reused": True,
                "content_asset_id": have.get("content_asset_id"),
                "git_blob_oid": have.get("git_blob_oid"),
                "network_requests": 0})
            report["reused_blobs"] += 1
            continue

        otype = entry.get("type") or "blob"
        # ★ 不放宽门禁：只在显式 --license-known 时构造授权引用
        authz = POL.build_authorization_ref(
            authorization_kind=POL.AUTH_LICENSE_OBSERVED,
            repository_id=rid, scope=[fp],
            source="cli-license-known",
            verification_status=POL.VERIFIED) if license_known else None
        dec = POL.evaluate_all(repository_id=rid, commit_sha=commit_sha,
                               file_path=fp, authorization=authz,
                               object_type=otype)
        if dec["FETCH_DECISION"]["decision"] != POL.ALLOW or \
                dec["PERSIST_DECISION"]["decision"] != POL.ALLOW:
            report["results"].append({
                "file_path": fp, "status": "FETCH_BLOCKED",
                "reason": dec["PERSIST_DECISION"]["reason_code"],
                "note": dec["PERSIST_DECISION"]["limitations"],
                "bytes_written": 0, "decisions": dec})
            report["skipped_blobs"] += 1
            continue

        if offline:
            report["results"].append({"file_path": fp, "status": "OFFLINE_NO_BYTES"})
            report["skipped_blobs"] += 1
            continue

        ok, why = budget.can_spend(1)
        if not ok:
            report["results"].append({"file_path": fp, "status": "BUDGET_BLOCKED",
                                      "reason": why})
            report["skipped_blobs"] += 1
            continue

        got = GBF.fetch_gitlab_blob(client, project_id=identity["gitlab_project_id"],
                                    blob_sha=entry.get("sha"), commit_sha=commit_sha,
                                    repository_id=rid,
                                    expected_size=entry.get("size"),
                                    max_bytes=max_bytes)
        report["network_requests"] += got.get("network_requests") or 0
        budget.consume(headers=_budget_headers(got.get("headers") or {}),
                       status=got.get("http_status") or 200,
                       result="SUCCESS" if got["status"] == GBF.OK else "ERROR")
        if got["status"] != GBF.OK:
            report["results"].append({"file_path": fp, "status": got["status"],
                                      "reasons": got.get("reasons"),
                                      "error_code": got.get("error_code")})
            report["skipped_blobs"] += 1
            continue
        if used_bytes + got["byte_length"] > MAX_BATCH_BYTES:
            report["results"].append({"file_path": fp, "status": "BATCH_BYTE_LIMIT"})
            report["skipped_blobs"] += 1
            continue

        report["fetched_blobs"] += 1
        report["verified_blobs"] += 1
        used_bytes += got["byte_length"]
        ing = CIC.ingest_captured_blob(
            store, data_root=data_root, repository_id=rid,
            commit_sha=commit_sha, source_snapshot_id=snapshot_asset_id,
            file_path=fp, git_blob_oid=got["git_blob_oid"],
            git_object_format="sha1", raw=got["raw"],
            source_declared_size=got.get("declared_size"),
            acquisition_policy=dec["PERSIST_DECISION"]["decision"],
            acquisition_policy_ref=dec["PERSIST_DECISION"]["reason_code"],
            provenance_level=PROVENANCE_AUTHORIZED_REMOTE,
            captured_at=_now_iso(),
            source_api="gitlab.v4.repository.blobs",
            source_response_digest=json.dumps({
                "project_id": identity["gitlab_project_id"],
                "commit_sha": commit_sha,
                "blob_sha": entry.get("sha"),
                "http_status": got.get("http_status"),
            }, sort_keys=True, ensure_ascii=False))
        if not ing.get("ok"):
            report["results"].append({"file_path": fp, "status": "PERSIST_FAILED",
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
            "source_commit_sha": commit_sha,
            "source_repository_id": rid,
            "content_asset_id": ing.get("content_asset_id"),
            "reused": ing.get("reused"),
            "acquisition_policy": dec["PERSIST_DECISION"]["decision"]})

    if report["persisted_blobs"] > 0 or report["reused_blobs"] > 0:
        report["provenance"] = PROVENANCE_AUTHORIZED_REMOTE
    return report


def analyze_gitlab(*, url, ref=None, commit=None, data_root=None,
                   max_requests=40, target_path="README.md",
                   budget_seconds=30.0, offline=False, refresh=False,
                   use_token=True, content_paths=None, license_known=False,
                   include_content=False, identity_only=False,
                   transport=None):
    """完整 GitLab canonical 接入闭环（可离线复用，可单独核验身份）。"""
    from knowledge_store import KnowledgeStore
    from gitlab_tree_collector import GitLabTreeCollector
    from source_snapshot import build_snapshot, SCOPE_FULL_TREE
    from ingest_coordinator import ingest_snapshot
    import request_budget as RB
    import extractor
    import ingest as FI
    import ec_models as EM
    import verifier as V
    import verification_store as VS

    parsed = parse_gitlab_url(url)
    want_ref = ref or "HEAD"
    fixed_commit = str(commit) if commit else (
        str(ref) if ref and _SHA_RE.match(str(ref).lower()) else None)

    p = db_path(data_root)
    guard_inside_project_db(p)
    p.parent.mkdir(parents=True, exist_ok=True)

    budget = RB.GitHubRequestBudget(
        repository_id="gitlab:pending",
        commit_sha=str(fixed_commit or ""),
        execution_id="gitlab-analyze-%s" % str(fixed_commit or want_ref)[:12],
        request_limit=int(max_requests), reserve_requests=0)
    client = _make_client(max_requests, use_token=use_token,
                          budget_seconds=budget_seconds, transport=transport)

    # ── 0. 本地缓存复用 ────────────────────────────────────────
    cache = _lookup_local(p, parsed["canonical"], fixed_commit, data_root)
    if not identity_only and cache.get("decision") == "CACHE_HIT_COMPLETE" \
            and fixed_commit and not refresh:
        snap = cache.get("snapshot") or {}
        return {
            "ok": True, "source_provider": "gitlab",
            "repository_id": cache.get("repository_id"),
            "repository": parsed["path"],
            "canonical_url": parsed["canonical"],
            "commit_sha": snap.get("commit_sha") or fixed_commit,
            "snapshot_asset_id": snap.get("asset_id"),
            "tree_entry_count": snap.get("tree_entries", 0),
            "completeness_status": snap.get("completeness") or "UNKNOWN",
            "cache_decision": cache.get("decision"), "reused": True,
            "network_requests": 0, "source": "cache"}
    if offline and not identity_only:
        if cache.get("decision") in ("CACHE_HIT_COMPLETE", "CACHE_HIT_PARTIAL"):
            snap = cache.get("snapshot") or {}
            return {
                "ok": True, "source_provider": "gitlab",
                "repository_id": cache.get("repository_id"),
                "repository": parsed["path"],
                "canonical_url": parsed["canonical"],
                "commit_sha": snap.get("commit_sha") or fixed_commit,
                "snapshot_asset_id": snap.get("asset_id"),
                "tree_entry_count": snap.get("tree_entries", 0),
                "completeness_status": snap.get("completeness") or "UNKNOWN",
                "cache_decision": cache.get("decision"), "reused": True,
                "network_requests": 0, "source": "cache",
                "note": "离线模式：未访问 GitLab"}
        raise SkillError(
            f"离线模式下本地无可用 GitLab 缓存（{cache.get('decision')}）",
            code="OFFLINE_CACHE_MISS", exit_code=EXIT_UNAVAILABLE,
            detail={"cache": cache.get("decision"),
                    "reasons": cache.get("reasons")})

    # ── 1. 身份核验 ────────────────────────────────────────────
    identity = resolve_gitlab_identity(client, parsed, commit=fixed_commit,
                                       ref=ref, budget=budget,
                                       transport=transport)
    identity["requested_ref"] = want_ref
    identity["network_requests"] = budget.consumed_requests
    identity["request_budget"] = budget.to_dict()
    if identity_only:
        return identity

    # ── 2. 完整递归 Tree（分页）────────────────────────────────
    tc = GitLabTreeCollector(client=client,
                             project_id=identity["gitlab_project_id"],
                             ref=identity["commit_sha"],
                             repository_id=identity["repository_id"],
                             commit_sha=identity["commit_sha"],
                             per_page=client.limits["per_page"])
    _spend(budget, "tree")
    tree_result = tc.collect()
    for _ in range(max(1, len(tree_result.get("tree_query_refs") or []))):
        budget.consume()
    if tree_result.get("completeness_status") == "INCOMPLETE" and not tree_result.get("entries"):
        _fail_resp("tree", type("R", (), {
            "ok": False, "status": 0,
            "error": type("E", (), (tree_result.get("error") or {
                "error_code": "TREE_FAILED", "retry_after": None}))()})())

    entries = tree_result.get("entries") or []
    completeness = tree_result.get("completeness_status") or "PARTIAL"

    # ── 3. 快照入库（契约同 GitHub）────────────────────────────
    store = KnowledgeStore(str(p))
    try:
        snap = build_snapshot(
            repository_id=identity["repository_id"],
            requested_repository=identity["canonical_url"],
            resolved_repository=identity["canonical_url"],
            requested_ref=want_ref,
            commit_sha=identity["commit_sha"],
            root_tree_sha=None,
            tree_query_ref=identity["commit_sha"],
            completeness_status=completeness,
            tree_entries=entries,
            truncated_seen=bool(tree_result.get("truncated_seen")),
            deep_walk_used=False,
            collected_at=_now_iso(),
            evidence_refs=identity["evidence_refs"],
            retrieval_scope=SCOPE_FULL_TREE)
        ing = ingest_snapshot(store, snap)
        snap_asset = ing.get("asset_id")
        _record_repository_name(
            store, repository_id=identity["repository_id"],
            resolved=identity["path_with_namespace"],
            requested=parsed["path"], commit_sha=identity["commit_sha"])

        facts, claims, verifs = [], [], []
        existing = _existing_claims(store, identity["repository_id"])
        if target_path and target_path not in existing:
            f = extractor.extract_file_path_observation(
                store, snapshot_asset_id=snap_asset, target_path=target_path)
            FI.ingest_fact(store, f)
            claim = EM.build_path_claim(
                repository_id=identity["repository_id"],
                commit_sha=identity["commit_sha"],
                target_path=target_path, expected_exists=True,
                claim_origin="skill_gitlab_analyze")
            ver = V.verify_path_claim(store, claim, [f.fact_id])
            VS.ingest_claim(store, claim)
            VS.ingest_verification(store, ver,
                                   repository_id=identity["repository_id"])
            facts.append(f.fact_id)
            claims.append(claim.claim_id)
            verifs.append({"verification_id": ver.verification_id,
                           "status": ver.status})

        # ── 4. 代表性文件正文采集（可选）───────────────────────
        content_report = None
        if include_content:
            content_report = capture_gitlab_content(
                store=store, data_root=data_root or os.environ.get(
                    "SOURCELORE_DATA_ROOT") or Path.home() / ".sourcelore",
                identity=identity, snapshot_asset_id=snap_asset,
                entries=entries, client=client, budget=budget,
                paths=content_paths, license_known=license_known,
                offline=offline)
    finally:
        store.close()

    _remember_slug(identity, data_root)
    out = dict(identity)
    out.update({
        "ok": True,
        "root_tree_sha": None,
        "root_tree_sha_note": ROOT_TREE_UNAVAILABLE_NOTE,
        "tree_query_ref": identity["commit_sha"],
        "tree_entry_count": len(entries),
        "tree_pages": tree_result.get("pages_fetched"),
        "header_total": tree_result.get("header_total"),
        "completeness_status": completeness,
        "tree_summary": _tree_summary(entries, completeness),
        "snapshot_asset_id": snap_asset,
        "facts": facts, "claims": claims, "verifications": verifs,
        "reused": bool(existing),
        "network_requests": budget.consumed_requests,
        "request_budget": budget.to_dict(),
        "content": content_report,
        "limitations": [
            "GitLab REST v4 不暴露 commit.tree.sha，root_tree_sha 如实记为 None",
            "GitLab API 未返回许可证时 license=None，不猜测授权",
            "分发门禁 copy_permitted=false / distribution_allowed=false 保持不变",
            "commit 为本次固定采集版本，不代表远程当前最新状态",
        ],
    })
    return out
