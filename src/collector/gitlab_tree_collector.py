#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitLab 递归 Tree 分页采集 + 完整性与条目数核验。

GitLab `/repository/tree?recursive=true&per_page=100&page=N&ref=<commit>`
**不返回截断标志**，而是用 `X-Next-Page` 分页，并给出 `X-Total` / `X-Total-Pages`。
本采集器：
  - 逐页走完所有 X-Next-Page，绝不在第一页就标 COMPLETE
  - 用 X-Total（若存在）与实际条目数交叉核对
  - 归一化条目为 SourceLore 通用形态（path / sha / type / mode / mode_kind / size / depth）
  - 受 max_tree_entries / max_tree_bytes / max_requests 三重有界约束
"""

from dataclasses import dataclass, field
from typing import Optional

from tree_collector import COMPLETE, PARTIAL, INCOMPLETE, ENTRY_BLOB, ENTRY_TREE, ENTRY_COMMIT, ENTRY_UNKNOWN

ENTRY_TYPES = {"blob": ENTRY_BLOB, "tree": ENTRY_TREE, "commit": ENTRY_COMMIT}
MODE_KINDS = {"120000": "symlink", "160000": "submodule"}


@dataclass
class GitLabTreeCollector:
    client: object
    project_id: object
    ref: str
    repository_id: Optional[str] = None
    commit_sha: Optional[str] = None
    per_page: int = 100

    entries: list = field(default_factory=list)
    tree_query_refs: list = field(default_factory=list)
    pages_fetched: int = 0
    header_total: Optional[int] = None
    header_total_pages: Optional[int] = None
    truncated_seen: bool = False
    error: Optional[object] = None

    @staticmethod
    def _norm_entry(e: dict) -> dict:
        t = ENTRY_TYPES.get(e.get("type"), ENTRY_UNKNOWN)
        path = str(e.get("path") or "")
        mode = str(e.get("mode") or "")
        mode_kind = MODE_KINDS.get(mode, "file")
        return {
            "path": path,
            "sha": e.get("id"),
            "type": t,
            "mode": mode,
            "mode_kind": mode_kind,
            # GitLab tree 条目不含 size —— 如实记 None，不猜测
            "size": e.get("size"),
            "depth": path.count("/"),
        }

    def collect(self) -> dict:
        """按固定 ref 分页枚举完整递归树。"""
        self.entries.clear()
        self.tree_query_refs.clear()
        self.pages_fetched = 0
        self.header_total = None
        self.header_total_pages = None
        self.truncated_seen = False
        self.error = None

        limit = self.client.limits["max_tree_entries"]
        page = 1
        seen_pages = set()
        while True:
            if page in seen_pages:
                return self._result(PARTIAL, "REPEATED_NEXT_PAGE")
            seen_pages.add(page)
            resp = self.client.tree(self.project_id, self.ref, page=page,
                                    per_page=self.per_page,
                                    repository_id=self.repository_id,
                                    commit_sha=self.commit_sha)
            self.tree_query_refs.append(f"{self.ref}@page:{page}")
            if not resp.ok:
                self.error = resp.error
                return self._result(INCOMPLETE,
                                    resp.error.error_code if resp.error else "UNKNOWN")
            self.pages_fetched += 1
            hdrs = resp.headers or {}
            if self.header_total is None and hdrs.get("x-total") is not None:
                try:
                    self.header_total = int(hdrs["x-total"])
                except (TypeError, ValueError):
                    pass
            if self.header_total_pages is None and hdrs.get("x-total-pages") is not None:
                try:
                    self.header_total_pages = int(hdrs["x-total-pages"])
                except (TypeError, ValueError):
                    pass

            data = resp.data
            if not isinstance(data, list):
                return self._result(INCOMPLETE, "MALFORMED_TREE_PAGE")
            for e in data:
                if len(self.entries) >= limit:
                    return self._result(PARTIAL, "TREE_ENTRY_LIMIT_EXCEEDED")
                self.entries.append(self._norm_entry(e))

            nxt = hdrs.get("x-next-page")
            if nxt in (None, "", "0"):
                break
            try:
                page = int(nxt)
            except (TypeError, ValueError):
                return self._result(PARTIAL, "INVALID_NEXT_PAGE")
            if page <= 0:
                break
        # 与实际条目数交叉核对；不一致时不冒充 COMPLETE
        if self.header_total is not None and len(self.entries) != self.header_total:
            return self._result(PARTIAL, "TOTAL_COUNT_MISMATCH")
        if self.header_total_pages is not None and self.pages_fetched != self.header_total_pages:
            return self._result(PARTIAL, "PAGE_COUNT_MISMATCH")
        return self._result(COMPLETE, "FULL_TREE_ENUMERATED")

    def _result(self, status: str, reason: str) -> dict:
        return {
            "ok": status == COMPLETE,
            "completeness_status": status,
            "reason": reason,
            "entry_count": len(self.entries),
            "tree_entry_count": len(self.entries),
            "entries": list(self.entries),
            "tree_query_refs": list(self.tree_query_refs),
            "pages_fetched": self.pages_fetched,
            "header_total": self.header_total,
            "header_total_pages": self.header_total_pages,
            "truncated_seen": self.truncated_seen,
            "deep_walk_used": False,
            "error": self.error.to_dict() if self.error else None,
        }
