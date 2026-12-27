# SourceLore 版本台账与变更追踪

> 本文件是 SourceLore 的**中文版本事实台账**。每个子代理在修改、验收、发布或回答版本问题前，必须先读取本文件、[版本管理](VERSIONING.md)、[版本发布闭环](RELEASE-PROCESS.md) 和 [CHANGELOG](../../CHANGELOG.md)。
>
> 本台账只记录 GitHub 上已经存在并可回读的版本、提交、Release 和资产。未合并分支、未发布构建、仅本地知识库数据，不得写成已发布版本。

## 1. 当前总览

| 版本 | Tag 指向的 main 提交 | Release 状态 | ZIP | 发布日期（UTC） |
|---|---|---|---:|---|
| [v0.1.0-beta.1](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.1) | [7b756807](https://github.com/MilchstraBe-Endless10/SourceLore/commit/7b756807ffc0ac2288ca0b04e7b8a641b7734967) | prerelease | 452,853 B | 2026-11-24 |
| [v0.1.0-beta.2](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.2) | [00247148](https://github.com/MilchstraBe-Endless10/SourceLore/commit/00247148575a2c67466ab47a9e7274334e78ac85) | 正式 Release / 曾为 Latest | 458,367 B | 2026-11-24 |
| [v0.1.0-beta.3](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.3) | [e9d8425a](https://github.com/MilchstraBe-Endless10/SourceLore/commit/e9d8425a1a17d09daf39bfc80275e25e42d8b4ec) | prerelease | 467,672 B | 2026-11-24 |
| [v0.1.0-beta.4](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.4) | [26a72055](https://github.com/MilchstraBe-Endless10/SourceLore/commit/26a72055e1c17334a40e35825fbd3f986c53373d) | prerelease | 583,289 B | 2026-12-24 |
| [v0.1.0-beta.5](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.5) | [43431841](https://github.com/MilchstraBe-Endless10/SourceLore/commit/434318410012f0ec9e62d9ba73023d9d3945cea2) | prerelease | 584,968 B | 2026-12-24 |
| [v0.1.0-beta.6](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.6) | [3dbc6184](https://github.com/MilchstraBe-Endless10/SourceLore/commit/3dbc618496e18b3ec442787147a6a6a7157c7e64) | prerelease | 603,400 B | 2026-12-24 |
| [v0.1.0-beta.7](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.7) | [1ea3848a](https://github.com/MilchstraBe-Endless10/SourceLore/commit/1ea3848a8381c3939d146ea46f41249fe0d2c3b4) | **正式 Latest** | 603,401 B | 2026-12-24 |
| [v0.1.0-beta.8](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.8) | [aeb7f653](https://github.com/MilchstraBe-Endless10/SourceLore/commit/aeb7f653b01543f0d39a54f3a8b33425ff4fd1de) | prerelease | 606,330 B | 2026-12-24 |
| [v0.1.0-beta.9](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.9) | [dc04e383](https://github.com/MilchstraBe-Endless10/SourceLore/commit/dc04e38378591b71955224017c902c6395be179d) | prerelease | 606,721 B | 2026-12-24 |
| [v0.1.0-beta.10](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.10) | [26f2ea47](https://github.com/MilchstraBe-Endless10/SourceLore/commit/26f2ea475147588bd30b70f80867a9ca84d52bdd) | prerelease | 606,922 B | 2026-12-24 |
| [v0.1.0-beta.11](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.11) | [4a70acb2](https://github.com/MilchstraBe-Endless10/SourceLore/commit/4a70acb24bdbda41f7c2be78c9f7351039b66551) | prerelease | 607,111 B | 2026-12-24 |
| [v0.1.0-beta.12](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.12) | [6545cb2f](https://github.com/MilchstraBe-Endless10/SourceLore/commit/6545cb2f68fa5368211cfefb3bfdbbc8da303707) | prerelease | 607,970 B | 2026-12-24 |
| [v0.1.0-beta.13](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.13) | [484589d3](https://github.com/MilchstraBe-Endless10/SourceLore/commit/484589d3b5c3fb409c7e0c67cb63a0755de46ffe) | prerelease | 608,367 B | 2026-12-24 |
| [v0.1.0-beta.14](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.14) | [83b989e9](https://github.com/MilchstraBe-Endless10/SourceLore/commit/83b989e9c192b4262a3779828ce85161ddfd2682) | prerelease | 610,784 B | 2026-12-24 |
| [v0.1.0-beta.15](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.15) | [fb4c8cfc](https://github.com/MilchstraBe-Endless10/SourceLore/commit/fb4c8cfcd42a9a322b7aae631408dc6db0ca1803) | **正式 Latest** | 610,782 B | 2026-12-24 |
| [v0.1.0-beta.16](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.16) | [64dc1ae5](https://github.com/MilchstraBe-Endless10/SourceLore/commit/64dc1ae54c6a1c3cf037e3abe656e19980be8349) | prerelease | 611,910 B | 2026-12-24 |
| [v0.1.0-beta.17](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.17) | [5ce9d41c](https://github.com/MilchstraBe-Endless10/SourceLore/commit/5ce9d41c800e08843c693f53ef2a493c7c08afd5) | prerelease | 612,584 B | 2026-12-24 |
| [v0.1.0-beta.18](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.18) | [4111e8ea](https://github.com/MilchstraBe-Endless10/SourceLore/commit/4111e8ea2838a417c1e796ba9777bce9836adf08) | prerelease | 619,853 B | 2026-12-24 |
| [v0.1.0-beta.19](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.19) | [7c53519a](https://github.com/MilchstraBe-Endless10/SourceLore/commit/7c53519a912021f0e72aa1a4a268600b31e7e2d9) | prerelease | 620,315 B | 2026-12-24 |
| [v0.1.0-beta.20](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.20) | [41f98d2c](https://github.com/MilchstraBe-Endless10/SourceLore/commit/41f98d2cbe4bcb942d3287d3d2259c6fdc963f64) | prerelease | 620,626 B | 2026-12-24 |
| [v0.1.0-beta.21](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.21) | [6af720bc](https://github.com/MilchstraBe-Endless10/SourceLore/commit/6af720bcd50bfe3c6567e61b9f949d56bb7235e6) | prerelease | 620,742 B | 2026-12-24 |
| [v0.1.0-beta.22](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.22) | [3208fdb2](https://github.com/MilchstraBe-Endless10/SourceLore/commit/3208fdb2f35b06b2b7c638d1b3b6e78607ff75ff) | prerelease | 620,855 B | 2026-12-25 |
| [v0.1.0-beta.23](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.23) | [a9e7ed86](https://github.com/MilchstraBe-Endless10/SourceLore/commit/a9e7ed8665e4c444db5f6ca402467b41f7f53c46) | prerelease | 621,980 B | 2026-12-25 |
| [v0.1.0-beta.24](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.24) | [ac5b65b8](https://github.com/MilchstraBe-Endless10/SourceLore/commit/ac5b65b825969c4129fe4bef07b5fbccc76bae58) | prerelease | 632,172 B | 2026-12-25 |
| [v0.1.0-beta.25](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.25) | [ce9c0098](https://github.com/MilchstraBe-Endless10/SourceLore/commit/ce9c00980ccd176535edc4a3fae67cd505b67845) | prerelease | 655,270 B | 2026-12-26 |
| [v0.1.0-beta.26](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.26) | [50cfdcf1](https://github.com/MilchstraBe-Endless10/SourceLore/commit/50cfdcf1c90e37af63fe53563649f6af35e4f32c) | prerelease | 658,501 B | 2026-12-27 |

## 新仓库接入强制门禁（当前源码规则）

门禁版本选择：默认 `--required-version 0.1.0-beta.17`；需要 beta18 tree-budget 修复的任务必须显式 `--required-version 0.1.0-beta.18`。beta19 提供显式版本选择门禁。版本不匹配时停止，不自动回退。

每个新仓库在正式 intake 前必须执行 `tools/intake_preflight.py` 并读取 `skill/sourcelore/references/intake-preflight.md`。门禁校验已验证的 beta17 clean install、官方 ZIP/`doctor`、固定 `repository_id + commit_sha`、干净工作树和全新的 `SOURCELORE_DATA_ROOT`；旧 `kb.db`、dirty/behind 工作树、旧 Beta 回退及跨库语义复用都会被拒绝。门禁通过后才允许正式 `analyze → capture → derive → semantic → query/answer/audit`。beta17、beta18、beta19 的发布状态已由 GitHub Tag/Release 回读确认；后续版本仍必须在 Tag/Release 完成后回写本台账。

当前网站接入（ComfyArt）的覆盖率、阻塞原因和授权状态，见[网站覆盖率/阻塞/授权日志](WEBSITE-COVERAGE-LOG.md)。当前是 `selected_pages_only` / 部分可用，不是完整官网覆盖。

所有 Release 均为 `draft=false`，并包含 `RELEASE_INFO.json`、`SHA256SUMS.txt` 和对应 Skill ZIP。当前 GitHub `/releases/latest` 指向用户授权的 beta15；beta16–beta20 均为预发布版，不抢占 Latest。

### v0.1.0-beta.10：GitHub 传输不完整读取修复（已发布预发布版）

- 修复 `http.client.IncompleteRead` 的有限重试分类和离线回归测试；不改变 GitHub 请求预算、限流门禁、固定 Commit 或授权策略。
- main/Tag 解引用提交：`26f2ea475147588bd30b70f80867a9ca84d52bdd`。
- CI、Release、远程验收均通过；Release 为 `draft=false`、`prerelease=true`。
- ZIP：606,922 B；SHA-256：`73d37c91756bb6ea7d84e2e36749767f7aead0b5eb0f508aa88137cdc147abdb`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.10

### v0.1.0-beta.11：公开网站 chunked transport 修复（已发布预发布版）

- 修复公开网站 chunked 文档响应在 `Connection: close` 下被截断的问题；保留 retention/no-store/noindex/robots 门禁。
- main/Tag 解引用提交：`4a70acb24bdbda41f7c2be78c9f7351039b66551`。
- CI、Release、远程验收均通过；Release 为 `draft=false`、`prerelease=true`。
- ZIP：607,111 B；SHA-256：`b4b511cdec5b14a14bb4e6a82924fef95cc061e13872ee6fc6a868f9f0c0ca3c`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.11

### v0.1.0-beta.12：GitHub urllib/curl HTTP2 fallback（已发布预发布版）

- 在同一 `api.github.com` 请求上增加受限 `curl --http2 --compressed` fallback，沿用 token、请求预算、限流门禁和响应校验；不下载整仓库。
- main/Tag 解引用提交：`6545cb2f68fa5368211cfefb3bfdbbc8da303707`。
- CI、Release、远程验收均通过；Release 为 `draft=false`、`prerelease=true`。
- ZIP：607,970 B；SHA-256：`3839a9db07d95371c686c118177e14c7db0321d429a44278c08229cf11cb9e9b`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.12

### v0.1.0-beta.13：递归 GitHub 树覆盖判定修复（已发布预发布版）

- 修复递归 Trees API 的完整路径在覆盖视图中被误判为 `ROOT_ONLY`；新增 590 条目回归测试，真正根层快照仍保持 `ROOT_ONLY`。
- main/Tag 解引用提交：`484589d3b5c3fb409c7e0c67cb63a0755de46ffe`。
- PR #23，CI `51567817215`；Release workflow `51568223277`；CI/Release/远程验收全通过。
- Release 为 `draft=false`、`prerelease=true`；ZIP：608,367 B；SHA-256：`bb97bd22e638996b1afc2ed382bfaafb88120b40718eb76501bc07806e03d05b`。
- 安装器隔离验证：`--version=0.1.0-beta.13`、`doctor ok=true/healthy=true`；Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.13
- ComfyArt 复验（repo `1417980343` @ `405be7cef79921e84d852fe871d7a2c9267dbdf4`）：tree COMPLETE/590 entries，17/17 MDX、116/116 sections、7 semantic propositions；fresh `answer` network=0/writes=0。

### v0.1.0-beta.14：发布后台账同步（已发布预发布版）

- 同步 beta10-beta13 的实际 CI、main、Tag、Release、ZIP/SHA256/RELEASE_INFO/安装器证据。
- 记录 ComfyArt GitHub 固定 Commit 接入和官网 selected_pages_only 快照；不上传 SourceLore_Data、CAS、第三方正文、凭据或用户工作树。
- PR #24 已通过 CI `51569361339`，合并 main：`83b989e9c192b4262a3779828ce85161ddfd2682`。
- Tag/Release workflow `51569765724` 已成功；Release `draft=false`、`prerelease=true`。
- ZIP：610,784 B；SHA-256：`51b0a7a5b9f4fe4c34efff6c414cae457a2b7baddd3e10742fbce948eb6b90b5`；`SHA256SUMS.txt`、`RELEASE_INFO.json`、隔离安装器 `doctor ok=true/healthy=true` 已回读。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.14
- beta14 ZIP 已包含 `references/sync-and-refresh.md`；GitHub Latest 已切换为 beta15（beta15 按用户授权设为非预发布）；beta14 仍为 prerelease。

### v0.1.0-beta.15：ComfyArt 网站 snapshot 台账纠偏并切换 Latest（已发布 Latest）

- 区分历史 `web-e317.../ws-06903...`（`/_llms/zh.txt`，5 claims）与最新 `web-cca2.../ws-ce019...`（`/_llms/zh.md`，3 claims）；两者均保留，不混算。
- 明确最新网站 snapshot 为 1 页/2526 bytes/6 sections/3 claims，覆盖 `SELECTED_PAGES_ONLY`；17 个 no-store/noindex 正文页仍 blocked。
- 修正 `WEBSITE-INTAKE-LEDGER.md` 与 `WEBSITE-COVERAGE-LOG.md` 的历史 stale 表述；不上传网站正文、CAS 或 SourceLore_Data。
- PR #26/27 已合并；CI、Tag、Release、资产、安装器和远程回读均已通过。Release `draft=false`、`prerelease=false`，`/releases/latest` 已指向 beta15。

### v0.1.0-beta.16：依赖问答路由修复（已发布预发布版）

- 修复通用依赖/技术栈问句错误进入图实体查询并返回 `ENTITY_NOT_LOCATED` 的路由；有证据的命题改为 `ANSWERED_TEXT_ONLY`，保留未定位具体图实体的边界。
- 对安装/运行环境问题增加受限的 `install_configuration` 文本证据兜底；未解析文件/符号不获得项目级兜底。
- PR #32 已通过 CI run `51595750308`，squash 合并 main：`64dc1ae54c6a1c3cf037e3abe656e19980be8349`。
- Release workflow `51596176229` 成功；Release `draft=false`、`prerelease=true`，beta15 继续 Latest。
- ZIP：611,910 B；SHA-256：`b0d8f7e446f1a103a6de23a09b18666a6207a152dbb4828b7fdaeaafa7405bf6`；`SHA256SUMS.txt`、`RELEASE_INFO.json`、隔离安装和 `doctor ok=true/healthy=true` 已回读。
- 远程 `release_acceptance.py remote`：`ok=true`、`latest=false`、`prerelease=true`；默认 `/releases/latest` 仍为 beta15。
- 不修改、不上传 SourceLore_Data、kb.db、CAS、第三方正文、命题或本地凭据。

### v0.1.0-beta.20：通用架构问句图实体路由修复（已发布预发布版）

- 修复通用架构问句把 `Host`、`Client`、`Plugin` 等普通术语误当作源码图实体，导致有文字证据的回答错误返回 `ENTITY_AMBIGUOUS`。
- 只有符号、正向/反向依赖和多跳路径问句进入图实体解析；未知文件/歧义端点仍保持原安全门禁。
- 回归测试覆盖重复 `Client` 路径；OpenBot 固定提交真实离线问答现返回 `ANSWERED_TEXT_ONLY`，网络/写入仍为 0。
- PR #42 已通过 CI `51622568010`（合并后 main CI `51622880457`），squash 合并 main：`41f98d2cbe4bcb942d3287d3d2259c6fdc963f64`。
- Release workflow `51622977652` 成功；Release `draft=false`、`prerelease=true`；ZIP 620,626 B，SHA-256 `e9e296502e09f82844495a94435bd6e124657585df7cca329c407362a8c3b54b`；`SHA256SUMS.txt`、`RELEASE_INFO.json`、隔离安装器和远程验收均通过。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.20；GitHub Latest 仍为 beta15。
- 本版本不修改、不上传 SourceLore_Data、CAS、第三方正文、凭据或用户工作树。

### v0.1.0-beta.21：preflight 白名单修复（已发布预发布版）

- 修复 beta20 preflight whitelist 遗漏，增加显式 beta20/beta21 版本选择和独立 SHA/doctor/RELEASE_INFO 校验。
- main/Tag 提交：`6af720bcd50bfe3c6567e61b9f949d56bb7235e6`；ZIP 620,742 B，SHA-256 `05e843f86e55110cac73b598bf5a326f6f26f89e173dbbcf73ec98ef702c34c4`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.21；GitHub Latest 仍为 beta15。

### v0.1.0-beta.22：正文采集预算传递修复（已发布预发布版）

- 修复正式 CLI 在 `analyze --include-content --max-requests N` 路径中没有把 `N` 传给正文采集器的问题。
- main/Tag 提交：`3208fdb2f35b06b2b7c638d1b3b6e78607ff75ff`；ZIP 620,855 B，SHA-256 `c121a05bc6537bae52f6ff580a845c761967f319b85be50e25abdbbd6671eb8e`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.22；GitHub Latest 仍为 beta15。

### v0.1.0-beta.23：离线查询真正只读修复（已发布预发布版）

- 修复普通 `query --type claims` 写入 `last_operation.json` 的问题；只读连接不创建 WAL/shm 旁车文件，并增加文件 SHA-256/长度/mtime 回归测试。
- main/Tag 提交：`a9e7ed8665e4c444db5f6ca402467b41f7f53c46`；ZIP 621,980 B，SHA-256 `89cc40c2a18d5fdd4ce2db6a9b8aee3fb40d3ca50e5915f842a5e5beffffd298`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.23；GitHub Latest 仍为 beta15。

### v0.1.0-beta.24：Skill 引用完整性修复（已发布预发布版）

- 补齐 `references/release-and-finalization.md` 与 `references/product-acceptance.md` 的仓库/打包清单分发，并新增防回归测试。
- main/Tag 提交：`ac5b65b825969c4129fe4bef07b5fbccc76bae58`；ZIP 632,172 B，SHA-256 `b4c867749e7e9f06a0f0bced666e5cba3c44bf6acb5e57f1d9edf599a01d153f`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.24；GitHub Latest 仍为 beta15。

### v0.1.0-beta.25：GrayJay canonical 接入、网页正文派生与发布脚本执行位修复（已发布预发布版）

- 新增 GitLab canonical 接入闭环；修复官网正文派生与中文→英文检索扩词；修复发布包与安装态脚本执行位。
- main/Tag 提交：`ce9c00980ccd176535edc4a3fae67cd505b67845`；ZIP 655,270 B，SHA-256 `2c24ac251b2d79f4f5f12c2a305576e8bc0c11371fc4f13572460f5c59b08127`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.25；GitHub Latest 仍为 beta15。

### v0.1.0-beta.26：Termix 大文件解析/内容抽取、claim payload 绑定与内容预算修复（已发布预发布版）

- 修复 `public/pdf.worker.min.js` 等超大源码文件 `SOURCE_INCOMPLETE`：`MAX_NODES` 默认提高到 1,000,000，支持 `SOURCELORE_MAX_NODES`；实测 619,515 nodes / max_depth 39，`PARSE_COMPLETE`、0 error。
- 修复 256 KiB 以上文本/JSON/JS 文件内容抽取：`extract_captured(..., budget=...)`、CLI `--max-blob-bytes` / `--max-batch-bytes`、内容预算环境变量覆盖；Termix 11 个文本大文件产出 11 条 `content_observation`，7 个二进制按 `BINARY_CONTENT` 跳过。
- 新写入 `claim_verification` payload 绑定 `repository_id`；历史 21 个 payload 按 legacy fallback 单独计数；`find_content_asset` SQL 快速定位；`content_facts` 改为 written+reused。
- PR #51 已通过 CI：`pull_request` run `52110137069` success、`push` run `52110112702` success；合并 main：`50cfdcf1c90e37af63fe53563649f6af35e4f32c`。
- Release workflow `52110479814` success；Release `draft=false`、`prerelease=true`，GitHub Latest 仍为 beta15。
- ZIP：658,501 B；SHA-256 `21630b3a1c65e96c179deb85384d2702392ae2123917a69acec3d7fd96c30e45`；`SHA256SUMS.txt`、`RELEASE_INFO.json`、远程验收 `ok=true` 已回读。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.26
- 本版本不修改、不上传 SourceLore_Data、CAS、第三方正文、凭据或用户工作树。

### v0.1.0-beta.19：preflight 显式版本选择（已发布预发布版）

- main/Tag 提交：`7c53519a912021f0e72aa1a4a268600b31e7e2d9`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.19；ZIP 620,315 B，SHA-256 `20ff6477e10c1ccadc8b3fef88dddd907a1804e6710359b4bb0697258eb5bacc`。
- `--required-version` 明确选择 beta18/beta17，禁止版本自动回退。

### v0.1.0-beta.18：大树响应预算与新库前置门禁（已发布预发布版）

- main/Tag 提交：`4111e8ea2838a417c1e796ba9777bce9836adf08`。
- Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.18；ZIP 619,853 B，SHA-256 `7650703bc4a4029012e96bbd0fd36308014b297ae5e46e4cdb080643b4ef9509`。
- 独立提高 tree fetch 上限并强制 clean install、fresh DATA_ROOT、固定 repository/commit 绑定。

### v0.1.0-beta.17：递归树快照与当前快照选择修复（已发布预发布版）

- 将树条目默认上限提升到 20,000；修正恰好达到上限的完整树误判，并保留真实超限的 PARTIAL 门禁。
- content capture 与静态关系提取优先 current_view 最新快照，避免同一 Commit 误选历史 2,000-entry PARTIAL。
- PR #37 已通过 CI run `51600540171`，合并 main：`5ce9d41c800e08843c693f53ef2a493c7c08afd5`。
- Release workflow `51600913034` 成功；Release `draft=false`、`prerelease=true`，beta15 继续 Latest。
- ZIP：612,584 B；SHA-256：`3ccf3b9043ee8e2fd65383f7b2c5ef353d53d0059d6ec67dd767259b66cce683`；`SHA256SUMS.txt`、`RELEASE_INFO.json`、隔离安装和 `doctor ok=true/healthy=true` 已回读。
- 远程 `release_acceptance.py remote`：`ok=true`、`latest=false`、`prerelease=true`。
- 不修改、不上传 SourceLore_Data、kb.db、CAS、第三方正文、命题或本地凭据。

## 2. 每个版本做了什么

### v0.1.0-beta.1：首个公开 Beta

**目标与功能**

- 建立固定 Commit 的只读 GitHub 知识采集、Fact / Claim / Verification / Evidence 链路。
- 提供 Skill + CLI，查询和问答只组装本地证据，不执行第三方仓库代码、不做模型推断。
- 建立统一版本源 `src/skill_interface/version.py`、MIT 第一方许可证、官方安装器和自包含发行 ZIP。
- 加入 `tools/install.py`（install/doctor/update/uninstall）、`tools/build_release.py)、最小权限 CI 和 Release workflow。
- 提供中英文 CONTRIBUTING、VERSIONING、UPGRADING 和公开发布文档。

**优化与修复**

- 移除内部代号对外充当版本号的问题，`SKILL_VERSION` 改为 `RELEASE_VERSION` 的兼容别名。
- 首版已知限制：采集覆盖经常是 ROOT_ONLY；tree-sitter 为可选依赖；没有运行时分析或调用图；第三方知识输出保持 `distribution_allowed=false)。

**直接可回查**

- Tag commit：[7b756807](https://github.com/MilchstraBe-Endless10/SourceLore/commit/7b756807ffc0ac2288ca0b04e7b8a641b7734967)
- Release：[v0.1.0-beta.1](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.1)
- 日志：[CHANGELOG beta.1](../../CHANGELOG.md#010-beta1---2026-11-24)

### v0.1.0-beta.2：独立安装与健康检查修复

**修复**

- ZIP 内嵌自己的 `install.py` 和安装器 SHA-256，ZIP-only 用户无需回到源码仓库即可安装。
- `doctor` 增加明确状态：`ok`、`not_installed`、`unowned`、`incomplete`、`launcher_failed`、`version_mismatch`。
- 损坏/缺失安装返回 `ok=false`、`healthy=false` 和退出码 1；空知识库数据根与 Skill 安装失败分开报告。
- 增加 `--expect-version`，把期望版本绑定到健康检查。
- 增加离线发行验收测试，覆盖 ZIP 自举、删除 ZIP/解压目录、六种 doctor 状态、数据根隔离、更新/卸载/重装，并接入 CI 与 Release workflow。

**直接可回查**

- Tag commit：[00247148](https://github.com/MilchstraBe-Endless10/SourceLore/commit/00247148575a2c67466ab47a9e7274334e78ac85)
- Release：[v0.1.0-beta.2](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.2)
- 日志：[CHANGELOG beta.2](../../CHANGELOG.md#010-beta2---2026-11-24)

### v0.1.0-beta.3：GitHub 采集与发行合规修复

**优化与修复**

- `analyze` 使用递归 TreeCollector，报告真实 coverage；截断/深度限制标为 PARTIAL/ROOT_ONLY，不再冒充 COMPLETE。
- 修复在线 `--include-content` 的 GitHubRequestBudget 类型覆盖错误。
- 显式 `--commit` 成为硬契约，提交不匹配时在请求 tree/blob 前返回 `COMMIT_MISMATCH`。
- 身份、Commit、Tree 和内容采集共享同一 `max_requests` 预算并报告预算消耗。
- 增加非破坏性的跨来源绑定、原始 stdout/stderr 可解析保证。
- Release ZIP 增加 LICENSE 和 THIRD_PARTY_NOTICES.md；Release workflow 自动将 beta/rc/alpha 标记为预发布。
- 安装器、doctor 和 CLI 统一报告 beta.3，marker 指向最终安装目录，知识数据根隔离。

**直接可回查**

- Tag commit：[e9d8425a](https://github.com/MilchstraBe-Endless10/SourceLore/commit/e9d8425a1a17d09daf39bfc80275e25e42d8b4ec)
- Release：[v0.1.0-beta.3](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.3)
- 日志：[CHANGELOG beta.3](../../CHANGELOG.md#010-beta3---2026-11-24)

### v0.1.0-beta.4：固定提交、证据边界与发行打包

**优化与修复**

- `derive --commit` 和语义命题查询同时校验仓库、提交、资产类型及当前指针，避免串仓和误读历史。
- 长正文切分改为不同片段 ID，按 UTF-8 字节区间和物理行号定位；索引失败回滚并报告。
- 离线模式复用已验证 CAS，缺失正文不发网络请求；增加 `.mjs` 类型识别。
- 源码/配置字面命题最多是部分支持，不冒充运行验证；检索结果区分纯文本与图实体。
- 飞书本地预览按仓库/提交过滤，配置缺失或只读预览不冒充同步成功。
- 源码、独立 ZIP 和 CLI 从同一版本源取值；独立包不含本地知识资产。
- 明确 DeepSeek Bot 内嵌卡片和 Bot 可视化查询退出当前开发/验收范围，只保留历史记录和 CLI `card)。

**直接可回查**

- Tag commit：[26a72055](https://github.com/MilchstraBe-Endless10/SourceLore/commit/26a72055e1c17334a40e35825fbd3f986c53373d)
- Release：[v0.1.0-beta.4](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.4)
- 日志：[CHANGELOG beta.4](../../CHANGELOG.md#010-beta4---2026-12-23)

### v0.1.0-beta.5：认证采集与内容完整性

**优化与修复**

- GitHub 限流预检、metadata 和 blob 请求统一使用同一进程凭据；拒绝/缺失/格式错误的 quota 仍阻断批次；`--no-token` 全路径生效，不轮换账号、不越过限流。
- 中文和超长路径的 Blob 身份使用绑定 repository、完整 commit、精确 path、Git OID 的确定性 ASCII fallback；旧合法 ID 不改写。
- 显式 `analyze --include-content` 在预检阻断、文件缺失/拒绝或 CAS 完整性失败时返回非零状态，并报告成功路径和缺失路径。
- Skill 文档补充认证采集、部分结果和离线证据验证；不上传上游数据、不放宽权限、不增加 GitLab 支持。

**关键改动位置**

- `src/collector/acceptance_execution_coordinator.py`
- `src/skill_interface/analyze.py`
- `src/skill_interface/cli.py`
- `src/skill_interface/content_capture.py`
- `src/storage/content_ingest_coordinator.py`
- `src/skill_interface/version.py)
- `tests/p6f_capture/test_verified_capture_contract.py`
- `skill/sourcelore/SKILL.md`

**直接可回查**

- Tag commit：[43431841](https://github.com/MilchstraBe-Endless10/SourceLore/commit/434318410012f0ec9e62d9ba73023d9d3945cea2)
- Release：[v0.1.0-beta.5](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.5)
- 日志：[CHANGELOG beta.5](../../CHANGELOG.md#010-beta5---2026-12-24)

### v0.1.0-beta.6：网站知识接入工作流

**新增**

- 官方 Skill 增加公开静态 HTTPS 文档网站来源。
- 网站使用独立 site ID 和不可变 SHA-256 snapshot，不冒充 GitHub repository ID/Commit。
- 实现同源 HTTPS、robots/retention 策略、页面/字节/请求预算、结构化部分结果。
- 增加 passage derive、精确引用、证据包、semantic dry-run/幂等生产、离线 query/answer、版本 diff 和 integrity audit。
- 网站证据只能说明“网站记录了什么”，不能说明产品运行时已验证；外部投影默认拒绝。
- 更新 Skill 路由、安装说明和回归测试；不把用户知识库、实际网页正文或秘密放入 GitHub。

**关键改动位置**

- `src/website/transport.py`
- `src/website/store.py`
- `src/website/extract.py`
- `src/website/knowledge.py`
- `src/website/cli.py`
- `skill/sourcelore/references/websites.md`
- `tests/website/test_website_pipeline.py`

**直接可回查**

- Tag commit：[3dbc6184](https://github.com/MilchstraBe-Endless10/SourceLore/commit/3dbc618496e18b3ec442787147a6a6a7157c7e64)
- Release：[v0.1.0-beta.6](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.6)
- 日志：[CHANGELOG beta.6](../../CHANGELOG.md#010-beta6---2026-12-24)

### v0.1.0-beta.7：中文默认入口与 Logo

**变更**

- `README.md` 改为简体中文默认入口；英文移到 `README.en.md)。
- 新增 `docs/assets/sourcelore-logo.svg)，并在中英文首页引用。
- 同步中文安装、公开发布、版本文档和 CLI 版本到 beta.7。
- 保留知识库数据、第三方快照、本地配置在仓库外。
- beta.7 已按当前策略设为 `draft=false/prerelease=false)，成为 GitHub Latest。

**关键改动位置**

- `README.md`、`README.en.md`、`README.zh-CN.md`
- `docs/assets/sourcelore-logo.svg`
- `.github/workflows/ci.yml`
- `docs/zh-CN/INSTALLATION.md`
- `docs/zh-CN/PUBLIC-RELEASE.md`
- `docs/zh-CN/VERSIONING.md`
- `src/skill_interface/version.py`

**直接可回查**

- Tag commit：[1ea3848a](https://github.com/MilchstraBe-Endless10/SourceLore/commit/1ea3848a8381c3939d146ea46f41249fe0d2c3b4)
- Release：[v0.1.0-beta.7](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.7)
- 日志：[CHANGELOG beta.7](../../CHANGELOG.md#010-beta7---2026-12-24)

### v0.1.0-beta.8：网站验证边界与命名空间修复

**修复**

- `web plan` 的 representation 从仅 HTML 纠正为 `public_static_documents)，与 HTML/Markdown/TXT 的实际支持一致。
- 仓库专用 `inspect/query/answer/semantic-query` 收到 `web-...` 时返回 `WEBSITE_USE_WEB_NAMESPACE`，指向 `web ... --snapshot ws-...`，不再误报“仓库不存在”或“空语义”。
- 补齐网站 Skill、命令参考、版本/安装说明和 A–F 验收边界。
- 保留 `no-store`、`noindex`、`private`、`noai` 等硬门禁，不绕过第三方站点保留策略。
- ComfyArt 公开 `/_llms/zh.txt` 已完成 1 页/2526 bytes/6 sections/5 claims 的本地闭环；17 个 no-store/noindex Markdown 页面明确未捕获。
- 回归与 CI：beta8 CI 和 Release 均通过，网站/CLI 定向测试 8/8、11/11 通过，完整 CI 测试通过。

**关键改动位置**

- `src/skill_interface/cli.py`
- `src/skill_interface/version.py`
- `src/website/store.py`
- `skill/sourcelore/SKILL.md`
- `skill/sourcelore/references/commands.md`
- `skill/sourcelore/references/websites.md`
- `tests/skill_interface/test_cli.py`
- `tests/website/test_website_pipeline.py`
- `docs/zh-CN/INSTALLATION.md`
- `docs/zh-CN/VERSIONING.md`
- `CHANGELOG.md`

**直接可回查**

- Tag commit：[aeb7f653](https://github.com/MilchstraBe-Endless10/SourceLore/commit/aeb7f653b01543f0d39a54f3a8b33425ff4fd1de)
- Release：[v0.1.0-beta.8](https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.8)
- 日志：[CHANGELOG beta.8](../../CHANGELOG.md#010-beta8--2026-12-24网站验证边界修复)

### v0.1.0-beta.9：代理持久记忆、版本台账与发布闭环（已发布预发布版）

**目标与修复**

- 将代理强制读取顺序、多代理交接字段、停止条件和“不能停在 PR”规则写入 `AGENT-MEMORY.json` 与 `AGENT-HANDOFF.md`。
- 建立本版本台账，逐版记录问题、修复、优化、文件、测试、CI、提交、Tag、Release、资产校验和限制，覆盖 beta.1–beta.9。
- 将 PR #8（持久代理记忆/交接协议）、PR #9（版本台账/发布追踪）、PR #11（防止 main 自引用）和 PR #12（beta9 闭环）纳入可回查日志；未合并或未发布的内容不写成已完成。
- 强制区分 GitHub repository 的 `repository_id + commit` 与 website 的 `site_id + snapshot_id`，并要求每次从 GitHub 回读实时 `main`，不把记忆文件中的审计基线当作实时指针。

**关键改动位置**

- `src/skill_interface/version.py`
- `docs/zh-CN/AGENT-MEMORY.json`
- `docs/zh-CN/AGENT-HANDOFF.md`
- `docs/zh-CN/VERSION-LEDGER.md`
- `CHANGELOG.md`
- `README.md`

**发布状态**

- 当前源码版本：`0.1.0-beta.9`
- PR #12 已通过 CI `51549505924`，并 squash 合并到 main：`dc04e38378591b71955224017c902c6395be179d`。
- Tag：`v0.1.0-beta.9` 解引用到上述 main commit；Release：https://github.com/MilchstraBe-Endless10/SourceLore/releases/tag/v0.1.0-beta.9。
- Release 状态：`draft=false`、`prerelease=false`，GitHub Latest 已切换为 `v0.1.0-beta.15`。
- ZIP：606,721 B，SHA-256 `e6fc482d75efa1952cdfcf12fa7c7e515b781e5ed0a0d3e2e43e7ce95e51d7fa`；`RELEASE_INFO.json`、`SHA256SUMS.txt` 均已上传，远程验收 `ok=true`。
- CI 完整测试运行 128 个测试文件，构建与本地发行验收通过；未上传 SourceLore_Data、CAS、第三方正文、凭据或用户 dirty worktree。

## 3. Release 资产校验台账

以下为 GitHub Release API 回读的三类资产。每个版本均有 `RELEASE_INFO.json`、`SHA256SUMS.txt) 和 ZIP；ZIP 的 SHA-256 是 Release 资产摘要。

| 版本 | ZIP SHA-256 | SHA256SUMS / RELEASE_INFO | 状态 |
|---|---|---|---|
| beta.1 | `375b48f15fa37a36741201f49af5875cdae81e2ecf3a87f69686a108f4758b1d` | 均存在 | 已回读 |
| beta.2 | `6a15ec734e079e672725c0feaf73015e9ffca92518befd95ad705b09da2a053b` | 均存在 | 已回读 |
| beta.3 | `a37e805b5e2764797ffacfaf7bcfb3d66f154ab8a28b948c23641d091fa35630` | 均存在 | 已回读 |
| beta.4 | `391927f1000abe89be86ee5aaf355b295ca87a11d6279ab5cbef4f60ec7c965f` | 均存在 | 已回读 |
| beta.5 | `53c3887c07b4bb37d172f490142fd6056bcccb13e4eab9dd308ba5934940d3df` | 均存在 | 已回读 |
| beta.6 | `706e3d8a0b40f2c6962a6fab1d4042c55ce6a8fb106e7569cad6c66a38757f1a` | 均存在 | 已回读 |
| beta.7 | `78cc6686908f9eff7c7ca47f2fc30f4c9d4fff8127859c96935dac43d5737f90` | 均存在 | 已回读 |
| beta.8 | `dc5c6393b9f5325ed7dca782de180df119ce7e12b89bf08f62eaf1c35b074d85` | 均存在 | 已回读 |
| beta.9 | `e6fc482d75efa1952cdfcf12fa7c7e515b781e5ed0a0d3e2e43e7ce95e51d7fa` | 均存在（Release API 回读；远程验收 ok=true） | 已回读 |
| beta.10 | `73d37c91756bb6ea7d84e2e36749767f7aead0b5eb0f508aa88137cdc147abdb` | 均存在，远程验收通过 | 已回读 |
| beta.11 | `b4b511cdec5b14a14bb4e6a82924fef95cc061e13872ee6fc6a868f9f0c0ca3c` | 均存在，远程验收通过 | 已回读 |
| beta.12 | `3839a9db07d95371c686c118177e14c7db0321d429a44278c08229cf11cb9e9b` | 均存在，远程验收通过 | 已回读 |
| beta.13 | `bb97bd22e638996b1afc2ed382bfaafb88120b40718eb76501bc07806e03d05b` | 均存在，远程验收通过 | 已回读 |
| beta.14 | `51b0a7a5b9f4fe4c34efff6c414cae457a2b7baddd3e10742fbce948eb6b90b5` | 均存在，远程验收通过 | 已回读 |
| beta.15 | `ee75b20739838fdeb8d4915dbcdafee15316af560cbd2ac67d8eeb07cec78047` | 均存在，Latest 回读通过 | 已回读 |
| beta.16 | `b0d8f7e446f1a103a6de23a09b18666a6207a152dbb4828b7fdaeaafa7405bf6` | 均存在，远程验收通过；Latest 保持 beta15 | 已回读 |
| beta.17 | `3ccf3b9043ee8e2fd65383f7b2c5ef353d53d0059d6ec67dd767259b66cce683` | 均存在，远程验收通过；Latest 保持 beta15 | 已回读 |
| beta.18 | `7650703bc4a4029012e96bbd0fd36308014b297ae5e46e4cdb080643b4ef9509` | 均存在，远程验收通过；Latest 保持 beta15 | 已回读 |
| beta.19 | `20ff6477e10c1ccadc8b3fef88dddd907a1804e6710359b4bb0697258eb5bacc` | 均存在，远程验收通过；Latest 保持 beta15 | 已回读 |
| beta.20 | `e9e296502e09f82844495a94435bd6e124657585df7cca329c407362a8c3b54b` | 均存在，远程验收通过；Latest 保持 beta15 | 已回读 |
| beta.21 | `05e843f86e55110cac73b598bf5a326f6f26f89e173dbbcf73ec98ef702c34c4` | 均存在；Latest 保持 beta15 | 已回读 |
| beta.22 | `c121a05bc6537bae52f6ff580a845c761967f319b85be50e25abdbbd6671eb8e` | 均存在；Latest 保持 beta15 | 已回读 |
| beta.23 | `89cc40c2a18d5fdd4ce2db6a9b8aee3fb40d3ca50e5915f842a5e5beffffd298` | 均存在；Latest 保持 beta15 | 已回读 |
| beta.24 | `b4c867749e7e9f06a0f0bced666e5cba3c44bf6acb5e57f1d9edf599a01d153f` | 均存在；Latest 保持 beta15 | 已回读 |
| beta.25 | `2c24ac251b2d79f4f5f12c2a305576e8bc0c11371fc4f13572460f5c59b08127` | 均存在；Latest 保持 beta15 | 已回读 |
| beta.26 | `21630b3a1c65e96c179deb85384d2702392ae2123917a69acec3d7fd96c30e45` | 均存在，远程验收通过；Latest 保持 beta15 | 已回读 |
## 4. 每次版本更新的必填日志

以后任何版本更新必须在同一个 PR 中同时更新：

1. 版本号：`src/skill_interface/version.py` 的 `RELEASE_VERSION`。
2. 原问题：用户看到的错误或缺失行为。
3. 修复内容：具体行为变化，不写“优化若干”。
4. 关键文件：源码、Skill、测试、文档路径。
5. 验证记录：测试数量/结论、安装器、doctor、ZIP/SHA256/RELEASE_INFO。
6. Release 状态：分支、PR、CI run、合并提交、Tag、Release URL、draft/prerelease、Latest。
7. 数据边界：明确 SourceLore_Data、CAS、第三方快照、凭据和用户工作树没有进入 Git/ZIP。
8. 未完成事项：站点限制、未捕获页面、运行时未验证、Feishu 凭据缺失等。
9. 版本是否可成为 Latest：beta/rc/alpha 默认 prerelease；改变策略必须同步更新工作流和本台账。

## 5. 多子代理协作读取协议

每个子代理开始任务时必须：

1. 读取本文件、`docs/zh-CN/VERSIONING.md)、`docs/zh-CN/RELEASE-PROCESS.md)、`CHANGELOG.md) 和 `skill/sourcelore/SKILL.md)。
2. 读取 GitHub main 当前版本，不以旧对话或记忆代替远程回读。
3. 在工作报告中写明：已读文件、当前 main commit、当前 RELEASE_VERSION、当前 Latest Release。
4. 只通过 GitHub 文件/PR/Issue 共享协作状态，不把本地知识库数据提交到 GitHub。
5. 任务结束前写出实际提交、PR、CI、merge、Tag、Release 和验收证据；未完成就明确阻塞，不得写成完成。

## 6. 事实边界

- GitHub 版本台账记录的是软件源码和发行资产，不代表本地 SourceLore_Data 已上传。
- 网站快照使用 site/snapshot 身份，不使用 GitHub repository ID/Commit。
- 网站 claim 只能说“网站文档记录了 X”，不能说产品运行时已验证。
- beta.15 已按用户授权设为非预发布 Latest；后续 beta/rc/alpha 默认仍为预发布，除非明确批准。
- 历史开发分支上的未发布功能不得写进 beta 版本成果。

## 7. 网站接入交接索引

网站来源不属于软件版本资产，但网站任务的覆盖状态必须可回查。完整的 selected/blocked/not-selected/retryable 页面规则和 ComfyArt 当前基线见 [网站接入交接台账](WEBSITE-INTAKE-LEDGER.md)。

当前 ComfyArt 只能记录为 `SELECTED_PAGES_ONLY`：公开 `/_llms/zh.txt` 已有 site/snapshot、CAS、6 sections、5 claims 和离线审计；`/zh` 与 17 个 `/zh/*.md` 页面仍因 no-store/noindex 未捕获。未取得新的保留授权或公开可保存表示前，不得把它写成完整官网接入，也不得自动重试硬阻塞页面。

网站交接必须独立使用 `site_id + snapshot_id`，不得写入版本表中的 GitHub repository/commit 字段；网站正文、CAS 和命题仍只留在本地 SourceLore_Data。

_Last checked from GitHub main and Release pages: 2026-12-24 UTC._
