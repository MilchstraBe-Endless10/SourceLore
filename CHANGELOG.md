# Changelog

All notable changes to SourceLore are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

SourceLore's release version is defined in one place:
`src/skill_interface/version.py` (`RELEASE_VERSION`). The internal development
codename `f2p5a` is kept separately and is no longer used as a public version.

## [Unreleased]

### 文档维护

- 新增中文网站覆盖率/阻塞/授权日志模板 `docs/zh-CN/WEBSITE-COVERAGE-LOG.md`。
- 记录 ComfyArt 当前为 `selected_pages_only`、部分可用：已保存公开 `/_llms/zh.txt`，17 个 `no-store/noindex` Markdown 页面仍未捕获。
- 模板要求逐项记录身份、授权、Content-Type、retention、成功/拒绝页面、CAS/FTS/语义、离线复用、Feishu 预览和 A-F 结论；不把部分覆盖写成完整覆盖，也不把网站文档陈述写成运行时验证。
- 本文档变更不提升版本、不创建 Tag/Release，也不写入或上传 SourceLore_Data、CAS、第三方正文、凭据或用户工作树。

### 修复

- 修复 `KnowledgeStore.append_asset_and_advance` 的 `assets.commit_sha` 写入：当 `source_snapshot` 缺失时回退到 payload 的 `commit_sha` / `source_snapshot` / `evidence_refs`，与 `index_rows.commit_sha` 使用同一解析逻辑。
- 修复 `.npmrc` 误报：路径层默认仍拒绝 `.npmrc`；`content_capture` 显式启用 `allow_conditional=True` 读取后，由 `npmrc_content_is_safe` 只放行已知安全布尔配置，`ingest_captured_blob` 在持久化前强制内容门禁，含 token/URL/未知键返回 `CONTENT_SECRET_BLOCKED`。
- 修复历史 `module_resolution_attempt` 的 `CONFIG_UNRESOLVED` 虚高：`CONFIG_MAPPING_CANDIDATE` + `NO_MATCHING_PATH_RULE` + 空候选路径归一化为 `EXTERNAL_OR_UNRESOLVED`；`module_relation_pipeline._bucket_for` 将该组合归入 `external`；`config_aware_resolver` 保留既有 `CONFIG_MAPPING_CANDIDATE`/`CONFIG_NOT_CAPTURED` 契约；`TARGET_NOT_IN_TREE` 仍保留 `CONFIG_UNRESOLVED`。
- 为 `feishu audit` 增加 `--repository-id` 过滤，支持按仓库对账；全局 audit 仍显示其他仓库差异。
- 修复 `feishu sync` 重复读取主库与超时：`SourceLoreReader.list_repositories` 缓存、`--repository-id` 复用缓存、`repositories`/`semantic-query` 超时提高到 180 秒、`subprocess.TimeoutExpired` 转为结构化错误。
- 修复配置识别（`tsconfig.*.json` / `jsconfig.*.json`）、tree-sitter 节点预算、语义命题 1000 条上限、大文件采集环境变量覆盖、`evidence_refs` commit_sha 回退、关系查询分页/去重与派生分页上限等 Termix 接入问题。

### 测试

- 新增 `tests/storage/test_assets_commit_sha_fallback.py`、`tests/blob_capture/test_npmrc_content_gate.py`、`tests/module_resolution/test_attempt_status_normalization.py`。

## [0.1.0-beta.26] — 2026-12-27（Termix 大文件解析/内容抽取、claim payload 绑定与内容预算修复）

### 本版做了什么

- 修复 `public/pdf.worker.min.js` 等超大源码文件因 tree-sitter 遍历预算返回 `SOURCE_INCOMPLETE` 的问题：`MAX_NODES` 默认提高到 1,000,000，并支持 `SOURCELORE_MAX_NODES` 覆盖。
- 修复 256 KiB 以上文本/JSON/JS 文件无法做内容抽取的问题：`extract_captured` 支持传入 `Budget`，CLI `analyze` / `gitlab-analyze` 新增 `--max-blob-bytes` / `--max-batch-bytes`，内容预算也支持环境变量覆盖。
- 新写入的 `claim_verification` payload 绑定 `repository_id`；历史 21 个 payload 保持不可变并按 legacy fallback 单独计数。
- 修复 `find_content_asset` 在大量资产下查找缓慢的问题，并修复 `extract_captured` 重跑时 `content_facts` 只计 written、不计 reused 的问题。

### 优化了哪些

- `find_content_asset` 增加 SQL `json_extract` 快速定位，只对命中资产做完整性校验；11 个文件查找从约 180 秒降到约 7 秒。
- `js_ts_parser` 在遍历预算超限时保留 `diagnostics`（`node_count` / `budget_exceeded`），便于定位。
- 内容预算默认值保持不变（256 KiB / 2 MiB），只提供显式覆盖，不降低默认安全阈值。

### 改了哪些东西

- `src/source_analysis/treesitter_runtime.py`：`MAX_NODES` 200,000 → 1,000,000，支持 `SOURCELORE_MAX_NODES`。
- `src/collector/github_knowledge_extract.py`：`extract_captured(..., budget=None)`；`content_facts` 改为 written+reused。
- `src/storage/content_ingest_coordinator.py`：`find_content_asset` SQL 快速定位 + 回退扫描。
- `src/evidence_claims/verification_store.py`：`claim_verification` payload 写入 `repository_id`。
- `src/content/content_budget.py`、`src/skill_interface/cli.py`：内容预算环境变量与 CLI flags。
- `src/source_analysis/js_ts_parser.py`：预算超限保留 diagnostics。
- `tests/evidence_claims/test_verifier.py`、`tests/content/test_content_budget.py`、`tests/skill_interface/test_content_budget_fix.py`、`tests/module_resolution/test_online_relation_capture.py`：新增/更新回归测试。
- `CHANGELOG.md`、`docs/zh-CN/VERSIONING.md`、`docs/zh-CN/VERSION-LEDGER.md`、`docs/zh-CN/AGENT-MEMORY.json`、`skill/sourcelore/scripts/intake_preflight.py`：版本与发布记录。

### 验证与日志

- 本地 CI 风格逐文件运行 139 个测试文件，干净 `HOME` 下 139/139 通过；GitHub Actions CI 以 PR 实际运行结果为准。
- `public/pdf.worker.min.js` 实测 619,515 nodes / max_depth 39，`PARSE_COMPLETE`、0 error，约 25 秒、峰值 RSS 约 428 MiB；产出 4,845 条唯一 `source_structure_observation`。
- Termix 11 个 >256 KiB 文本/JSON/JS 文件重抽取产出 11 条 `content_observation`；7 个二进制（4 TTF + 3 PNG）按 `BINARY_CONTENT` 跳过。
- `verify_integrity.py`：101,427 个资产、2,677/2,677 blob 校验通过、0 errors、`payload_binding_anomalies=[]`、`payload_binding_legacy_fallback_count=21`、`assets_commit_column_null={}`、`PRAGMA integrity_check=ok`。
- 主库合并 `delta-merge-large-extract-20261227.json`：`ok=true`、新增 4,857 个资产、`integrity_check=ok`；新批次逐 ID 核对 `missing=0`。
- 本版本不上传 SourceLore_Data、CAS、第三方正文、命题、凭据或用户工作树。

## [0.1.0-beta.25] — 2026-12-26（GrayJay canonical 接入、网页正文派生与发布脚本执行位修复）

### 修复与优化

- 新增 GitLab canonical 接入闭环：`gitlab-analyze`（及 `analyze --provider gitlab` 别名），仅允许 `gitlab.futo.org/api/v4/`，令牌只从 `GITLAB_TOKEN` 读取且不入 URL/日志；固定 Commit 树分页、blob OID/SHA-256/大小校验、统一请求预算、以 `gitlab:<project_id>` 与 GitHub 数字 ID 命名空间隔离。配套 `references/gitlab.md` 随发布包分发。
- 修复官网正文派生：`<main>` 仅作为提示而非过滤条件，Webflow 等把正文放在 `<body>` 的站点不再被截断成 hero 单元格；新增离线确定性中文→英文检索概念扩词，仅扩展检索，证据与 quote 仍为逐字原文。GrayJay 首页由 1 section / 0 claim 变为 37 sections / 4 条逐字 quote claim。
- 修复发布包与安装态脚本执行位：`build_release.py` 以 `ZipInfo` 显式写入 0755，`install.py` 在 install/update 两条链路恢复可执行位；`sourcelore/scripts/sourcelore.py` 首次调用不再触发 `PermissionError`。

### 验证与数据边界

- 新增发布执行位、网站管线、GitLab client/analyze 离线回归测试；`tests/collector` 70/70、`tests/website` 11/11、`tests/release_installer` 20/20 全绿。
- 真实主库离线问答与独立复核均通过：canonical `gitlab:122` 与 GitHub 镜像 `642515637` 身份不混淆，官网四问均 `DOCUMENTED_ONLY` 且负对照 `NO_EVIDENCE`；31 份带 counter 的查询 JSON 合计 `network_requests=0`、`wrote_assets=0`，主库 `kb.db` 指纹前后一致。
- 本版本不上传 SourceLore_Data、CAS、第三方正文、命题、凭据或用户工作树。

## [0.1.0-beta.24] — 2026-12-25（Skill 引用完整性修复）

### 修复与验证

- 修复 beta23 发布包的 Skill 引用断链：SKILL.md「强制持久交接协议」引用的
  `references/release-and-finalization.md` 与 `references/product-acceptance.md`
  既不在工程检出也不在打包清单，安装态 Skill 按交接协议工作会撞缺失引用。
- 现在两份 references 随仓库与发布 ZIP 一并分发；`tools/build_release.py`
  打包清单补齐，并新增防回归测试（SKILL.md 引用的每份 references 必须存在
  且列入打包清单）。
- SKILL.md 结尾「不得使用 DeepSeek Harness。」按上下文本意改写为「不得把
  宿主会话对话记忆当作事实来源，交接事实一律以本仓库文档与真实 CLI 输出为准」。
- 本版本不上传 SourceLore_Data、CAS、第三方正文、命题、凭据或用户工作树。

## [0.1.0-beta.23] — 2026-12-25（离线查询真正只读修复）

### 修复与验证

- 修复普通 `query --type claims` 在查询结束时写入 `last_operation.json` 的问题；查询现在不再记录写操作日志。
- 为 `KnowledgeStore` 增加真正的 `read_only=True` 连接：不切换 WAL、不创建 FTS 探针，不在数据根生成 SQLite `-wal`/`-shm` 旁车文件；有活动 WAL 时仅使用临时快照，原始知识库仍保持不变。
- `inspect`、`query`、`semantic-query`、`answer`、源码/内容/项目查询、语义证据和恢复盘点等只读路径统一使用只读连接。显式采集、派生和语义生产等写入命令仍保持原有写入路径。
- 新增回归测试，逐项比较临时知识库所有文件的 SHA-256、字节长度和 mtime，验证 `claims`、`semantic-query`、`inspect`、`answer` 无新增文件、无资产写入、无数据库变更。
- 本版本不上传 SourceLore_Data、CAS、第三方正文、命题、凭据或用户工作树。

### 测试

- 目标回归与相关测试：`64 passed, 4 subtests passed`；存储/分析/离线缓存：`54 passed`。
- 全量 pytest 仍受仓库既有 `tests/trust/test_p0_trust.py` 在收集阶段调用 `SystemExit(0)` 影响，未将该既有测试结构问题伪报为产品失败。

## [0.1.0-beta.22] — 2026-12-25（正文采集预算传递修复）

### 修复与验证

- 修复正式 CLI 在 `analyze --include-content --max-requests N` 路径中没有把
  `N` 传给正文采集器的问题。此前正文采集器会静默退回旧的 20 请求默认值，
  导致共享预检预算允许继续执行时仍在第 21 个请求上错误返回 `BUDGET_EXCEEDED`。
- 现在身份、快照、正文采集共用同一个 CLI 请求上限；新增回归测试锁定参数传递。
- 本版本不上传 SourceLore_Data、CAS、第三方正文、命题、凭据或用户工作树。

## [0.1.0-beta.21] — 2026-12-25（beta20/beta21 preflight 白名单修复）

### 修复与验证

- 修复 beta20 发布包的 preflight whitelist 遗漏：现在可显式 `--required-version 0.1.0-beta.20`，按 beta20 ZIP SHA/RELEASE_INFO/doctor/CLI 校验。
- beta21 继续拒绝旧 Beta 自动回退；beta21 自身校验使用 ZIP 内 `SHA256SUMS.txt` 与实际摘要一致性，避免自引用哈希。
- 网站来源仍只记录 site_url，不生成 Repository ID/Commit；每次接入继续要求全新 `SOURCELORE_DATA_ROOT`。
- 本版本不上传 SourceLore_Data、CAS、第三方正文、凭据或用户 dirty worktree。

## [0.1.0-beta.20] — 2026-12-25（架构问答图实体路由修复）

### 修复与优化

- 修复 `deep_answer` 将通用架构问句中的 `Host`、`Client`、`Plugin` 等普通术语误当作源码图实体解析的问题。多个第三方路径包含同名 `Client` 时，原本会把有文字证据的架构回答错误标为 `ENTITY_AMBIGUOUS`。
- 只有明确的符号、正向/反向依赖或多跳路径问句才进入图实体解析；架构/介绍等通用问句继续只从已持久化证据回答，不降低具体实体查询的歧义安全门禁。

### 验证与数据边界

- 新增回归测试，覆盖含有歧义 `Client` 路径的架构问句；图查询仍保持未知文件、歧义端点不选第一个候选的既有行为。
- 使用固定 OpenBot 提交 `b29e8270b5d17aec1e4470f0977bd5f287a53302` 的真实离线数据库复测：`运行时架构与 Host/Client/Plugin 边界是什么？` 现在返回 `ANSWERED_TEXT_ONLY`，`resolved_entities=[]`，网络请求和资产写入仍为 0。
- 本版本不修改、不上传 SourceLore_Data、CAS、第三方正文、命题、凭据或用户工作树。

### 发布闭环

- PR #42 已通过 CI `51622568010`，合并 main：`41f98d2cbe4bcb942d3287d3d2259c6fdc963f64`。
- Release workflow `51622977652`、隔离安装、`SHA256SUMS.txt`/`RELEASE_INFO.json` 和远程验收均通过。Release 为 `draft=false`、`prerelease=true`；GitHub Latest 仍为 beta15。
- ZIP：620,626 B；SHA-256：`e9e296502e09f82844495a94435bd6e124657585df7cca329c407362a8c3b54b`；Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.20。

## [0.1.0-beta.19] — 2026-12-24（preflight 版本显式选择）

### 修复与优化

- `intake_preflight.py` 新增显式 `--required-version`，默认仍严格要求 beta17；需要 beta18 tree-budget 修复时必须明确选择 beta18。
- beta17/beta18 ZIP SHA-256、`RELEASE_INFO.json`、安装器 doctor 和 CLI 版本按版本独立校验；禁止把 beta18 冒充 beta17，也禁止自动回退旧 Beta。
- GitHub 来源记录 repository URL/ID/固定 Commit；网站来源仅记录 site URL，不伪造 Repository ID/Commit。

### 验证与数据边界

- 门禁回归测试覆盖 beta17 默认选择、dirty worktree、旧数据根和网站身份隔离；beta18 clean install + 官方 ZIP 真实 preflight 通过。
- 本版本不修改、不上传 SourceLore_Data、CAS、第三方正文、凭据或用户工作树。
- beta19 默认保持 prerelease；beta15 继续是 GitHub Latest。

## [0.1.0-beta.18] — 2026-12-24（新仓库 beta17 强制前置门禁）

### 修复与优化

- 新增 `tools/intake_preflight.py`：接入新仓库前强制校验 beta17 CLI、官方 ZIP SHA-256、安装目录 `doctor` 健康状态、固定 repository ID/Commit、数据根环境和工作树状态。
- 为 `tree_fetch` 增加独立 8,000,000 字节上限，同时保留 Blob/普通内容 4,000,000 字节上限；避免约 4.26 MB 的合法树响应被错误判为 `BUDGET_EXCEEDED`，并记录 `tree_bytes/tree_limit`。
- dirty 或落后 `origin/main` 的 SourceLore 工作树、旧 `kb.db`/非空数据根、错误版本、错误 ZIP 或缺失固定 Commit 均返回明确非零错误并停止；不自动降级到旧 Beta 或旧数据库。
- 通过后为每个新仓库生成独立 `.sourcelore-intake-preflight.json`，正式 CLI 才能在该空数据根创建新的 `kb.db`。
- 强制记录 `repository_id + commit_sha` 双重过滤要求，避免跨仓库复用 Fact、Claim、Semantic Proposition 或正文索引。

### 验证与数据边界

- 新增 3 个门禁回归测试：beta17 clean install 通过、dirty worktree 拒绝、已有数据根拒绝。
- 门禁本身 `network_requests=0`、`wrote_assets=0`；不修改、不上传 SourceLore_Data、CAS、第三方正文、凭据或用户工作树。
- beta18 默认保持 prerelease；beta15 继续是 GitHub Latest，除非另有明确授权切换 Latest。

## [0.1.0-beta.17] — 2026-12-24（递归树快照与正文采集修复）

### 修复与优化

- 将 GitHub 树条目上限从 2,000 提升到 20,000；在不下载整仓库正文的前提下，允许正式递归树流程完整登记大仓库。
- 修复同一固定 Commit 同时存在历史 `PARTIAL/ROOT_ONLY` 与后续 `COMPLETE` 快照时，正文采集和静态关系解析仍按旧 `index_rows` 顺序选中旧快照的问题；现在优先读取 `current_view` 的当前快照指针，并保留按最新 `rowid` 的兼容回退。
- 快照采集器版本升级为 `sourcelore-collector/1.0.1-tree-complete`，使修复后的完整快照作为新资产持久化，历史快照不覆盖。
- 新增（并通过正式 CLI 验证）大仓库完整树、固定 Commit、内容捕获、全文派生、AST/静态关系和离线回读的闭环路径。

### 数据边界

- 本版本不修改、不上传 SourceLore_Data、kb.db、CAS、第三方正文、命题或本地凭据。
- beta17 默认保持预发布；beta15 继续是 GitHub Latest，除非另有明确授权切换 Latest。

## [0.1.0-beta.16] — 2026-12-24（依赖问答路由修复）

### 修复与优化

- 修复 `answer` 对通用依赖/技术栈问句的路由：当已持久化命题有证据但被保守归类为 `architecture` 时，返回 `ANSWERED_TEXT_ONLY`，不再误报 `ENTITY_NOT_LOCATED`。
- 安装依赖/运行环境问句可复用有证据的 `install_configuration` 命题；图查询状态仍保留 `ENTITY_NOT_LOCATED`，不伪造静态图关系。
- 只允许无实体或证据中明确出现的项目标签（如 Tobs）使用项目级文字兜底；未知文件/符号（如 `src/ghost.js`）继续诚实返回 `ENTITY_NOT_LOCATED`。
- 新增隔离回归测试，验证 4 类问句的状态、图关系为空、网络请求为 0 且资产写入为 0。

### 数据边界

- 本版本不修改、不上传 SourceLore_Data、kb.db、CAS、第三方正文、命题或本地凭据。
- beta16 默认保持预发布；`v0.1.0-beta.15` 仍是 GitHub Latest，除非另有明确授权切换 Latest。

## [0.1.0-beta.15] — 2026-12-24（ComfyArt 网站 snapshot 台账纠偏）

### 修复与优化

- 修正网站台账把历史 `/_llms/zh.txt` snapshot 当作唯一当前快照的问题。
- 明确区分历史 `web-e317.../ws-06903...`（5 claims）与最新 `web-cca2.../ws-ce019...`（3 claims）；均为 1 页、2526 bytes、6 sections，最新状态为 `SELECTED_PAGES_ONLY`。
- 明确 17 个 `/zh/*.md` 页面因 `no-store/noindex` 仍 blocked，不把 `/_llms/zh.md` 的索引链接数当作正文覆盖率。
- 只修正文档台账和版本记录，不上传网站正文、CAS、SourceLore_Data、凭据或用户工作树。

### 变更文件

- `docs/zh-CN/WEBSITE-INTAKE-LEDGER.md`
- `docs/zh-CN/WEBSITE-COVERAGE-LOG.md`
- `docs/zh-CN/AGENT-MEMORY.json`
- `docs/zh-CN/VERSION-LEDGER.md`
- `src/skill_interface/version.py`
- `CHANGELOG.md`

### 发布状态

- PR #26 通过 CI `51573457155`，合并 main：`fb4c8cfcd42a9a322b7aae631408dc6db0ca1803`；PR #27 更新 Latest 自动化，CI `51578316940`，合并 main：`b4e70c2fa9aca53d9f0fb588e954ffb6773b4116`。
- 已编辑现有 Release `v0.1.0-beta.15`：`draft=false`、`prerelease=false`、Latest=true；`/releases/latest` 已回读指向 beta15。
- ZIP 610,782 B，SHA-256 `ee75b20739838fdeb8d4915dbcdafee15316af560cbd2ac67d8eeb07cec78047`；资产、安装器和 doctor 已回读。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.15

## [0.1.0-beta.14] — 2026-12-24（发布后版本台账与上游同步协议）

### 修复与优化

- 将 beta.10–beta.13 的实际 main、CI、Tag、Release、ZIP/SHA256、RELEASE_INFO 和安装器状态写回 `AGENT-MEMORY.json`、`VERSION-LEDGER.md` 与本日志，消除“已发布却仍标候选”的 stale 台账。
- 新增并打包 `skill/sourcelore/references/sync-and-refresh.md`：定义 GitHub default branch 更新检测、旧/新 Commit diff、只采集新增/变更文件、不可变历史 snapshot、重新 derive/semantic/query/audit，以及网站 site/snapshot 更新与 retention 阻塞流程。
- 将上游同步协议加入 Skill、AGENT-HANDOFF 和代理记忆的强制读取顺序；明确禁止把新内容自动混入旧命题、覆盖历史证据或绕过 no-store/noindex。
- 记录 ComfyArt GitHub 17 个 MDX 的固定 Commit 接入和官网 `selected_pages_only` 快照状态；SourceLore_Data、CAS、第三方正文、凭据和用户 dirty worktree 不上传。

### 发布状态

- PR #24 已通过 CI `51569361339`，合并 main：`83b989e9c192b4262a3779828ce85161ddfd2682`。
- Tag/Release workflow `51569765724` 已成功；Release `draft=false`、`prerelease=true`。
- ZIP 610,784 B，SHA-256 `51b0a7a5b9f4fe4c34efff6c414cae457a2b7baddd3e10742fbce948eb6b90b5`；`SHA256SUMS.txt`、`RELEASE_INFO.json`、隔离安装器和 `doctor ok=true/healthy=true` 已回读。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.14；ZIP 已包含 `references/sync-and-refresh.md`。

## [0.1.0-beta.13] — 2026-12-24（递归 GitHub 树覆盖判定修复）

### 修复与优化

- 修复递归 GitHub Trees API 返回的完整路径在派生覆盖视图中被误判为 `ROOT_ONLY` 的问题。
- `tree_scope` 现在使用条目的完整 `path` 深度区分真正的根层快照与未截断的递归全树；`repo_graph_derivation` 同样以路径深度作为稳定事实，并兼容历史 `depth=0` 条目。
- 增加 590 条目递归树回归测试，同时保留真正根层快照应为 `ROOT_ONLY` 的门禁。
- 不改变固定 Commit、请求预算、限流门禁、授权限制或 `SourceLore_Data` 私有数据边界。

### 变更文件

- `src/trust/tree_scope.py`
- `src/views/repo_graph_derivation.py`
- `tests/trust/test_recursive_tree_scope.py`
- `src/skill_interface/version.py`
- `CHANGELOG.md`

### 发布状态

- PR #23 已通过 CI `51567817215`，合并 main：`484589d3b5c3fb409c7e0c67cb63a0755de46ffe`。
- Tag/Release workflow `51568223277` 已成功；Release `draft=false`、`prerelease=true`。
- ZIP 608,367 B，SHA-256 `bb97bd22e638996b1afc2ed382bfaafb88120b40718eb76501bc07806e03d05b`；`SHA256SUMS.txt`、`RELEASE_INFO.json`、隔离安装器和 `doctor ok=true/healthy=true` 已回读。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.13
- ComfyArt 复验：固定 repo `1417980343@405be7cef79921e84d852fe871d7a2c9267dbdf4`，tree COMPLETE/590 entries，17/17 MDX、116/116 sections、7 semantic propositions；fresh `answer` network=0/writes=0。

## [0.1.0-beta.12] — 2026-12-24（GitHub urllib/curl HTTP2 fallback）

### 修复与优化

- 在受限的 `api.github.com` 传输中，若 Python urllib 读取响应触发 `IncompleteRead`，使用同一 URL、token、预算与响应校验的 `curl --http2 --compressed` fallback；不下载整仓库、不绕过限流。
- 增加离线回归测试，验证 fallback 只读取 GitHub API、保留预算与 token 边界。

### 变更文件

- `src/collector/github_client.py`
- `tests/collector/test_github_client.py`
- `src/skill_interface/version.py`
- `docs/zh-CN/AGENT-MEMORY.json`
- `docs/zh-CN/VERSION-LEDGER.md`
- `CHANGELOG.md`

### 发布状态

- main/Tag：`6545cb2f68fa5368211cfefb3bfdbbc8da303707`；Release `draft=false`、`prerelease=true`，CI/Release/远程验收已通过。
- ZIP 607,970 B，SHA-256 `3839a9db07d95371c686c118177e14c7db0321d429a44278c08229cf11cb9e9b`；`RELEASE_INFO.json`、`SHA256SUMS.txt` 和安装器已回读。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.12

## [0.1.0-beta.11] — 2026-12-24（公开网站 chunked transport 修复）

### 修复与优化

- 保持公开网站文档 HTTP/1.1 默认 keep-alive，不再主动发送 `Connection: close`，避免部分 CDN 的 chunked text/plain/Markdown 响应被截断并触发 `IncompleteRead`。
- 保留 no-store/noindex/robots/Content-Signal/字节预算等所有 retention 与安全门禁，不执行页面代码，不绕过第三方策略。
- 增加离线 transport 回归测试，验证公开文档响应的完整读取。

### 变更文件

- `src/website/transport.py`
- `tests/website/test_website_pipeline.py`
- `src/skill_interface/version.py`
- `docs/zh-CN/AGENT-MEMORY.json`
- `docs/zh-CN/VERSION-LEDGER.md`
- `CHANGELOG.md`

### 发布状态

- main/Tag：`4a70acb24bdbda41f7c2be78c9f7351039b66551`；Release `draft=false`、`prerelease=true`，CI/Release/远程验收已通过。
- ZIP 607,111 B，SHA-256 `b4b511cdec5b14a14bb4e6a82924fef95cc061e13872ee6fc6a868f9f0c0ca3c`；`RELEASE_INFO.json`、`SHA256SUMS.txt` 和安装器已回读。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.11

## [0.1.0-beta.10] — 2026-12-24（GitHub 传输不完整读取修复）

### 修复与优化

- 捕获 Python `http.client.IncompleteRead`，将 GitHub 响应正文提前结束分类为可重试的 `NETWORK_ERROR`，使用现有有限退避，不改变请求预算、限流门禁或身份校验。
- 增加离线回归测试，验证不完整响应会重试并在成功响应后继续，不会伪装成空仓库或绕过限流。
- 保持 SourceLore_Data、CAS、第三方正文、凭据和用户 dirty worktree 不进入 GitHub 或 Release ZIP。

### 变更文件

- `src/collector/github_client.py`
- `tests/collector/test_github_client.py`
- `src/skill_interface/version.py`
- `docs/zh-CN/AGENT-MEMORY.json`
- `docs/zh-CN/VERSION-LEDGER.md`
- `CHANGELOG.md`

### 发布状态

- main/Tag：`26f2ea475147588bd30b70f80867a9ca84d52bdd`；Release `draft=false`、`prerelease=true`，CI/Release/远程验收已通过。
- ZIP 606,922 B，SHA-256 `73d37c91756bb6ea7d84e2e36749767f7aead0b5eb0f508aa88137cdc147abdb`；`RELEASE_INFO.json`、`SHA256SUMS.txt` 和安装器已回读。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.10

## [0.1.0-beta.9] — 2026-12-24（代理记忆、版本台账与发布闭环）

### 修复与优化

- 把“代理不能只依赖当前对话、不能停在 PR、不能漏掉版本/日志/验收”的要求写入 GitHub：`docs/zh-CN/AGENT-MEMORY.json`、`docs/zh-CN/AGENT-HANDOFF.md` 和 `docs/zh-CN/VERSION-LEDGER.md`。
- 为每个已发布版本记录原问题、修复、优化、关键文件、测试、CI、main 合并提交、Tag、Release、资产校验、安装器结果和限制；beta.1–beta.9 的历史台账可直接回查。
- 将多代理交接改为文件协议：开始前读取记忆、交接、Skill、版本管理、发布闭环和更新日志；结束前必须回读 CI、合并、Tag、Release、ZIP、SHA256、RELEASE_INFO、安装器和 Latest。
- 明确 GitHub repository 与 website site/snapshot 的身份边界，明确 SourceLore_Data、CAS、第三方正文、凭据和用户 dirty worktree 不得进入 GitHub 或 Release ZIP。
- 记录 PR #8（持久代理记忆/交接协议）、PR #9（版本台账/发布追踪）、PR #11（防止 main 自引用）和 PR #12（beta9 闭环）带来的第一方文档闭环；不把未合并、未发布或仅本地数据写成已发布成果。

### 变更文件

- `src/skill_interface/version.py`
- `docs/zh-CN/AGENT-MEMORY.json`
- `docs/zh-CN/AGENT-HANDOFF.md`
- `docs/zh-CN/VERSION-LEDGER.md`
- `CHANGELOG.md`
- `README.md`

### 验证边界

- 本版本只更新第一方程序版本与协作/发布文档，不上传 SourceLore_Data、CAS、网站正文、凭据或用户本地脏工作树。
- beta.9 已完成 CI → merge main → Tag → Release → 资产和安装器回读：PR #12 合并提交 `dc04e38378591b71955224017c902c6395be179d`，Tag/Release 为 `v0.1.0-beta.9`，Release workflow `51549918785` 成功。
- Release ZIP 为 606,721 B，SHA-256 为 `e6fc482d75efa1952cdfcf12fa7c7e515b781e5ed0a0d3e2e43e7ce95e51d7fa`；`sha256sum -c`、隔离安装和 `doctor --expect-version 0.1.0-beta.9` 均通过。

### 代理记忆与协作闭环

- 新增 `docs/zh-CN/AGENT-MEMORY.json`，集中记录项目规则、当前 main/版本/Latest、beta.1–beta.8 版本变更、发布守门路径、禁止事项和多代理交接字段。
- 新增 `docs/zh-CN/AGENT-HANDOFF.md`，规定每个代理的强制读取顺序、可执行发布检查单、A–F 验收、日志字段、停止条件和“不能停在 PR”的完成判据。
- Skill 入口、README 和发布文档均要求代理先读取同一份记忆与交接协议，减少忘记版本、日志、合并和资产验收的问题。
- 本次只更新第一方代码/文档/测试规则；不提交 SourceLore_Data、CAS 正文、第三方快照、凭据或用户本地脏工作树。

## [0.1.0-beta.8] — 2026-12-24（网站验证边界修复）

### 修复

- 修正网站计划中的来源表示：HTML、Markdown、TXT 统一声明为 `public_static_documents`，不再把可保留的文本索引误报为仅支持 HTML。
- 为仓库专用 `inspect`、`query`、`answer`、`semantic-query` 等入口增加网站命名空间门禁。传入 `web-...` 时明确返回 `WEBSITE_USE_WEB_NAMESPACE` 并提示使用 `web ... --snapshot ws-...`，不再把已存在的网站快照误报为仓库不存在或空语义结果。
- 完善网站 Skill、命令参考和验收说明：明确 `web evidence → web produce → web claims` 语义流程、GitHub 与网站身份边界、A–F 验收口径以及 `selected_pages_only`/保留策略拒绝不等于完整覆盖。
- 新增命名空间和网站计划回归测试；保留 `no-store`、`noindex`、`private`、`noai` 等站点保留策略硬门禁，不绕过第三方站点意愿。

### 验证边界

- ComfyArt 的公开 `_llms/zh.txt` 快照可在新进程中离线回读；17 个 `no-store`/`noindex` Markdown 页面仍不可捕获，不能冒充完整网站接入。
- 网站命题仍是 `website_self_report`、`direct_text_only`、`not_runtime_tested`，不代表产品安装、MCP 或运行时功能已通过测试。
- 本地 SourceLore_Data、CAS 正文、用户工作树和凭据不进入源码仓库或发行包。

## [0.1.0-beta.7] — 2026-12-24（当前 Latest 发行版）

### 变更

- 默认入口 `README.md` 改为简体中文，英文说明保留在 `README.en.md`，不再让英文页面成为仓库首页。
- 新增 `docs/assets/sourcelore-logo.svg`：以“来源方块 + 证据轨道 + 可回查路径”为视觉母题的 SourceLore 标志，并在中英文首页同时引用。
- 更新中文首页、中文安装与版本文档中的当前发行版本，修正此前仍显示旧版本号的问题。
- 保留现有知识库数据、第三方快照与本地配置在仓库外，不把用户数据放入源码或发行包。

## [0.1.0-beta.6] — 2026-12-24 (published prerelease)

- New public static website source in the official Skill. Website IDs and immutable SHA-256 snapshots are separate from repository IDs, commits and Git objects. Website assets live locally in their own tables and CAS namespace; existing repository assets are not rewritten.
- Bounded, explicit same-origin HTTPS document collection, robots and retention policy, page/byte/request budgets, structured partial results. No scripts, private origins, login, binary downloads or credential handling.
- Offline passage derivation and precise citations; packet-bound dry-run and idempotent semantic production, offline query/answer, version diff and integrity auditing. Website evidence is documentary only. External projection is denied.
- Updated Skill routing, installable workflow instructions and synthetic regression tests. No user knowledge, snapshots, actual target pages or secrets are included.

## [0.1.0-beta.5] — 2026-12-24 (published prerelease)

- The GitHub rate-limit preflight now uses the same process-scoped credential as metadata and blob requests. Denied or missing/malformed quota responses still stop the batch. `--no-token` explicitly suppresses environment credentials along the entire path; no rotation, quota override, or credential persistence.
- CJK and long path-derived blob identities now use a deterministic ASCII fallback bound to repository, full commit, exact path and Git OID. Existing valid legacy IDs remain unchanged; no history rewrite, corpus migration or data upload.
- Explicit `analyze --include-content` returns a non-zero status when the preflight blocks capture, any selected file is missing/denied, or reuse fails the CAS integrity check. Snapshot and successfully written paths remain queryable; status-only, plan and metadata-only requests are not failed by this new gate.
- Skill instructions describe authenticated collection, partial outcomes and offline evidence verification. This change does not release upstream data, widen permissions, or add GitLab support.
- Validation: all 127 test files selected by the release workflow passed in local isolated runs. The candidate Skill ZIP was verified, installed in a clean location and checked with the actual launcher; all 5 installed-CLI tests passed. No GitHub Actions result or live third-party traffic is implied.

## [0.1.0-beta.4] — 2026-12-24 (published prerelease)

### Fixed / 修复内容

- 固定提交检索：`derive --commit` 精确选择一个已登记的仓库版本；按 ID 查询语义命题时同时校验仓库、提交、资产类型和当前版本指针，避免串仓或误读历史版本。
- 长正文切分：不同片段使用不同 ID，保留原有最后一段的 ID；按 UTF-8 字节区间和物理行号定位。索引写入失败会回滚并向上报告，不再把少写报作成功。
- 离线正文：显式离线模式可复用本仓本提交已验证的 CAS，不为缺失正文发起网络请求；补上 `.mjs` 类型识别。符号解析仍需可用的可选解析器。
- 证据与问答：源码字面和配置字面命题最多标为部分支持，不冒充运行验证；问题相关检索不再无条件返回所有命题，纯文本结果与已解析图实体分开标注。
- 飞书本地预览：可按仓库和提交过滤；配置缺失与只读预览均不等于远端同步成功。没有因此调整复制或分发许可。
- 安装与打包：源码、独立 ZIP 安装器与 CLI 从同一个版本源取值；版本缺失时安装拒绝继续。独立包只纳入第一方运行时代码、列明的 Skill 文件及发行元数据，不包含本地知识资产。

**开发范围：** DeepSeek Bot 内嵌卡片和 Bot 可视化查询不再开发或验收；保留历史记录和已有 CLI `card` 格式。CLI 查询、Obsidian 导出和飞书投影不受影响。

**说明：** 这次更新的是程序。没有变更数据库 Schema，没有随版本迁移或发布历史知识；
旧索引不会仅因升级而自动重建。

**本地验证：** 按仓库 Release 工作流相同的文件选择，在无外网、无实际知识库的隔离环境运行 126 个测试文件，退出码均为 0（该工作流本来排除的 6 个文件不计入）；安装器专项 12 项通过。ZIP 的校验和、版本对应和 189 个文件条目的分发边界均已核对。这不是 GitHub Actions 运行结果。

下方记录的是较早的开发节点，文中“beta.3”是当时的版本。

### Earlier unreleased development notes

### EXT-FEISHU-03 distribution policy + local dashboard (development commit, not a released version)

This is an **unreleased development change**. It does not touch `RELEASE_VERSION`
(still `0.1.0-beta.3`), creates or moves no tag, and must not be presented as a
published version.

Motivation: the Feishu Base sidebar AI is tenant-quota metered (per token) and
cannot be pointed at another model, and the OpenAPI offers no way to create
dashboards or charts (`POST /bitable/v1/apps/{app}/dashboards` returns 404 for
both tenant and user tokens; no chart scope exists in the permission list).
Distribution decisions were also made one record at a time by hand in
EXT-FEISHU-02, which is neither reproducible nor auditable.

- Added `src/integrations/distribution_policy.py` (`distribution-policy/1`):
  a pure, deterministic, fail-closed classifier that maps `source_category` /
  `verification_status` / `support_level` to one of three tiers
  (`public`, `org_internal`, `deny`), decides whether the restricted body may
  travel, and derives follow-up tasks. Verified to reproduce the 33-allow /
  2-deny outcome of the manual grant exactly.
- Added `src/integrations/dashboard_render.py` and
  `tools/knowledge_dashboard.py`: a stdlib-only, self-contained HTML + inline
  SVG overview dashboard (KPIs, tier breakdown, authorization funnel, source
  category donut, knowledge kind, per-repo counts, evidence histogram, policy
  rules, reason breakdown, pending queue, deny-first proposition index) plus a
  machine-readable metrics JSON. No CDN, no JS, no Feishu AI quota.
- Added `tools/feishu_policy_migration.py`: creates the tier/reason fields on
  技术语义知识库, the counter/version fields on 同步与操作日志, and a
  `分发审计（deny 优先）` view; dry-run by default. Real API findings recorded:
  view sorting only accepts `PATCH` (`PUT` returns 404), and
  `adapter.list_records()` returns items without pagination tokens.
- Extended `feishu_sync.py` to apply the policy per proposition, to sync the
  generated 研究与维护任务 rows, and to write one audit row per operation per
  repository. Unknown fields are pruned against the live schema so a sync
  never fails just because the migration has not been applied yet.
- Extended `feishu_cli.py` with `feishu policy-preview` (offline),
  `feishu dashboard` (local render) and `feishu audit` (reconciles local
  policy expectations against live Feishu records and reports drift).
- Added `tests/integrations/test_distribution_policy.py` (22 tests) and
  `tests/integrations/test_dashboard_render.py` (19 tests). The dashboard
  tests assert the compliance invariant with sentinel strings: neither the
  proposition body nor evidence file paths may appear in the HTML or in the
  metrics JSON.
- Fixed a real defect caught by those tests: `DENY_SUPPORT_LEVEL` held uppercase
  enum values while comparison is lowercased, so an `UNSUPPORTED` proposition
  was classified `public` instead of `deny`.
- Recorded `progress/EXT-FEISHU-03-DISTRIBUTION-POLICY-AND-LOCAL-DASHBOARD.md`.

### P2-C graph-driven deep answer (development branch, not a released version)

This is an **unreleased development change** on branch `dev/p2c-deep-answer`,
based on the P2-B commit `fb56e18`. It does not change `RELEASE_VERSION` (still
`0.1.0-beta.3`), creates or moves no release tag, and must not be presented as a
published version.

- Fixed the P2-B graph consumption defect: source facts are now classified by
  real `rule_id` through a shared contract (`source_fact_contract.py`), Python
  AST import fields (`module_name` / `relative_level` / `imported_name`) are
  normalized to a specifier, and unknown rules are never disguised as symbols.
  Specifier-less from-imports no longer masquerade as declarations; `IMPORT`
  and `RE_EXPORT` edges are kept distinct.
- Replaced silent 200-row truncation with real bounded pagination
  (`ORDER BY asset_id` + `offset` + `has_more` probe). Sample A actually has
  553 source facts (218 symbols + 335 imports), not the old truncated 200;
  sample B has 236 (129 symbols + 43 imports + 64 exports).
- Added a read-only, deterministic graph query engine (`graph_query.py`):
  entity resolution with ambiguity, single-node queries, forward/reverse
  static dependencies, and bounded multi-hop paths with cycle detection,
  truncation state and honest `NO_PATH_FOUND`.
- Added `deep_answer.py`: deterministic, no-LLM, zero-network, zero-write
  unified retrieval that overlays graph results on the existing `answer()`
  contract. Query status distinguishes answered / not-located / ambiguous /
  unavailable / not-found from a bare `ok=true`.
- D3 supplement sources and relations are consumed with their identity kept
  distinct from the primary GitHub source; same-name nodes are never merged and
  content equivalence never expands authorization. AST declarations now reach
  project documents, and multi-candidate resolutions no longer blindly pick
  `verified[0]`.

### P2-B knowledge graph trust fixes (development branch, not a released version)

This is an **unreleased development change** on branch `dev/p2b-knowledge-graph`,
based on the P2-A commit `5777e75`. It does not change `RELEASE_VERSION` (still
`0.1.0-beta.3`), creates or moves no release tag, and must not be presented as a
published version.

- Fixed fixed-commit derivation mixing: all snapshot/blob/symbol/relation reads
  now go through one versioned-asset entry keyed by repository id + commit SHA;
  a missing pinned commit returns a missing state instead of falling back to a
  newer version, and unpinned reads use the single `current_view` pointer.
- Unified source-symbol reading: AST facts win per file; regex extraction is only
  a clearly labelled `LITERAL_FALLBACK`, never disguised as AST facts. Derive
  now reads source facts through the formal `source_knowledge.query_code()`
  entry with bounded pagination.
- The derived graph consumes P2-A static relations and only turns evidence-
  verified local resolutions into `RESOLVES_TO` edges; unresolved imports stay
  observation-only. Node/edge ids carry repository, commit, path and scope so
  same-name symbols never merge across versions or repos; `graph_digest` is
  deterministic. Coverage and limitations are recorded honestly.

### P2-A static module-relation ingest closure (development branch, not a released version)

This is an **unreleased development change** on branch `dev/p2a-static-relation`.
It does not change `RELEASE_VERSION` (still `0.1.0-beta.3`) and creates or moves
no release tag. It must not be presented as a published version.

- Added a shared static module-relation pipeline (`module_relation_pipeline.py`)
  used by GitHub online capture, local Git capture and offline backfill: verified
  bytes → existing parsers → import observations → same-commit tree → language
  resolver → evidence check → idempotent ingest. The online path previously
  parsed sources but never called `ingest_resolution()`, so relation queries
  always returned `NO_RELATIONS`; it is now connected and persists relations.
- Fixed relation evidence location: importer, config and target identities are
  strictly separated; a config blob no longer masquerades as the importing
  source blob, and an observation ID is no longer passed off as a persisted
  Fact ID. The online fixture confirms the importer blob OID is used correctly.
- Added an honest query status contract (`status` / `status_counts` / `attempts`);
  unresolved imports are recorded as B-layer `module_resolution_attempt` audit
  records, never authoritative A-layer facts. `NO_RELATIONS` no longer means
  "verified no dependency". D3 verified supplement sources can optionally be
  attached to relation queries (`include_supplements`) with their identities.
- Added offline incremental backfill (`cli.py backfill-relations <rid> --commit
  <sha>`): reuses already-captured bytes only, zero network, idempotent, A-layer
  unchanged. Sample A (arch-grower copy) yields 196 relations + 139 external;
  sample B (Preact copy) yields 33 relations + 2 config facts + 1 project fact;
  second runs write 0 assets with identical A-layer fingerprints.

### D3 cross-source knowledge binding (development commit, not a released version)

This is an **unreleased development change** on branch `dev/d3-source-binding`.
It does not change `RELEASE_VERSION` (still `0.1.0-beta.3`) and does not create
or move any release tag. It is recorded here only to keep the development
history explicit; it must not be presented as a published version.

- Strict source-provenance verification before binding: a numeric GitHub ID is
  trusted only when an authoritative A-layer `subject_record` with an explicit
  `resolved_repository` exists, the fixed commit and root tree match, and the
  GitHub root-level `blob_refs` are a hash-consistent subset of the local
  recursive blob map. Same commit + root tree alone is never treated as proof
  of identity (guards against forks / spoofed remotes).
- `repo_bindings` written only through the official `KnowledgeStore.bind_repo`
  interface (B-layer relation table); A-layer immutable assets are unchanged.
- `answer`, `query`, `inspect` now resolve verified local supplement sources
  from a GitHub ID alone: `answer` appends supplement blocks tagged with
  `source_repository_id`, `query` falls back to the verified supplement and
  tags `supplement_of`, all with zero network requests and no knowledge-base
  writes during reads.
- Historical ROOT_ONLY snapshots no longer display as COMPLETE: `inspect`
  derives `coverage_scope=ROOT_ONLY` from objective fields and keeps the old
  value only as `recorded_completeness_status` for audit.
- New standalone test fixture (`tests/trust/test_source_provenance_d3.py`)
  builds temporary databases and contains no author-machine path hardcoding.

Planned but not yet implemented: deeper repository content coverage beyond
ROOT_ONLY, full call-graph analysis, native card UI, first-party model/model
provider integration.

## [0.1.0-beta.3] - 2026-11-24

Focused repair of the online GitHub capture pipeline, plus release-compliance
fixes. The `v0.1.0-beta.1` and `v0.1.0-beta.2` tags and releases are untouched.

### Fixed
- (D1) The formal `analyze` entry point now reuses the recursive `TreeCollector`
  (`recursive=True`) instead of issuing a single non-recursive `client.tree()`
  call. Nested directory entries are persisted in the snapshot and the real
  coverage is reported via `coverage.scope`. A truncated or depth-limited walk
  is marked `PARTIAL`/`ROOT_ONLY`, never `COMPLETE`. Cache hits are derived
  from real recursive coverage, so a historical root-only snapshot is no
  longer mistaken for a complete tree.
- (D2) `content_capture.capture` no longer overwrites the caller's
  `GitHubRequestBudget` with an internal dict. Internal byte-batch accounting
  uses a separate `byte_budget`; the external budget keeps `can_spend` /
  `consume`. This removes the `AttributeError: 'dict' object has no attribute
  'can_spend'` failure on online `--include-content` captures.
- (D4) An explicit `--commit` is now a hard contract: the resolved commit is
  checked against it and a mismatch aborts with `COMMIT_MISMATCH` before any
  tree/blob request. Ref resolution uses the fixed commit, not the branch ref.
- (D5) Identity, commit, tree and content capture now share one
  `GitHubRequestBudget` under a single `max_requests` hard cap. Tree queries
  are charged to the same budget; `request_budget` and `network_requests` are
  reported in analyze output. The first identity request is allowed without
  authoritative rate-limit headers while still respecting the local cap.
- (D3) Added non-destructive cross-source binding via content-address anchors
  (`commit_sha` + `root_tree_sha`) in `src/trust/source_binding.py`. Two
  independent snapshots of the same content (GitHub skeleton and local Git
  mirror) can be related with an evidence-backed `repo_bindings` entry;
  repository identities are never merged and A-layer assets are never changed.
  Verified on an isolated database copy.
- (D7) Raw stdout/stderr of `inspect local:` was captured byte-for-byte:
  valid UTF-8, no stray logs/ANSI, standard `json.loads()` succeeds. The
  earlier parse failure was host tool-output truncation, not a program defect;
  no output-layer change was made.
- Release ZIP now bundles `LICENSE` (MIT) and `THIRD_PARTY_NOTICES.md`.
- Release workflow marks beta/rc/alpha tags as Pre-release automatically.
- Standalone installer, doctor and CLI report version `0.1.0-beta.3`; marker
  points to the final install directory and the knowledge data root is
  isolated.

## [0.1.0-beta.2] - 2026-11-24

Fix release installation defects found after the first public beta. The
`v0.1.0-beta.1` tag and release are left untouched.

### Fixed
- The standalone release ZIP now embeds its own installer (`install.py`) and
  records that installer's SHA-256 in the embedded `RELEASE_INFO.json`. A user
  who only downloads ZIP artifacts can bootstrap SourceLore without cloning
  the source repository: extract the ZIP and run `python3 install.py install`
  from the extracted directory (no `--source` or `--zip` needed). This fixes
  the gap where docs told ZIP-only users to run `tools/install.py`, a file
  that was not inside the ZIP.
- `doctor` now has an explicit status contract (`ok`, `not_installed`,
  `unowned`, `incomplete`, `launcher_failed`, `version_mismatch`). Damaged or
  missing installs report `ok=false` / `healthy=false` and exit code 1; they
  can no longer be reported healthy. An uninitialized or empty knowledge
  data root (`data_root_status=not_created`/`empty`) is reported separately
  and never counts as a Skill install failure. `--expect-version` pins the
  expected launcher version.
- Added an offline acceptance test file (`tests/release_installer/`) covering
  ZIP self-bootstrap, deletion of the ZIP and extraction directory, all six
  `doctor` states, data-root isolation, and update/uninstall/reinstall; wired
  into both CI and the release workflow.

## [0.1.0-beta.1] - 2026-11-24

First public beta. Core read-only knowledge-base pipeline is functional;
several coverage and distribution limits remain (see SECURITY.md, ROADMAP.md).

### Added
- Unified version source (`src/skill_interface/version.py`); CLI `--version`
  and `status` report the semantic version consistently.
- MIT `LICENSE` for SourceLore first-party code. The runtime
  `distribution_allowed=false` gate for captured third-party knowledge output
  is a separate policy and is unchanged.
- Official installer `tools/install.py` with `install`, `doctor`, `update`,
  `uninstall` and `doctor --json` subcommands, supporting both Git-checkout
  and standalone ZIP installs, with safe update/rollback that preserves the
  user's knowledge-base data root.
- Release packaging script `tools/build_release.py` producing a self-contained
  Skill ZIP plus a SHA-256 manifest.
- Minimal least-privilege GitHub Actions CI (`ci.yml`) and a release workflow
  (`release.yml`) that builds and verifies artifacts before publishing.
- Bilingual CONTRIBUTING, VERSIONING, UPGRADING and public-release documents.

### Changed
- `paths.py` no longer hardcodes the internal codename as the version;
  `SKILL_VERSION` is now a compatibility alias of `RELEASE_VERSION`.
- README files explain the open-source license boundary between first-party
  code and captured third-party knowledge data.

### Fixed
- None in this beta beyond the version-source consolidation.

### Known limitations
- Repository capture is often `ROOT_ONLY`; absence of a path is not proof of
  non-existence.
- AST/source-structure analysis requires optional tree-sitter grammars;
  Python `ast` works without them.
- First-party LLM/model inference is not part of SourceLore; `answer` assembles
  evidence-backed local knowledge only.
- OpenBot / DSH / Hermes Skill discovery is host-dependent and verified only
  on the hosts documented in INSTALLATION.md.

[Unreleased]: https://github.com/MilchstraBe-Endless10/SourceLore/compare/v0.1.0-beta.26...HEAD
[0.1.0-beta.26]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.26
[0.1.0-beta.25]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.25
[0.1.0-beta.24]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.24
[0.1.0-beta.23]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.23
[0.1.0-beta.22]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.22
[0.1.0-beta.21]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.21
[0.1.0-beta.20]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.20
[0.1.0-beta.19]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.19
[0.1.0-beta.18]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.18
[0.1.0-beta.17]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.17
[0.1.0-beta.16]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.16
[0.1.0-beta.15]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.15
[0.1.0-beta.14]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.14
[0.1.0-beta.13]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.13
[0.1.0-beta.12]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.12
[0.1.0-beta.11]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.11
[0.1.0-beta.10]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.10
[0.1.0-beta.9]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.9
[0.1.0-beta.8]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.8
[0.1.0-beta.7]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.7
[0.1.0-beta.6]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.6
[0.1.0-beta.5]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.5
[0.1.0-beta.4]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.4
[0.1.0-beta.3]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.3
[0.1.0-beta.2]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.2
[0.1.0-beta.1]: https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.1
