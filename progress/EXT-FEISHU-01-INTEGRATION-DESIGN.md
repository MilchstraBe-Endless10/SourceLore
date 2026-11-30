# EXT-FEISHU-01 飞书技术知识资产管理中心 — 集成设计

阶段：设计 + 现有能力审计 + 隔离可行性验证（**未实施真实飞书同步**）
工程基准：main `b3f8ea7`（以实际 Git 核验为准）
版本：`0.1.0-beta.3`（本轮不发布、不建 beta.4、不进 P3）

## 0. 结论先行

- 本机**没有**可用的飞书 API 能力：OpenBot 无飞书 MCP、无飞书 agent、设置里无飞书项、无已存 API Key；Hermes 侧无飞书 skill；本机 `feishu` 命令只是桌面客户端启动器，`LarkShell` 是桌面客户端数据。不能当作服务端凭据或 SDK。
- 因此本轮不写真实飞书、不建企业应用、不配置系统凭据。设计以 OpenBot Vault 存凭据、飞书开放平台 Bitable API 为假定接收端，通过测试适配器 + 模拟 API 验证可行性。
- 真实库核验：6 个仓库；Obscura（`1209343409`）有 35 条 `semantic_proposition`，**全部** `distribution_allowed=false` + `copy_permitted=false`，来源 `SYNTHETIC_FIXTURE` 历史误标、`PARTIALLY_SUPPORTED`、`insufficient_evidence`。第一版不上传任何命题正文、证据原文或受限知识。
- 隔离 PoC 九门全通过；真实库 A 层只读、指纹与资产数不变。模拟 API 成功**不等于**真实飞书集成已成功。

## 1. 权威与投影边界（不可协商）

本地 CAS / SQLite / Facts / Claims / Evidence / `semantic_proposition` 是**唯一权威**知识来源。飞书只是经授权的可视化管理投影层：

- 飞书记录被删除 → 不得删除本地权威知识。
- 本地知识入库结果与飞书同步结果**分别记录**（见「同步与操作日志」表），飞书失败不使本地生产失败或回滚。
- 普通只读 `answer` / `query` / `semantic-query` **不得**触发任何飞书写入。
- 不得把飞书当作新的权威存储引擎、不得回写本地知识。

## 2. 现有能力核验（实测，非按名称推断）

| 对象 | 实测结果 | 能否复用 |
|---|---|---|
| OpenBot MCP 服务器 | 无飞书/Lark/Bitable 服务器 | 否，需新建连接 |
| OpenBot 本地技能 | 无飞书技能 | 否 |
| OpenBot 其他 agent | 无飞书能力 agent | 否 |
| OpenBot 设置项 | 无飞书集成项 | 否 |
| OpenBot API Key 列表 | 空 | 需用户提供并由 Vault 保存 |
| Hermes 侧配置 | 命中仅为历史 session dump，非能力 | 否 |
| 本机 `feishu` 命令 | 桌面客户端启动器（`~/.local/bin/feishu`） | 否 |
| `~/.config/LarkShell` | 桌面客户端数据 | 否 |
| Python SDK | 无 `lark_oapi` / `feishu` 包 | 可选安装，本轮不做 |
| SourceLore 正式读取入口 | `repositories` / `inspect` / `semantic-query` / `answer` / `query` 均输出结构化 JSON | **是**，作为唯一数据来源 |
| SourceLore 授权判定 | `copy_permitted` / `distribution_allowed` / `source_category` 随命题输出 | **是**，作为字段级门禁依据 |

结论：优先复用 SourceLore 正式 CLI 出数与授权标志；飞书接入层全部新建，凭据走 OpenBot Vault，本轮不落任何真实凭据。

## 3. 数据表设计（八表 + 仪表盘）

完整机器可读 Schema 见 `progress/ext-feishu-schema.json`（`schema_version: feishu-bitable-schema/1`）。摘要：

| # | 表 | 唯一身份 | 第一版 | 主要字段来源 |
|---|---|---|---|---|
| 1 | 项目知识总库 | `SL_repository_id` | **启用** | `repositories`、`semantic-query.count` |
| 2 | 项目版本与快照 | `SL_repository_id + SL_commit_sha` | **启用** | `repositories.commits`、snapshot 资产 payload |
| 3 | 技术语义知识库 | `SL_proposition_id` | 预留（需显式授权） | `semantic-query` 元数据字段 |
| 4 | 架构与核心组件库 | `SL_component_key` | 预留 | `semantic-query.knowledge_kind` |
| 5 | 可复用技术方案库 | `SL_reuse_key` | 预留 | `semantic-query` 引用 |
| 6 | 技术分类与专题库 | `SL_kind` | 预留 | 知识分类枚举与计数 |
| 7 | 研究与维护任务 | `SL_task_key` | **启用** | 适配器任务状态 |
| 8 | 同步与操作日志 | `SL_sync_id` | **启用** | 本地结果 + 飞书结果分列 |
| — | 知识资产总览仪表盘 | — | **启用** | 仅管理元数据与计数 |

字段约定：
- `SL_` 前缀 = 自动管理字段，适配器可新增/更新。
- `_人工` 后缀 = 飞书端人工维护字段（研究优先级、备注、收藏、责任人），适配器**永不覆盖**。
- 同步权限三级：`AUTO`（自动）/ `REVIEW`（仅授权元数据，正文默认不写）/ `HUMAN`（人工独占）。
- 第一版只同步管理元数据；不默认批量上传语义命题、文档正文或源码。第 3–6 表预留关联接口，需显式授权后才启用。

未取得真实数据的字段保持空或明确标记「未研究」，不得由模型编造项目数据。

## 4. 字段来源与授权矩阵

| 授权层 | 允许 | 门禁 |
|---|---|---|
| 本地读取 | ✓ | 正式 CLI 只读 |
| 本地持久化 | ✓ | SourceLore 生产流程（与本适配器无关） |
| 原文复制 | ✗ | `copy_permitted=false` 禁止 |
| 知识分发 | ✗ | `distribution_allowed=false` 禁止 |
| 飞书空间传输 | ✗ | 需用户显式授权 `feishu_space_authorized` |
| 管理元数据投影 | ✓ | 白名单字段 + 字段级授权判断 |

字段级门禁 `auth_gate`：分发授权、传输授权、复制授权任一不满足即拒（`AUTH_DENIED`）。受限 token（命题正文、证据原文、文件路径、Blob OID、内容哈希、字节范围、limitations）扫描所有写请求，命中即 `RESTRICTED_LEAK_BLOCKED`。**不得**通过模型重新措辞、附件、编码、缓存或日志绕过 DENY。

## 5. 适配器架构（设计契约）

建议模块：`src/integrations/feishu_bitable_adapter.py`（具体位置以实际工程契约为准；本轮不实施）。

接口：
- `check_config()` — 配置与权限检查（App ID/Secret 来源、空间授权、租户/空间 ID），不输出密钥值。
- `validate_schema()` — 字段 Schema 校验（缺字段/类型不符/只读人工字段被声明为自动 → 拒绝）。
- `preview_project(rid)` — 同步预览，返回将写字段与将跳过字段，零写入。
- `sync_project(rid)` — 单项目同步；`sync_all()` —— 全量同步规划（先出计划再执行）。
- `upsert()` — 按唯一身份幂等新增/更新；更新时只覆盖 `SL_` 字段，保留 `_人工` 字段。
- `incremental_sync(since)` — 增量同步（基于 `sync_time` 与本地变更标记）。
- `sync_status(rid)` — 同步状态查询；失败记录带错误码与重试次数，支持重试。

本地入库与飞书同步分离：本地成功但飞书失败 → 记 `SL_local_result=SUCCESS` / `SL_feishu_result=FAILED`，不回滚本地。

## 6. 自动同步机制

触发点：项目研究完成且**取得飞书同步授权**后，由宿主显式调用；不挂接普通查询路径。
流程：研究完成 → 本地知识已持久化 → 授权检查 → 出同步计划/预览 → 字段级门禁 → 写飞书 → 记日志（含网络请求数）。
幂等：项目用 `repository_id`，快照用 `repository_id:commit_sha`，命题用 `SL_proposition_id`；重跑不重复创建。保留历史 Commit，不因飞书删除而删本地。

## 7. 飞书权限与认证需求（需用户提供）

- 飞书自建应用：`App ID` / `App Secret`（由 OpenBot Vault 保存，禁止写入文档、日志、共享表）。
- 权限：bitable:app（多维表格读写）或按最小权限授予；目标 App token、目标 table ID。
- 目标空间/文件夹的授权确认（谁能看、是否含受限内容）。
- 是否允许第 3–6 表（语义命题相关）启用；默认关闭。
- 凭据轮换与撤销流程。

在上述信息提供且用户显式授权前，不进行任何真实飞书调用。

## 8. Obscura 安全同步预览

样例见 `progress/ext-feishu-sync-preview.json`（`SAFE_PREVIEW_ONLY`，模拟 API，未发送）。

真实数据：6 仓库；Obscura `h4ckf0r0day/obscura`，commit `efe1c9…`，100 Facts / 5 Claims / 5 Verifications / 35 语义命题，全部 `PARTIALLY_SUPPORTED` + `insufficient_evidence` + `SYNTHETIC_FIXTURE` 来源误标 + copy=false + dist=false。

预览只写管理元数据与计数；`命题正文_受限` 固定填 `NOT_SYNCED_DENY`；证据原文、limitations、文件路径、Blob OID、内容哈希、任何文档/源码正文一律不进入预览。示例命题 `SL-SEM-01990646e5cab2ddf7b5416415c9934265cd6f60`（install_configuration）仅展示字段映射。

## 9. 隔离可行性验证（真实库只读 + 模拟 API）

验证脚本：隔离 scratch 下的 `feishu_poc.py`（测试适配器 + 内存模拟 Bitable API，不随文档提交）。结果九门全 PASS：

| 门 | 结果 | 证据 |
|---|---|---|
| G1 字段映射 | PASS | 仅白名单字段，无受限字段 |
| G2 版本绑定 | PASS | `repository_id:commit_sha` 唯一键 |
| G3 幂等 | PASS | 首同步 CREATED，重复同步 UPDATED，不新增 |
| G4 授权拒绝 | PASS | 无空间授权 → AUTH_DENIED |
| G5 受限不外发 | PASS | 35 条 DENY 命题；6 次写请求扫描零命中 |
| G6 失败恢复 | PASS | 模拟 500 后重试 CREATED_AFTER_RETRY |
| G7 人工字段保护 | PASS | 人工备注/优先级在更新后保留 |
| G8 本地不变 | PASS | A 层指纹 `02e86f62…` 前后一致，1254 资产 |
| G9 查询零写入 | PASS | 查询期间 API 写请求 0 |

模拟 API 成功只证明控制流可行，**不代表**真实飞书集成已成功。

## 10. 实际实现范围与后续验收

本轮已做：能力审计、八表 + 仪表盘设计、字段来源与授权矩阵、适配器接口设计、Obscura 安全预览、隔离 PoC、交付文档与两份机器可读样例。

本轮未做（明确边界）：真实飞书应用/凭据配置、真实 API 调用、适配器生产代码、真实知识库写入、beta.4、P3、Rust 解析器、通用网页爬虫、原采集扩展。

后续验收（待用户提供配置与授权后另开轮次）：真实 Bitable 建表与 Schema 校验 → 单项目预览 → 单项目同步 → 幂等重跑 → 增量 → 失败重试 → 人工字段保护 → 本地零写入与查询零网络写入 → 真实 Obscura 安全同步（仍不得上传受限内容）。

## 11. 网站网址扩展

第一版自动研究范围仍为 SourceLore 已支持的 GitHub 仓库。技术文档、官网等资源类型预留统一来源身份与适配器接口；未具备正式采集能力的普通网址只登记为待研究资源，不得声称已完成知识生产。本轮不开发通用网页爬虫。

## 12. 风险与未解决问题

- **凭据缺失**：无 App ID/Secret、无空间 ID、无飞书 API 权限，真实集成无法启动；需用户提供并经 Vault 保存。
- **宿主能力缺口**：OpenBot 无飞书 MCP/agent/skill；需决定用 HTTP 调用 Bitable API 还是新增 MCP 服务器，本轮未定。
- **受限数据风险**：35 条命题全部 DENY，任何放宽都可能泄露未授权内容；字段级门禁与受限 token 扫描必须在生产实现中强制。
- **历史来源误标**：`SYNTHETIC_FIXTURE` 误标按既有技术债务保留，本轮不改、不升级来源。
- **通用网址采集**：未具备，预留接口但不实现。
- **模拟 ≠ 真实**：PoC 全绿不构成真实飞书成功证据。
- **用户自有改动**：工程源 `skill/sourcelore/SKILL.md` 有用户修改，本轮未覆盖；将来同步 Skill 时必须保留。

## 13. 本轮写入清单

- 新增：`progress/EXT-FEISHU-01-INTEGRATION-DESIGN.md`、`progress/ext-feishu-schema.json`、`progress/ext-feishu-sync-preview.json`。
- scratch：`feishu_poc.py` 等临时验证文件。
- 真实知识库：**零写入**（A 层指纹与资产数不变）。
- 真实飞书：**零发送**。凭据/系统配置：**未创建**。
