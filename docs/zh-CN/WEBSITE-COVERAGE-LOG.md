# 网站知识接入覆盖率、阻塞与授权日志

> 本文件是网站接入的**事实记录模板**，不是网站内容本身，也不是 GitHub 版本发布日志。  
> 每次接入网站都复制“未来接入记录模板”，填写真实回读值；没有证据的字段必须写“未验证”，不能用计划值代替。  
> 网站身份使用 `site_id + snapshot_id`，不能伪造 GitHub `repository_id + commit`。本文件只提交第一方流程文档，不提交 `SourceLore_Data`、CAS 正文、第三方网页正文、凭据或用户工作树。

## 1. 当前记录：ComfyArt（已核验，部分可用）

### 1.1 身份和范围

| 字段 | 实际值 |
|---|---|
| 网站入口 | `https://comfyart.org/zh` |
| Site ID | `web-e3173da5a379038558fadb9edad13bd7` |
| Snapshot ID | `ws-06903b8358b4a9996ed12ce5ed83e46413e96505a16a8c92e03a19e57e79d90a` |
| 实际可保存来源 | `https://comfyart.org/_llms/zh.txt` |
| 来源类型 | `text/plain`，公开中文索引 |
| 站点/快照状态 | 计划成功；选定页面已持久化；不是 GitHub Commit |
| 覆盖结论 | `selected_pages_only`，**部分可用**，不是完整官网覆盖 |
| 本地权威位置 | SourceLore_Data 的 `web_*` 表、website CAS、FTS 和 claims |
| GitHub/Release 上传 | 没有上传网页正文、CAS 或知识库数据 |

### 1.2 覆盖率和证据

| 项目 | 实际结果 |
|---|---:|
| 成功持久化页面 | 1 |
| 原始字节 | 2526 bytes |
| SHA-256 | `3b51a68f55148b8cc58cadef6a571e8c9a9547080e9cbd37303d2c809427d371` |
| 派生 sections | 6 |
| 正式 claims | 5 |
| claim 来源等级 | `website_self_report` |
| claim 支持方式 | `direct_text_only` |
| 运行时验证 | `not_runtime_tested` |
| byte/reference errors | 0 |
| 离线 query/answer | 通过 |
| 离线网络请求/资产写入 | 0 / 0 |
| Feishu 正文分发 | `body_allowed=0`、`body_denied=5` |
| Feishu 真实同步 | `sync_performed=false`，凭据缺失 |

5 条命题只能表达“该网站文档记录了什么”，不能表达产品已经安装、MCP 已运行、功能已通过测试或产品安全。

### 1.3 未捕获页面和阻塞原因

- `/zh` HTML：站点返回 `cache-control: no-store/no-cache/must-revalidate`，正式 transport 返回 `PAGE_RETENTION_DENIED`。
- `/zh.md`：`text/markdown`，同时带 `no-store` 和 `x-robots-tag: noindex`，拒绝保存。
- `/zh/*.md`：索引列出 17 个中文 Markdown 页面，但这些页面因 `no-store/noindex` 未捕获。
- `/llms.txt` 与 `/_llms/zh.txt` 是 `text/plain`；前者/后者只有在实际 retention 允许时才能进入文本管线。
- 适配已经支持保留策略允许的 `text/markdown` 和 `text/plain`，但仍硬拒绝 `no-store`、`private`、`noindex`、`noarchive`、`noai`、`ai-input=no` 等限制。
- robots 的 `Content-Signal: ai-input=yes` 不能覆盖站点明确的 `no-store/noindex`。
- 不得使用代理、改写响应头、浏览器绕过、伪造 HTML 或把未捕获页面写成“已覆盖”。

**合法继续条件：**

1. 站点提供允许本地证据保留的静态 HTML/Markdown/TXT 端点；或
2. 站点所有者提供明确、可验证的授权，并由 SourceLore 按授权范围重新评估 retention；或
3. 只使用新的、实际允许保存的公开表示重新建立 snapshot。

在满足条件前，当前结论必须保持“部分可用”，不能宣称完整覆盖，也不能自动进入下一个网站的验收结论。

## 2. 每次网站接入的固定闭环

1. **身份和计划**：记录 canonical URL、site ID、scope、表示类型、授权/复制/分发状态。
2. **发现**：记录 robots、页面标题、同源链接、请求数、失败/拒绝链接；不能把主页链接清单当作全站清单。
3. **采集**：只采集用户授权且站点 retention 允许的明确页面；记录最终 URL、content type、cache/robots 头、原始字节数和 SHA-256。
4. **持久化**：写入独立 website CAS 和 `web_*` 表；每个 observation 绑定 site + snapshot；记录成功和失败页面。
5. **派生**：执行 derive，记录 sections、行号、offset、section hash 和 coverage。
6. **证据**：执行 `web evidence`，保存 packet_id、section_id、URL、行号、offset、page/section SHA-256。
7. **语义生产**：`web produce --dry-run` → 检查 batch/packet → 正式 produce → claims 回读；命题只能是文档陈述，不能升级成运行事实。
8. **离线复用**：新进程运行 `web inspect/query/answer/claims/audit/show-section`；检查网络=0、写入=0、错误 snapshot 被拒绝。
9. **投影**：运行 `feishu config-check/policy-preview/sync-preview/audit`；凭据缺失时只报告预览，不伪造同步成功。
10. **A-F 验收**：身份/快照、正文持久化、FTS/derive、语义生产、跨进程复用、覆盖是否足以继续，逐项写通过/部分/失败/未验证。
11. **停止**：任何 retention 拒绝、引用断链、字节校验失败、权限不明或真实同步未验证，都必须记录并停止在对应边界。

## 3. 未来网站接入记录模板

将以下区块复制到本文件末尾或独立的接入报告中。空字段不得删除，填写 `未验证`、`不适用` 或真实值。

### 网站：<名称>（<状态：完整 / 部分 / 阻塞 / 失败>）

#### A. 身份和授权

- 用户提供 URL：
- Canonical URL：
- Site ID：
- Snapshot ID：
- 观察时间（UTC）：
- Scope：
- 表示类型与 Content-Type：
- 站点授权/保留策略证据：
- `copy_permitted`：
- `distribution_allowed`：
- 允许保存的页面范围：
- 明确排除的页面范围：

#### B. 发现与覆盖

| 页面/表示 | 最终 URL | Content-Type | retention 结果 | 状态 | 原始 bytes | SHA-256 |
|---|---|---|---|---|---:|---|
|  |  |  |  | 成功/拒绝/失败/未选择 |  |  |

- discover 请求数：
- capture 请求数：
- 请求预算：
- 计划页面数：
- 成功页面数：
- 拒绝页面数：
- 失败页面数：
- 未选择页面数：
- 覆盖标签：`selected_pages_only` / `partial` / `complete`（只有有证据才可写 complete）
- 缺失页面不能解释为“不存在”。

#### C. 持久化和派生

- website CAS 写入数量：
- `web_snapshot` / `web_observation` / `web_derivation`：
- sections 数量：
- section 行号/offset/hash 是否可回读：
- byte/reference errors：
- 失败时是否停止：
- 本地 `SourceLore_Data` 是否写入：
- 是否上传 GitHub：必须是“否”，除非另有明确授权并符合策略。

#### D. 语义知识

- evidence 主题：
- packet_id：
- dry-run batch_id：
- 正式 produce 结果：
- claims 数量：
- 每条 claim 的来源等级、支持等级和 runtime 状态：
- claims 是否全部绑定同一 site + snapshot：
- 是否发现无证据命题：
- 无证据命题是否被丢弃：

#### E. 离线复用和审计

- 独立新进程：
- `web inspect`：
- `web query`：
- `web answer`：
- `web claims`：
- `web show-section`：
- `web audit`：
- 正确 snapshot 结果：
- 错误 snapshot 是否拒绝：
- 网络请求数：
- 资产写入数：
- CAS/section/claim 引用错误：

#### F. 飞书和最终结论

- `feishu config-check`：
- `policy-preview`：
- `sync-preview`：
- `audit`：
- 真实同步是否发生：
- A 身份/快照：
- B 正文持久化：
- C FTS/derive：
- D 语义生产：
- E 跨进程查询：
- F 是否足以开始下一个来源：
- 未完成事项：
- 风险和限制：
- 最终状态：`COMPLETE` / `PARTIAL` / `BLOCKED` / `FAILED`
- 报告文件和 SHA-256：

## 4. 强制措辞

- “已发现链接”不等于“已采集页面”。
- “页面可读”不等于“允许本地保留”。
- “已持久化一页”不等于“完整网站已入库”。
- “网站文档写明”不等于“产品运行时验证通过”。
- “Feishu 预览”不等于“真实同步成功”。
- “SourceLore_Data 已写入”不等于“数据已上传 GitHub”。
- “GitHub 代码已合并”不等于“本地安装态已升级”；安装态必须独立 doctor/版本回读。

_Last updated from the ComfyArt partial intake record; this document is a template and does not grant authority to capture denied pages._
