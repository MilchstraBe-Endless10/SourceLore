# 网站接入交接台账与覆盖判定

> 本文件是网站来源（website source）的第一方交接规则。它只记录站点身份、选择范围、阻塞原因和可重复的流程要求；不保存网站正文、CAS 字节、用户知识库或凭据。每个代理必须先读 `AGENT-MEMORY.json`、`AGENT-HANDOFF.md`、本文件和 `VERSION-LEDGER.md`。

## 1. 为什么需要单独台账

网站接入最容易出现三种误报：

1. 只捕获一页索引，却说成“全站已完成”。
2. 页面被 `no-store/noindex/private` 拒绝，却把它当成临时网络错误反复重试。
3. 网站的 `site_id/snapshot_id` 被当成 GitHub 的 `repository_id/commit_sha`，导致错误查询或错误交接。

因此，网站必须同时记录**已选择、已捕获、未选择、被阻塞、可重试**五类页面，任何一类都不能从报告中省略。

## 2. 网站任务的身份和状态

每个网站任务必须有一条机器可读交接记录，至少包含：

```yaml
task_id:
canonical_url:
scope:
source_type: website
site_id: web-...
snapshot_id: ws-...
plan_representation: public_static_documents
plan_at:
authorization:
  internal_retention: granted | absent | uncertain
  distribution_allowed: true | false | unknown
  copy_permitted: true | false | unknown
  evidence_source: explicit_user_scope | site_policy | unknown
retention_policy:
  robots:
  cache_control:
  x_robots_tag:
  content_signal:
selected_pages:
blocked_pages:
not_selected_pages:
retryable_pages:
coverage_state: COMPLETE | SELECTED_PAGES_ONLY | PARTIAL | BLOCKED
content_persisted:
derivation:
semantic:
offline_reuse:
feishu:
next_action:
claim_of_done:
```

`site_id` 和 `snapshot_id` 必须由正式 `web plan/ingest` 产生；不得手写，不得填 GitHub Commit。

## 3. 页面分类和判定

### 3.1 selected_pages

用户授权范围内、实际进入本次快照选择集的页面。每页至少记录：

- 原始 URL 和最终 URL；
- 页面表示（HTML、Markdown、TXT）；
- content type；
- 请求次数和最后一次时间；
- 原始字节数、SHA-256（成功时）；
- outcome：`CAPTURED`、`FAILED` 或 `BLOCKED`；
- failure/block code；
- 是否进入 CAS、derive、FTS、evidence、claims。

### 3.2 blocked_pages

页面属于目标范围或索引明确列出，但正式管线拒绝保存正文。必须记录：

- URL；
- block code；
- 触发的响应头/robots/授权事实；
- 是否允许重试；
- 需要什么条件才能重新尝试。

常见 block code：

| code | 含义 | 自动重试 |
|---|---|---|
| `PAGE_RETENTION_DENIED` | `no-store`、`private` 或等效保留策略 | 否 |
| `NOINDEX_OR_NOARCHIVE` | `noindex`、`noarchive`、`nosnippet`、`noai` 或 `ai-input=no` | 否 |
| `NOT_STATIC_DOCUMENT` | 动态/登录/浏览器执行/不支持表示 | 否，除非来源表示改变且重新 plan |
| `AUTH_REQUIRED` | 需要账号、Cookie 或私有权限 | 否，不得索取或复用凭据 |
| `OUT_OF_SCOPE` | 不在用户授权范围 | 否 |
| `OVERSIZED` | 超过页面/字节预算 | 只可在用户重新批准更窄范围后重试 |
| `BUDGET_EXCEEDED` | 达到正式请求预算 | 可在新的受控任务中重试 |
| `NETWORK_TRANSIENT` | RemoteDisconnected、5xx、TLS 临时故障 | 是，最多有限次数并记录每次尝试 |
| `UNSUPPORTED_MEDIA` | 二进制、媒体、下载包或不支持格式 | 否 |

**硬限制：** `no-store`、`private`、`noindex`、`noarchive`、`nosnippet`、`noai`、`ai-input=no` 不得通过代理、改请求头、缓存搬运、伪装 content type 或脚本绕过。脚本只能用于读取公开响应、记录证据和执行正式 CLI，不能改变保留判定。

### 3.3 not_selected_pages

被 discover 发现但没有进入本次用户授权选择集的页面。它们不能写成“缺失”或“站点不存在”，必须写成 `NOT_SELECTED`。只有用户扩大范围后，才可创建新 snapshot 或明确的增量选择。

### 3.4 retryable_pages

只有 `NETWORK_TRANSIENT` 或经过用户明确改变条件的页面可以重试。每次重试必须：

1. 记录前一次结果和请求数；
2. 重新核对 robots、cache-control、x-robots-tag、Content-Signal；
3. 不改变站点保留策略；
4. 成功后只把该页面改为 `CAPTURED`，不能把整个网站改为完成；
5. 失败仍保留原始 block/failure 记录。

## 4. 覆盖状态不能混用

- `COMPLETE`：只有有可审计的明确页面清单、清单内全部页面成功捕获、derive/证据/语义/审计均通过时才允许。
- `SELECTED_PAGES_ONLY`：只完成用户选择的页面，站点还有未选择或未知页面；这是默认的公开网站结果。
- `PARTIAL`：选择集中有成功页面，也有失败/阻塞页面。
- `BLOCKED`：没有可持久化页面，或所有选定页面均被政策/权限阻止。

**一页索引绝不能升级为 `COMPLETE`。** `17` 个索引链接也不等于 `17` 个正文页面已采集。页面数量、字节数、sections、claims 和覆盖状态必须分别报告。

## 5. ComfyArt 当前交接基线

以下是当前 SourceLore_Data 中已验证的事实，必须区分历史快照与最新快照；两者都不是完整官网覆盖：

### 5.1 最新公开表示快照

- canonical URL：`https://comfyart.org/zh`
- site：`web-cca2e5c3b818b2cac163a0867e0d5c9a`
- snapshot：`ws-ce0194d4ffc03e8458323b791559712fb2effef32d645804fab4c27e535a98dd`
- 公开入口：`https://comfyart.org/_llms/zh.md`
- 表示：`text/markdown; charset=utf-8`，2526 bytes，SHA-256 `3b51a68f55148b8cc58cadef6a571e8c9a9547080e9cbd37303d2c809427d371`
- 已捕获：1 页、6 sections、3 claims；`web audit` verified_pages=1、verified_sections=6、verified_claims=3、byte/reference errors=0
- claims 仅是 `website_self_report` / 文档文本证据，`runtime_verified=false`；`copy_permitted=false`、`distribution_allowed=false`
- 离线新进程 `web inspect/query/answer/audit` 已验证 network=0、writes=0
- 覆盖：`SELECTED_PAGES_ONLY`，不是完整官网接入

### 5.2 历史公开表示快照（保留，不覆盖）

- site：`web-e3173da5a379038558fadb9edad13bd7`
- snapshot：`ws-06903b8358b4a9996ed12ce5ed83e46413e96505a16a8c92e03a19e57e79d90a`
- 入口：`https://comfyart.org/_llms/zh.txt`
- 同为 2526 bytes、同一 SHA-256，但表示为 `text/plain; charset=utf-8`
- 6 sections、5 claims；保留为历史快照，不应与最新 Markdown snapshot 的 3 claims 混算

### 5.3 阻塞页面与网站边界

- `/zh` HTML：`cache-control: no-store/no-cache/must-revalidate`，正式管线返回 `PAGE_RETENTION_DENIED`
- `/zh.md`：`text/markdown`，带 `no-store` 与 `x-robots-tag: noindex`，拒绝保存
- `/zh/*.md`：索引列出 17 个中文 Markdown 页面，但因 `no-store/noindex` 未捕获
- `/_llms/zh.md` 是一页公开索引表示，不是 17 个页面正文；不能把索引链接数量当作正文覆盖率
- robots 的 `Content-Signal: ai-input=yes` 不能覆盖明确的 `no-store/noindex`
- 不得使用代理、改写响应头、浏览器绕过、伪造 HTML 或把未捕获页面写成已覆盖

**合法继续条件：**只有站点提供允许保留的新静态表示，或站点所有者提供可验证授权并重新通过 retention 检查，才可创建新的受控 snapshot。旧 snapshot 和 claims 必须保留，不能覆盖或自动混入新版本。

## 6. 网站 A–F 完成判据

网站任务结束前，报告必须逐项回答：

A. 身份/快照是否成功，`site_id/snapshot_id` 是否真实回读？
B. 哪些页面正文真正进入 website CAS？每页字节数/SHA-256 是什么？
C. derive/FTS 是否完成？实际 sections 和覆盖率是多少？
D. semantic-evidence→produce 是否正式写入？dry-run 不算完成；每条 claim 的来源和支持等级是什么？
E. 新进程离线 query/answer/audit/show-section 是否可复用？网络/写入是否为 0？
F. 是否达到 `COMPLETE`，还是 `SELECTED_PAGES_ONLY`/`PARTIAL`/`BLOCKED`？是否可以进入下一个来源？

如果 F 不是 `COMPLETE`，必须列出 blocked/not-selected 页面和下一次重试条件；不能用“已入库”掩盖部分覆盖。

## 7. 交接和变更规则

- 网站交接文件、代码、Skill 和测试更新必须通过 branch → PR → CI → merge main；本地 SourceLore_Data、CAS 正文、网站快照不上传 GitHub。
- 只改变交接规则或文档时，不自动伪造新网站数据；版本是否递增按 VERSIONING/RELEASE-PROCESS 判定。
- 若修改代码或 Skill，必须同步 CHANGELOG、版本台账和 AGENT-MEMORY；若仅补交接文档，至少更新本文件和 CHANGELOG 的 Unreleased 记录。
- 报告“完成”前必须重新读取 GitHub main 和本文件，确认没有把未合并分支或临时报告写成已完成。
