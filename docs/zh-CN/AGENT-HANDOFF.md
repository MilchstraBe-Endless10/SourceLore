# SourceLore 子代理持久交接协议

> 本文件是所有代理执行 SourceLore 任务前的必读入口。它解决“只记住当前对话、做到 PR 就停、忘记版本/日志/验收”的问题。默认语言为简体中文。

## 0. 强制读取顺序

开始任何代码、Skill、网站接入、GitHub 接入、版本或发布工作前，按顺序读取：

1. `docs/zh-CN/AGENT-MEMORY.json`
2. 本文件 `docs/zh-CN/AGENT-HANDOFF.md`
3. `docs/zh-CN/WEBSITE-INTAKE-LEDGER.md`（网站任务必读）
4. `skill/sourcelore/references/intake-preflight.md`
5. `skill/sourcelore/SKILL.md`
6. `skill/sourcelore/references/release-and-finalization.md`
7. `skill/sourcelore/references/product-acceptance.md`
8. `skill/sourcelore/references/sync-and-refresh.md`
9. `docs/zh-CN/VERSIONING.md`
10. `docs/zh-CN/RELEASE-PROCESS.md`
11. `docs/zh-CN/VERSION-LEDGER.md`
12. `CHANGELOG.md`

读取完成后，必须先从 GitHub 回读 `origin/main`（推荐 `git ls-remote origin main` 或 GitHub API），再在交接报告中写出：实时 main commit、源码版本、Latest Release、目标来源类型（GitHub 或 website）和本次任务的分支。`AGENT-MEMORY.json` 的 `last_audited_main_commit` 只是带时间的审计基线，不是实时指针。

## 1. 来源类型不能混淆

### GitHub 仓库

- 绑定真实 `repository_id`、owner/name 和固定 `commit_sha`。
- 所有 Blob、Fact、Claim、Evidence、FTS 和语义命题同时绑定仓库与 Commit。
- 仓库专用 `inspect/query/answer/semantic-query` 只能接收 GitHub repository identity。

### 公开网站

- 绑定 `site_id=web-…` 与不可变 `snapshot_id=ws-…`，没有 Git Commit。
- 使用 `web plan/discover/capture/ingest/derive/inspect/evidence/produce/claims/query/answer/audit/show-section`。
- 网站语义必须走 `web evidence → web produce → web claims`。
- 将 `web-…` 传给仓库入口必须得到 `WEBSITE_USE_WEB_NAMESPACE`，不能误报“仓库不存在”。
- `selected_pages_only`、缺失页、动态页和保留策略拒绝必须写进 A–F 报告，不能宣称完整覆盖。

## 2. 网站接入交接要求：防止一页冒充全站

网站任务必须额外读取 `docs/zh-CN/WEBSITE-INTAKE-LEDGER.md`，并在开始/中途/结束交接中维护：

- `selected_pages`：本次授权且实际进入选择集的页面；逐页记录 URL、表示、状态、字节/hash、sections/claims。
- `blocked_pages`：属于范围但被 no-store/noindex/private、动态、登录、格式、预算或其他策略拒绝的页面；逐页记录 block code、事实依据和是否可重试。
- `not_selected_pages`：discover 发现但未获得本次选择授权的页面；不能写成缺失或不存在。
- `retryable_pages`：只有网络临时故障或条件经用户明确改变后才可重试；每次重试必须重新核对 retention headers 和 robots。
- `coverage_state`：只能是 `COMPLETE`、`SELECTED_PAGES_ONLY`、`PARTIAL` 或 `BLOCKED`。一页索引、若干索引链接或一批 claims 都不能自动升级为 `COMPLETE`。

网站最终报告必须附 A–F：真实 site/snapshot、每页 CAS/hash、derive/FTS、evidence→produce claims、跨进程离线复用和覆盖状态。若有 blocked/not-selected 页面，必须列出它们以及重新尝试条件。no-store/noindex/private/noai 等硬限制不可通过脚本、代理、改头或伪造 content type 绕过；脚本只能执行正式 CLI 和记录公开响应。

## 3. 每次任务的可执行检查单

### A0. 新仓库不可绕过的 preflight

- [ ] 使用已验证的 beta17 clean install 与官方 ZIP（SHA-256 `3ccf3b9043ee8e2fd65383f7b2c5ef353d53d0059d6ec67dd767259b66cce683`）。
- [ ] 运行 `python tools/intake_preflight.py`；`doctor` 必须 `ok=true`、`healthy=true`，CLI 必须 `0.1.0-beta.17`。
- [ ] 不使用 dirty/behind 的 SourceLore checkout；显式 `--worktree` 失败即停止。
- [ ] 为每个新仓库指定全新、空的 `SOURCELORE_DATA_ROOT`；已有 `kb.db` 或旧资产必须被拒绝。
- [ ] 门禁 manifest 必须记录来源类型、canonical URL/site URL（GitHub 还要 repository_id + 固定 Commit）、CLI 版本、ZIP hash、data root；网站不得伪造 GitHub 字段。
- [ ] 后续所有 capture/derive/semantic/query/answer 同时按 repository_id + commit_sha 过滤；不得自动降级到旧 Beta 或旧数据库。

### A. 开始前

- [ ] 已按第 0 节读取全部文件。
- [ ] 已核对 GitHub main、`version.py`、Latest Release 和当前 CHANGELOG。
- [ ] 已创建隔离分支，记录 base commit。
- [ ] 已写清目标、范围、禁止事项、预计输出和停止条件。
- [ ] 已确认不触碰用户 dirty worktree、SourceLore_Data、CAS、凭据。

### B. 证据与实现

- [ ] 先运行 plan/inspect，确认身份和版本/快照。
- [ ] 只采集真实授权范围内的代表性正文。
- [ ] 验证 OID/SHA256/字节数/身份绑定；网站验证 URL、page hash、snapshot。
- [ ] derive 后核对实际 FTS/section 数，不以 CLI “writes” 代替数据库回读。
- [ ] semantic-evidence 后执行 dry-run，再正式 produce；新进程回读全部 claims。
- [ ] 明确区分文档自述、源码事实、配置声明、运行时测试和推断。
- [ ] 对无证据主题返回 NO_EVIDENCE，不制造命题。

### C. 测试与验收

- [ ] targeted tests 通过。
- [ ] clean HOME + clean SOURCELORE_DATA_ROOT + 项目隔离虚拟环境下跑完整 CI 等价测试。
- [ ] 安装器和 `doctor` 通过并核对版本。
- [ ] 离线 query/answer/audit 在新进程运行，network=0、writes=0。
- [ ] 错误仓库/Commit/snapshot 能被拒绝。
- [ ] 检查引用、字节、section、claim、packet 绑定。
- [ ] Feishu 先 config-check；凭据缺失时只做 preview，不伪造同步。

### D. GitHub 发布闭环

用户要求同步/发布时，以下每一步都必须完成：

1. 修改第一方代码、Skill、测试、文档。
2. 更新 `src/skill_interface/version.py`。
3. 更新 `CHANGELOG.md`，写清问题、修复、优化、修改文件、限制和验证；Release body 按 [RELEASE-NOTES-STANDARD.md](RELEASE-NOTES-STANDARD.md) 的四要素撰写，不得只留 GitHub 自动生成的 PR 列表。
4. 更新 `docs/zh-CN/AGENT-MEMORY.json` 的当前状态、版本历史和日志字段；必要时更新本文件。
5. 跑 targeted + clean CI-like tests。
6. commit 并 push 主题分支。
7. 创建 PR，记录分支、base commit、改动和测试。
8. 等待 CI；失败必须修复并重跑。
9. 合并 PR 到 `main`，回读合并 commit。
10. 从已验证 main commit 创建 Tag。
11. 运行 Release workflow。
12. 下载 Release ZIP，校验 `SHA256SUMS.txt` 和 `RELEASE_INFO.json`。
13. 用独立目录安装，运行 `doctor` 和 `--version`。
14. 回读 GitHub Release 的 draft/prerelease/Latest、资产和 Tag 解引用 Commit。
15. 只有上述全部通过，才能报告“已发布”；否则只能报告卡在哪一步。

### E. 最终报告必须回答

- 做了什么？
- 修复了哪些问题？
- 优化了哪些内容？
- 改了哪些文件？
- 当前版本和上一版本是什么？
- 测试、CI、合并 commit、Tag、Release URL 是什么？
- ZIP/SHA256/RELEASE_INFO/安装器是否一致？
- GitHub Latest 指向什么？源码版本与 Latest 是否一致？
- 哪些内容仍未完成？是代码问题、证据不足还是第三方政策限制？
- SourceLore_Data、CAS、凭据和用户 dirty worktree 是否保持未上传/未覆盖？

## 4. 记忆与多代理协作

代理之间不依赖聊天上下文。每个代理必须读取本文件和 `AGENT-MEMORY.json`，并通过 GitHub 分支/文件/PR 交接。每次交接必须包含：

```yaml
task_id:
source_type: github | website
scope:
base_commit:
branch:
files_changed:
version_before:
version_after:
tests:
ci:
blockers:
next_action:
claim_of_done:
```

禁止以下不完整结论：

- 只有计划或“已收到”；
- 只有本地测试；
- 只有 dry-run；
- 只创建分支/PR；
- 只上传 ZIP；
- 把 prerelease 当 Latest；
- 把网站 snapshot 当 GitHub Commit；
- 把 SourceLore_Data 写入 Git；
- 把 no-store/noindex/private 绕过去；
- 使用 DeepSeek Harness。

## 5. 日志维护格式

每个版本在 `CHANGELOG.md` 和记忆文件中至少记录：

- 版本、日期、发布状态（Latest / prerelease）
- 原问题
- 修复内容
- 优化内容
- 修改文件
- 测试和 CI
- 合并 commit、Tag、Release URL
- 资产 SHA256、RELEASE_INFO、安装器结果
- 未完成事项与限制
- 是否修改本地知识库或用户工作树

## 6. 完成判据

任务只有同时满足以下条件才算完成：

- 代码/Skill/文档已提交并合并 main；
- 测试和 CI 真实通过；
- 版本源、CHANGELOG、记忆文件一致；
- 发布任务已完成 Tag、Release、资产校验、安装器和远程回读；
- 网站/GitHub 的 A–F 验收证据完整；
- 未把本地知识数据、第三方正文、凭据或用户 dirty worktree 上传/覆盖；
- 最终报告明确列出剩余限制。

若任一项未满足，必须报告具体阻塞，不能使用“基本完成”“已上传”等模糊表述。
