#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub 仓库分析：复用现有 Collector / Facts / Evidence-Claims。

★ 只读采集公开仓库；绝不把部分覆盖标成 COMPLETE。
"""

import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

from paths import ensure_import_path, db_path, guard_inside_project_db
from result import SkillError, EXIT_UNAVAILABLE

ensure_import_path()

SNAPSHOT_TYPE = "repository_snapshot"
SNAPSHOT_TYPE_K = SNAPSHOT_TYPE

ALLOWED_HOSTS = frozenset({"github.com", "www.github.com"})
_REPO_PATH = re.compile(r"^/(?P<owner>[A-Za-z0-9_.-]+)/(?P<name>[A-Za-z0-9_.-]+)"
                        r"(?:\.git)?/?(?:tree/(?P<ref>[^/]+))?/?$")


def parse_github_url(url: str) -> dict:
    """★ 严格校验：只接受 github.com 的仓库地址。"""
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
            f"只允许 github.com（收到 {host}）；拒绝内网或未知主机",
            code="HOST_NOT_ALLOWED", detail={"host": host})
    if p.port not in (None, 80, 443):
        raise SkillError(f"不支持端口：{p.port}", code="INVALID_URL")
    m = _REPO_PATH.match(p.path or "")
    if not m:
        raise SkillError(f"无法解析仓库路径：{p.path}",
                         code="INVALID_REPO_PATH",
                         detail={"path": p.path})
    return {"owner": m.group("owner"), "name": m.group("name"),
            "ref": m.group("ref"), "canonical": f"{m.group('owner')}/{m.group('name')}"}


def analyze(*, url, ref=None, data_root=None, max_requests=40,
            target_path="README", facts_limit=20,
            budget_seconds=30.0, commit=None,
            offline=False, refresh=False, use_token=True) -> dict:
    """采集 → 快照 → Facts → Claim/Verification → 可查询资产。

    ★ GitHub URL 走 GitHub API；本地 Git 路径走只读 git 入口。
      两条路径共用同一条 ingest 链路，不复制第二套实现。
    """
    # ★ 本地仓库入口：路径存在且是 git 仓库时走本地只读采集
    if isinstance(url, str) and not url.startswith(("http://", "https://")):
        _maybe = Path(url).expanduser()
        if _maybe.is_dir() and (_maybe / ".git").exists():
            return analyze_local(
                repo_path=str(_maybe), ref=ref or commit or "HEAD",
                data_root=data_root, target_path=target_path,
                facts_limit=facts_limit)

    from knowledge_store import KnowledgeStore
    from github_client import GitHubClient
    from source_snapshot import build_snapshot
    from ingest_coordinator import ingest_snapshot
    import extractor
    import ingest as FI
    import ec_models as EM
    import verifier as V
    import verification_store as VS

    parsed = parse_github_url(url)
    owner, name = parsed["owner"], parsed["name"]
    want_ref = ref or parsed["ref"] or "HEAD"
    fixed_commit = commit or (parsed["ref"] if _looks_like_sha(parsed.get("ref")) else None)

    p = db_path(data_root)
    guard_inside_project_db(p)
    p.parent.mkdir(parents=True, exist_ok=True)

    # ── 第一步：LOCAL_KNOWLEDGE_LOOKUP ─────────────────────────
    cache = _lookup_local(p, owner, name, fixed_commit, want_ref, data_root)

    # ★ 固定 Commit 命中完整缓存 → 直接复用，零网络
    if (cache.get("decision") == "CACHE_HIT_COMPLETE"
            and fixed_commit and not refresh):
        return _reuse(cache, owner, name, fixed_commit, source="cache")

    if offline:
        if cache.get("decision") in ("CACHE_HIT_COMPLETE", "CACHE_HIT_PARTIAL"):
            return _reuse(cache, owner, name, fixed_commit, source="cache",
                          note="离线模式：未访问 GitHub")
        raise SkillError(
            f"离线模式下本地无可用缓存（{cache.get('decision')}）",
            code="OFFLINE_CACHE_MISS", exit_code=EXIT_UNAVAILABLE,
            detail={"cache": cache.get("decision"),
                    "reasons": cache.get("reasons"),
                    "hint": "去掉 --offline 或先联网采集一次"})

    # ── B3/D5：全流程单一请求预算 ────────────────────────────
    # 仓库身份 / Commit / Tree / Blob 各阶段共用同一 GitHubRequestBudget，
    # 不再各阶段分别获得 max_requests 额度。max_requests 是本任务硬上限。
    import request_budget as RB
    budget = RB.GitHubRequestBudget(
        repository_id="pending", commit_sha=str(fixed_commit or ""),
        execution_id="analyze-%s" % str(fixed_commit or want_ref)[:12],
        request_limit=int(max_requests), reserve_requests=0)
    budget.add_plan_item(endpoint="repo", intended_object="repository",
                         purpose="identity")
    budget.add_plan_item(endpoint="commit", intended_object="commit",
                         purpose="fixed_commit")
    budget.add_plan_item(endpoint="tree", intended_object="tree",
                         purpose="recursive_tree")

    def _spend(stage):
        # 编排阶段：首个身份请求前无权威头，只查本地硬上限+限流态；
        # 拿到响应头后 can_spend 自动按其真实剩余判定。
        ok, why = budget.can_spend(1, require_authoritative=False)
        if not ok:
            raise SkillError(f"请求预算阻断（{stage}）：{why}",
                             code=why, detail=budget.to_dict())

    # ★ Collector 默认允许 retry_after 截到 120s 并重试 4 次（约 8 分钟）。
    # Skill 场景必须限流即快失败，故收紧 max_retry_after / max_retries。
    # 不改 Collector 本身：那是 P1C 的既有契约，这里只调实例上限。
    # ★ GITHUB_TOKEN 只从进程环境读；GitHubClient 内部已支持 token 参数，
    #   这里不新建 Client、不打印 token。use_token=False 时强制无认证。
    _tok = os.environ.get("GITHUB_TOKEN") if use_token else None
    client = GitHubClient(token=_tok if use_token else "", limits={
        "max_requests": int(max_requests),
        # ★ 不重试：限流的 retry_after 通常以千秒计，重试只会多烧一次配额
        #    并让用户干等。限流信息由上层如实回报，由用户决定何时重试。
        "max_retries": 0,
        "max_retry_after": 0,
        "request_timeout": min(20, int(budget_seconds)),
    })

    def _rate_detail(resp):
        err = getattr(resp, "error", None)
        code = getattr(err, "error_code", "UNKNOWN")
        d = {"error_code": code, "status": getattr(resp, "status", 0),
             "retry_after": getattr(err, "retry_after", None)}
        if code in ("RATE_LIMITED", "SECONDARY_RATE_LIMITED"):
            d["hint"] = ("GitHub 已限流（未认证配额 60/h）。"
                         "本 Skill 不会绕过限流，也不会长时间等待；"
                         "请稍后重试或提供 GITHUB_TOKEN 环境变量。")
        return code, d

    _spend("repo")
    repo_resp = client.repo(owner, name)
    budget.consume(headers=getattr(repo_resp, "headers", None) or {},
                   status=getattr(repo_resp, "status", 0))
    if not getattr(repo_resp, "ok", False):
        code, detail = _rate_detail(repo_resp)
        if code in ("RATE_LIMITED", "SECONDARY_RATE_LIMITED"):
            raise SkillError(
                f"GitHub 限流：{code}，重试等待 {detail['retry_after']} 秒",
                code=code, detail=detail)
        raise SkillError(f"GitHub 仓库请求失败：{code}",
                         code="GITHUB_FAILED", detail=detail)
    repo_payload = getattr(repo_resp, "data", None) or {}

    repo_id = str(repo_payload.get("id") or "")
    if not repo_id:
        raise SkillError("GitHub 未返回仓库 id", code="MISSING_REPOSITORY_ID")
    budget.repository_id = repo_id

    # ── B3/D4：固定 Commit 契约 ───────────────────────────────
    # 用户显式 --commit 时，必须采集该 Commit；若解析结果不一致立即终止，
    # 绝不把其他 Commit 内容登记到目标版本下。
    _spend("commit")
    resolve_ref = fixed_commit or want_ref
    commit_resp = client.commit_for_ref(owner, name, resolve_ref)
    budget.consume(headers=getattr(commit_resp, "headers", None) or {},
                   status=getattr(commit_resp, "status", 0))
    if not getattr(commit_resp, "ok", False):
        code, detail = _rate_detail(commit_resp)
        raise SkillError("无法解析该 ref 的 Commit",
                         code="COMMIT_RESOLVE_FAILED", detail=detail)
    cdata = getattr(commit_resp, "data", None) or {}
    commit_sha = str(cdata.get("sha") or "")
    root_tree = str(((cdata.get("commit") or {}).get("tree") or {}).get("sha") or "")
    if not (commit_sha and root_tree):
        raise SkillError("Commit/Tree 字段缺失", code="COMMIT_RESOLVE_FAILED")
    if fixed_commit and commit_sha.lower() != str(fixed_commit).lower():
        raise SkillError(
            f"固定 Commit 不一致：请求 {fixed_commit}，返回 {commit_sha}",
            code="COMMIT_MISMATCH",
            detail={"requested": str(fixed_commit), "returned": commit_sha})
    budget.commit_sha = commit_sha

    # ── B3/D1：复用既有递归 TreeCollector（不建第二套采集器）──
    from tree_collector import TreeCollector
    tc = TreeCollector(client=client, owner=owner, repo=name,
                       repository_id=repo_id, commit_sha=commit_sha)
    _spend("tree")
    tree_result = tc.collect(root_tree)
    # ★ B3/D5：TreeCollector 把每次 tree 查询记入 tree_query_refs，
    #   全部计入同一全局预算（含首次 recursive 与可能的逐层补请求）。
    n_tree_q = len(tree_result.get("tree_query_refs") or [])
    for _ in range(n_tree_q):
        budget.consume()
    if not tree_result.get("ok") and not tree_result.get("entries"):
        raise SkillError("Tree 获取失败",
                         code="TREE_FAILED", detail=tree_result)
    entries = tree_result.get("entries") or []
    truncated = bool(tree_result.get("truncated_seen"))
    # ★ 未展开子树只能标 ROOT_ONLY/PARTIAL，绝不冒充 COMPLETE
    completeness = tree_result.get("completeness_status") or "PARTIAL"
    deep_walk_used = bool(tree_result.get("deep_walk_used"))
    tree_scope = "COMPLETE" if completeness == "COMPLETE" else (
        "ROOT_ONLY" if not truncated and not deep_walk_used and
        any(e.get("type") == "tree" for e in entries) else completeness)

    store = KnowledgeStore(str(p))
    try:
        snap = build_snapshot(
            repository_id=repo_id,
            requested_repository=parsed["canonical"],
            resolved_repository=str(repo_payload.get("full_name") or parsed["canonical"]),
            requested_ref=want_ref, commit_sha=commit_sha,
            root_tree_sha=root_tree, tree_query_ref=root_tree,
            completeness_status=completeness, tree_entries=entries,
            truncated_seen=truncated, deep_walk_used=deep_walk_used,
            collected_at=_now_iso(), evidence_refs=[
                f"github:repos/{owner}/{name}@{commit_sha}"])
        ing = ingest_snapshot(store, snap)
        snap_asset = ing.get("asset_id")
        _record_repository_name(
            store, repository_id=repo_id,
            resolved=str(repo_payload.get("full_name") or ""),
            requested=parsed["canonical"], commit_sha=commit_sha)

        facts, claims, verifs = [], [], []
        existing = _existing_claims(store, repo_id)
        if target_path and target_path not in existing:
            f = extractor.extract_file_path_observation(
                store, snapshot_asset_id=snap_asset, target_path=target_path)
            FI.ingest_fact(store, f)
            claim = EM.build_path_claim(
                repository_id=repo_id, commit_sha=commit_sha,
                target_path=target_path, expected_exists=True,
                claim_origin="skill_analyze")
            ver = V.verify_path_claim(store, claim, [f.fact_id])
            VS.ingest_claim(store, claim)
            VS.ingest_verification(store, ver, repository_id=repo_id)
            facts.append(f.fact_id)
            claims.append(claim.claim_id)
            verifs.append({"verification_id": ver.verification_id,
                           "status": ver.status})
    finally:
        store.close()

    _remember_slug(owner, name, repo_id, data_root)

    return {
        "repository_id": repo_id,
        "repository": str(repo_payload.get("full_name") or parsed["canonical"]),
        "requested_ref": want_ref,
        "commit_sha": commit_sha,
        "root_tree_sha": root_tree,
        "tree_entry_count": len(entries),
        "completeness_status": completeness,
        "snapshot_asset_id": snap_asset,
        "facts": facts, "claims": claims, "verifications": verifs,
        "reused": bool(existing),
        "tree_summary": _tree_summary(entries, completeness),
        # ★ B3/D1/D5：真实树覆盖与全流程请求预算对外可核查
        "coverage": {"scope": tree_scope, "claimed": completeness,
                     "deep_walk_used": deep_walk_used, "truncated": truncated,
                     "max_depth": max((str(e.get("path") or "").count("/")
                                       for e in entries), default=0)},
        "request_budget": budget.to_dict(),
        "network_requests": budget.consumed_requests,
        # ★ B3/D5：返回同一个预算对象，供 CLI 内容采集继续共用（额度不分拆）。
        "_shared_budget": budget,
        "limitations": ([
            "Tree 被 GitHub 截断，覆盖不完整；未覆盖部分不得判为不存在"] if truncated else []) + [
            "本知识库只记录路径观察事实，不含功能实现或测试结论",
            "commit 为本次固定采集的 Commit，非仓库当前最新状态",
        ] + (["树仅根层，存在未展开子树；需用递归采集补齐"] if tree_scope == "ROOT_ONLY" else []),
    }


_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")


def _looks_like_sha(v):
    return bool(v) and bool(_SHA_RE.match(str(v).lower()))


_SLUG_FILE = "repo_slugs.json"


def _slug_map_path(data_root=None):
    from paths import DEFAULT_DATA_ROOT
    return Path(data_root or DEFAULT_DATA_ROOT) / _SLUG_FILE


def _remember_slug(owner, name, repo_id, data_root=None):
    """★ 快照 payload **不保存仓库名**（实测 keys 无 resolved_repository）。
    为了让离线能按 owner/repo 找到仓库，采集成功后记一份 slug→id 的旁路映射。
    这只是本地速查表，不是知识权威数据。
    """
    p = _slug_map_path(data_root)
    try:
        cur = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        cur = {}
    cur[f"{owner}/{name}".lower()] = str(repo_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")


def _repo_ids_for(store, owner, name, data_root=None):
    """★ 不凭 owner/repo 猜测 repository_id。两级来源：
       1) payload 里若真有 resolved_repository（历史或未来版本）则精确匹配
       2) 本地 slug 速查表（采集时写入）
    """
    hits = set()
    target = f"{owner}/{name}".lower()

    p = _slug_map_path(data_root)
    if p.exists():
        try:
            cur = json.loads(p.read_text(encoding="utf-8"))
            v = cur.get(target)
            if v:
                hits.add(str(v))
        except Exception:
            pass

    for r in store.conn.execute(
            "SELECT asset_id FROM index_rows WHERE asset_type=?",
            (SNAPSHOT_TYPE_K,)).fetchall():
        got = store.get_asset(r["asset_id"], verify=True)
        if not got.get("ok"):
            continue
        pl = (got["asset"] or {}).get("payload") or {}
        rr = str(pl.get("resolved_repository") or "").lower()
        if rr and rr == target:
            rid = pl.get("repository_id")
            if rid:
                hits.add(str(rid))
    return hits


def _lookup_local(p, owner, name, fixed_commit, want_ref, data_root=None):
    import cache_policy as CP
    from knowledge_store import KnowledgeStore
    if not p.exists():
        return {"decision": CP.CACHE_MISS, "reasons": ["本地无知识库"],
                "snapshot": None, "candidates": []}
    store = KnowledgeStore(str(p), create=False, read_only=True)
    try:
        rids = _repo_ids_for(store, owner, name, data_root)
        if not rids:
            return {"decision": CP.CACHE_MISS, "reasons":
                    [f"本地未登记仓库 {owner}/{name}"],
                    "snapshot": None, "candidates": []}
        if len(rids) > 1:
            return {"decision": CP.CACHE_INTEGRITY_FAILED,
                    "reasons": [f"本地存在多个 repository_id 候选 {sorted(rids)}；"
                                "不自动合并身份"],
                    "snapshot": None, "candidates": [], "candidate_repo_ids": sorted(rids)}
        rid = next(iter(rids))
        out = CP.lookup(store, repository_id=rid,
                        commit_sha=fixed_commit, requested_ref=want_ref)
        out["repository_id"] = rid
        return out
    finally:
        store.close()


def _reuse(cache, owner, name, fixed_commit, *, source, note=None):
    snap = cache.get("snapshot") or {}
    return {
        "ok": True,
        "repository_id": cache.get("repository_id"),
        "repository": f"{owner}/{name}",
        "commit_sha": snap.get("commit_sha") or fixed_commit,
        "snapshot_asset_id": snap.get("asset_id"),
        "tree_entry_count": snap.get("tree_entries", 0),
        "completeness_status": snap.get("completeness") or "UNKNOWN",
        "cache_decision": cache.get("decision"),
        "reused": True,
        "network_requests": 0,
        "source": source,
        "assumed_current": False,
        "branch_current_unknown": cache.get("branch_current_unknown", False),
        "limitations": (cache.get("reasons") or []) + [
            "本次为本地知识复用，未访问 GitHub",
            "已保存的是历史观测版本，不代表远程当前状态",
        ] + ([note] if note else []),
    }


def _tree_summary(entries, completeness):
    """★ 区分对象类型；不把所有条目都叫"文件"。"""
    kinds = {}
    for e in entries or []:
        t = (e.get("type") or "unknown")
        kinds[t] = kinds.get(t, 0) + 1
    n = len(entries or [])
    comp = (completeness or "").upper()
    if comp == "COMPLETE":
        desc = (f"已完整枚举，范围内共 {n} 个条目"
                if n else "已完整枚举，该范围内没有任何条目")
    elif comp == "PARTIAL":
        desc = (f"仅获得部分条目（本次 {n} 个），"
                "不能据此推断未出现的路径不存在")
    else:
        desc = f"采集未完成或证据不足（{comp or 'UNKNOWN'}），不得据此判断任何路径"
    return {"entry_count": n, "object_types": kinds,
            "completeness": comp, "description": desc,
            "note": "blob/directory/submodule/symlink 语义各自保留，未合并计数"}


def _existing_claims(store, repo_id):
    rows = store.conn.execute(
        "SELECT asset_id FROM index_rows WHERE asset_type='claim_candidate' "
        "AND repository_id=?", (repo_id,)).fetchall()
    out = set()
    for r in rows:
        got = store.get_asset(r["asset_id"], verify=True)
        if got.get("ok"):
            pl = got["asset"]["payload"] or {}
            if pl.get("normalized_path"):
                out.add(pl["normalized_path"])
    return out


def _now_iso():
    import datetime
    tz = datetime.timezone(datetime.timedelta(hours=8))
    return datetime.datetime.now(tz).isoformat(timespec="seconds")


def analyze_local(*, repo_path, ref="HEAD", data_root=None,
                  target_path="README", facts_limit=20) -> dict:
    """本地 Git 仓库 → 同一条 Snapshot / Facts / Claim / Verification 链路。

    ★ 零网络。★ 只读 git 对象库，不执行仓库代码。
    """
    from knowledge_store import KnowledgeStore
    from ingest_coordinator import ingest_snapshot
    import extractor
    import ingest as FI
    import ec_models as EM
    import verifier as V
    import verification_store as VS
    import local_repo_source as LRS

    from paths import DEFAULT_DATA_ROOT as _DDR
    root = data_root or _DDR
    p = db_path(root)
    guard_inside_project_db(p)
    p.parent.mkdir(parents=True, exist_ok=True)

    try:
        snap, blobs, meta = LRS.collect_local(repo_path, ref=ref)
    except LRS.LocalRepoError as err:
        raise SkillError(f"本地仓库读取失败：{err.detail}",
                         code=err.code, exit_code=EXIT_UNAVAILABLE,
                         detail={"repo": repo_path, "code": err.code})

    store = KnowledgeStore(str(p))
    facts, claims, verifs = [], [], []
    try:
        sid = ingest_snapshot(store, snap)["asset_id"]
        repo_id = meta["repository_id"]
        commit_sha = meta["commit_sha"]

        # ★ 内容级链路：捕获字节 → 内容资产 → 内容事实
        import local_content_ingest as LCI
        import success_contract as SC
        content_results = LCI.ingest_local_content(
            store, data_root=root, repository_id=repo_id,
            commit_sha=commit_sha, snapshot_asset_id=sid,
            blobs=blobs, tree_paths=set(blobs))
        content_facts_total = sum(r.get("facts") or 0 for r in content_results)

        existing = _existing_claims(store, repo_id)
        if target_path and target_path not in existing:
            f = extractor.extract_file_path_observation(
                store, snapshot_asset_id=sid, target_path=target_path)
            FI.ingest_fact(store, f)
            claim = EM.build_path_claim(
                repository_id=repo_id, commit_sha=commit_sha,
                target_path=target_path, expected_exists=True,
                claim_origin="skill_analyze_local")
            ver = V.verify_path_claim(store, claim, [f.fact_id])
            VS.ingest_claim(store, claim)
            VS.ingest_verification(store, ver, repository_id=repo_id)
            facts.append(f.fact_id)
            claims.append(claim.claim_id)
            verifs.append({"verification_id": ver.verification_id,
                           "status": ver.status})

        return {
            "ok": True,
            "repository_id": repo_id,
            "commit_sha": commit_sha,
            "root_tree_sha": meta["root_tree_sha"],
            "snapshot_asset_id": sid,
            "source": "LOCAL_GIT",
            "network_requests": 0,
            "file_count": meta["file_count"],
            "blob_count": meta["blob_count"],
            "target_path": target_path,
            "facts": facts, "claims": claims, "verifications": verifs,
            "content": content_results,
            "content_facts_total": content_facts_total,
            "struct_facts_total": sum(r.get("struct_facts") or 0
                                      for r in content_results),
            # ★ D-42 防护：ok=True 只代表 COMMAND_EXECUTED，知识是否真的建立看契约
            "success_contract": SC.build_contract(
                executed=True, snapshot=True,
                content_captured=bool(content_facts_total),
                parsing=bool(content_facts_total),
                facts=content_facts_total,
                claims=len(claims), verifications=len(verifs),
                queryable=bool(content_facts_total or facts),
                coverage={
                    "files_total": len(content_results),
                    "files_extracted": sum(1 for r in content_results
                                           if r.get("status") == "EXTRACTED"),
                    "files_skipped": [r["file_path"] for r in content_results
                                      if r.get("status") != "EXTRACTED"],
                }),
            "limitations": [
                "本地 Git 采集：零网络，只读对象库",
                "不执行仓库代码、不跑安装脚本或测试",
                "本地仓库不是 GitHub 远程仓库",
            ],
        }
    finally:
        store.close()


def _record_repository_name(store, *, repository_id, resolved, requested, commit_sha):
    """U-2：把仓库显示名记为独立观测资产。

    ★ 不改 repository_snapshot 的内容身份 —— to_asset_payload() 只含
    content_payload，把 full_name 塞进去会改哈希、破坏幂等与重采判定。
    ★ 名字只是展示增强：任何失败都不得影响采集主流程。
    """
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
        }
        op = "reponame-%s-%s" % (repository_id, str(commit_sha)[:12])
        draft = _AM.AssetDraft(
            asset_type="subject_record",
            logical_identity="SL-REPONAME-%s" % repository_id,
            repository_id=str(repository_id),
            payload=payload, asset_version=1, operation_id=op)
        store.append_asset_and_advance(draft, expected_version=None,
                                       operation_id=op)
    except Exception:
        # ★ 名字只是展示增强，绝不阻断采集；但也不静默 —— 记到台账外
        import sys as _s
        _s.stderr.write("WARN reponame: %s\n" % (_s.exc_info()[1],))
        return
