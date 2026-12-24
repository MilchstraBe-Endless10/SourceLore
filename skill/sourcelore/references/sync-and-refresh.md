# 上游更新同步与历史快照协议

本协议用于已接入的 GitHub 仓库或公开网站在上游更新后的再次同步。同步是**新增不可变版本**，不是覆盖旧证据，也不是把新内容自动混入旧命题。

## 1. GitHub 仓库同步

1. 从实时 `origin/main`/默认分支读取当前 HEAD、默认分支和仓库身份；不得把旧 `commit_sha` 当作最新状态。
2. 在正式 CLI 的受限预算内比较旧固定 Commit 与新 HEAD。保存 `old_commit`、`new_commit`、比较结果、请求数和失败原因。若 HEAD 未变化，记录“无更新”，不得重复写入正文。
3. 对有变化的 Commit 建立新的 repository snapshot。旧 snapshot、Blob、Fact、Claim、Verification、section_fts 和 semantic proposition 均保留不动。
4. 只把 diff 中新增/变更的路径送入 `content capture`；删除路径要记录为 diff 事实，不删除旧版本正文。路径重命名必须保留旧路径和新路径的映射证据。
5. 新 Blob 必须重新校验 Git OID、SHA-256、字节长度、`repository_id` 和 `new_commit`。相同字节可以复用 CAS，但新派生记录仍须绑定新 Commit；不得仅凭旧 Blob 存在宣称新版本已索引。
6. 对新版本单独执行 `derive`，核对 section 数量、文件覆盖、行/字节范围和 `content_section_derivation`。旧版本的派生视图不得被重写。
7. 语义流程必须对新版本重新执行 `semantic-evidence → semantic-produce --dry-run → semantic-produce → semantic-query`。旧命题只能作为比较输入，不能自动继承；新增、变更、删除命题必须重新审查证据和支持等级。
8. 在全新进程运行 `inspect/query/semantic-query/answer/audit`，确认网络请求数和资产写入数符合预期。新版本验收通过后才能把它标记为当前可用版本；失败则保留旧版本继续可用，并报告阻塞。
9. 版本同步日志应记录旧/新 Commit、diff 文件、采集/派生/语义统计、测试、风险、未完成项和是否需要新 Skill/Release。SourceLore_Data、CAS 正文、第三方正文、凭据和用户工作树不进入 GitHub。

## 2. 网站同步

1. 网站没有 Git Commit；先重新执行 `web plan/discover`，记录同一 `site_id` 下新的不可变 `snapshot_id`、URL、响应表示、缓存/保留头、robots 和抓取时间。
2. 只有 retention 允许的页面才可建立新 snapshot。`no-store`、`noindex`、private、登录页、动态不可复现表示等硬阻塞不得代理、改头或伪造 MIME 绕过。
3. 保留旧 snapshot 及其 sections/claims。对允许更新的页面生成旧/新快照差异；逐页维护 `selected_pages`、`blocked_pages`、`not_selected_pages`、`retryable_pages` 和 `coverage_state`。
4. 新 snapshot 单独执行 `web derive → web evidence → web produce(dry-run) → web produce → web query/answer/audit`。旧网站命题不得自动升级为新快照事实，必须重新绑定新 snapshot 的证据。
5. 网站的 `COMPLETE`、`SELECTED_PAGES_ONLY`、`PARTIAL`、`BLOCKED` 只表示该 snapshot 的覆盖状态，不得因上游更新把旧快照当作当前网页。

## 3. 停止、失败与回滚

- HEAD、snapshot、授权、retention 或身份无法固定时停止，不写入正文或命题。
- 预算耗尽、限流、网络错误、Blob 校验失败、派生缺口、证据绑定错误或语义门禁失败时，保留已验证的旧版本和本轮已验证的新增资产，标记本轮失败；不得删除旧资产或把部分结果冒充完整。
- 任何修复必须走新增版本/派生视图/PR/CI；A 层历史资产不可变。只有新版本完整通过 A–F 验收后，才可建议进入下一个来源。
