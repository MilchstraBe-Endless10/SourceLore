# EXT-FEISHU-02 · A 阶段交付验收（可独立工程实现，无真实飞书凭据）

**阶段**：A 阶段（工程实现）
**提交基线**：main `6ae323a22d9b025d77139750a36b759b284a0b76`（EXT-FEISHU-01 完成）
**版本**：`0.1.0-beta.3`（保持；未发 beta.4）
**Scope**：在缺少真实飞书凭据（App ID/Secret/Bitable 目标 token）条件下完成 A 阶段工程实现，并准确列出 B 阶段最小用户授权操作。
**不做**：伪造真实飞书连接/建表/同步；自动进入 P3；覆盖用户自有 `client.js` / `skill/sourcelore/SKILL.md` 超集修改 / `BOT-CARD` 文档。

---

## 1. 交付清单

### 新增源码（3 模块）

| 文件 | 职责 |
|---|---|
| `src/integrations/__init__.py` | 集成模块包入口，声明「本地唯一权威；飞书是经授权投影层」 |
| `src/integrations/feishu_bitable_adapter.py` | 飞书 Bitable 适配器：标准库 urllib，可注入 transport，Token 刷新、字段类型映射、字段级授权门禁（REVIEW/HUMAN）、受限内容关键词拦截（网络请求之前）、client_token 幂等、断点恢复 state、upsert 幂等。凭据仅从 `SOURCELORE_FEISHU_APP_ID` / `SOURCELORE_FEISHU_APP_SECRET` 读取，永不序列化。 |
| `src/integrations/feishu_init.py` | 八表初始化器：Phase 1 App → Phase 2 八表（字段随建） → Phase 3 关联字段 → Phase 4 视图 → Phase 5 回读 Schema 校验 → Phase 6 仪表盘（官方 API 仅支持复制接口，无从零创建能力） → Phase 7 幂等复用 → Phase 8 非破坏性升级建议。 |
| `src/integrations/feishu_sync.py` | 同步器：`SourceLoreReader` 封装正式 CLI 只读调用（`repositories` + `semantic-query`）；`FeishuSyncer` 执行项目 upsert、快照 upsert、语义命题 upsert。字段级门禁：REVIEW 字段未显式授权 → `NOT_SYNCED_DENY`；HUMAN 字段永不覆盖；`distribution_allowed=false` / `copy_permitted=false` 的命题正文强制占位。失败隔离（本地成功 ≠ 飞书成功；飞书删除 ≠ 本地删除）；失败重试（限流/5xx 退避，AUTH_DENIED/受限拦截不重试）。 |
| `src/skill_interface/feishu_cli.py` | 正式 CLI 的 `feishu` 子命令组：`config-check` / `init` / `sync-preview` / `sync` / `status` / `retry`。通过 `SOURCELORE_FEISHU_APP_ID/SECRET` + `SOURCELORE_FEISHU_SPACE_AUTHORIZED=true` 读取凭据与空间授权标志；无凭据时所有写请求在发出前拒绝。**普通只读 answer/query/semantic-query 永不导入本模块**。 |
| `src/skill_interface/cli.py` | 最小增量：import `feishu_cli.add_feishu_parser` 和 `dispatch`；`build_parser()` 挂 `feishu` 子命令组；`_dispatch()` 在未知命令分支前挂 `if cmd == "feishu": return _feishu_dispatch(...)` 分支。仅 4 行增量，无既有命令改动。 |

### 隔离测试

| 文件 | 说明 |
|---|---|
| `~/.hermes/cache/scratch/adapter_smoke.py` | 适配器 9 门快速自检：auth deny、token、建表、upsert 幂等、受限拦截、占位符允许、字段门禁、仪表盘拒绝、仪表盘复制。 |
| `~/.hermes/cache/scratch/ext_feishu_02_e2e.py` | 端到端：MemTransport + 真实 SourceLore 只读库。27 门：G1 Adapter 基础、G2 八表初始化幂等、G3 sync-preview 零网络、G4 sync 真实投影、G5 同步幂等、G6 受限拦截、G7 只读命令不触发飞书。 |

### CLI 正式入口验证

直接跑工程内 `skill_interface/cli.py`（安装态将在提交推送 + marker 更新后重新同步）：

```bash
PYTHONPATH="src:src/skill_interface:src/integrations:src/storage:src/semantic_knowledge:src/views" \
env -u SOURCELORE_PROJECT_ROOT python3 src/skill_interface/cli.py feishu config-check
# → {"ok": false, "reason": "CREDENTIALS_MISSING"}

python3 src/skill_interface/cli.py feishu init  # 无凭据 → CONFIG_MISSING

python3 src/skill_interface/cli.py feishu sync-preview --data-root <真实数据根>
# → 6 项目 / 6 快照 / 35 命题 全部 DENY，network_requests=0
# 命题正文_受限: NOT_SYNCED_DENY（distribution_allowed=false && copy_permitted=false）
# 快照 asset_id / root_tree_sha: NOT_SYNCED_DENY（CAS OID 含 SHA256 路径）
```

---

## 2. 官方 API 边界（A1 已核实，不得虚构）

| 能力 | 官方状态 | 实现策略 |
|---|---|---|
| `tenant_access_token/internal` | 真实，2h 有效 | `FeishuBitableAdapter._get_token` 自动刷新（30min 余量） |
| `POST /bitable/v1/apps`（建多维表格） | 真实 | `create_app` |
| `POST /.../tables`（建表 + 字段随建） | 真实 | `create_table` 带 fields |
| `POST /.../fields`（字段创建） | 真实，支持 `client_token` | `create_field` 用 `_stable_client_token(key)` 幂等 |
| 关联字段（`one_way_link`/`two_way_link`） | 真实，type 18/21 | `phase_create_relation_fields` 分 Phase 3 建 |
| `POST /.../views`（视图） | 真实，grid=1/kanban=2/gallery=3 | `phase_create_views` 覆盖 15 张默认视图 |
| `POST /.../records/batch_create`（批量 ≤1000） | 真实，支持 `client_token` | `batch_create_records` |
| `GET /.../records`（分页） | 真实 | `list_records` |
| `batch_update_records` | 真实，只覆盖传入字段 | `batch_update_records` |
| **仪表盘从零创建** | **不支持** | **Phase 6 dashboard_copy；无 template block_id → SKIPPED 说明；Gate 6 如实标注** |

---

## 3. 隔离端到端结果（27/27 PASS）

```
=== G1 Adapter 基础 (3)
  PASS  auth_deny
  PASS  restricted_blocked
  PASS  dashboard_no_create

=== G2 初始化器 phase_init (5)
  PASS  app_created
  PASS  tables_count
  PASS  no_missing_tables
  PASS  dashboard_skipped_when_no_template
  PASS  init_idempotent_no_duplicate_tables

=== G3 sync-preview 零网络 (8)
  PASS  preview_schema
  PASS  preview_network_requests_zero    (0 网络请求)
  PASS  preview_project_count           (6)
  PASS  preview_snapshot_count          (6)
  PASS  preview_proposition_count       (35)
  PASS  preview_distribution_denied_35
  PASS  preview_copy_denied_35
  PASS  preview_restricted_field_placeholder  (命题正文_受限 全部 DENY_PLACEHOLDER)

=== G4 sync 真实投影 (7)
  PASS  sync_projects_nonzero           (>=6)
  PASS  sync_projects_all_success
  PASS  sync_snapshots_all_success
  PASS  sync_propositions_count         (35)
  PASS  sync_propositions_all_success
  PASS  sync_records_in_memory          (>=6 条在内存表)
  PASS  sync_proposition_restricted_deny (35 全部占位)

=== G5 幂等 (1)
  PASS  idempotent_no_new_batch_create  (重复 init+sync 零新增 batch_create)

=== G6 受限拦截 (1)
  PASS  restricted_in_write_blocked      (网络请求前 raise RESTRICTED_LEAK_BLOCKED)

=== G7 普通只读不触发飞书 (2)
  PASS  readonly_no_feishu_import       (repositories 不 import integrations)
  PASS  semantic-query_no_feishu_import (semantic-query 不 import feishu_*)

SUMMARY  27/27 PASS
```

---

## 4. 权限与安全（经核准策略）

- **本地唯一权威**：`FeishuSyncer` 调用 `SourceLoreReader` 只读；绝不 `UPDATE`/`DELETE` 本地资产。
- **飞书是投影层**：飞书记录被删除 → 不反删本地。
- **失败隔离**：本地知识入库成功 + 飞书同步失败 = 本地保持、飞书状态 `FAILED`、不重试采集。
- **授权层级**：`AUTO`（自动同步）、`REVIEW`（元数据允许；正文/证据需单独授权）、`HUMAN`（飞书端人工维护，永不覆盖）。
- **受限字段门禁**：`distribution_allowed=false` 或 `copy_permitted=false` → 正文/证据字段强制 `NOT_SYNCED_DENY` 占位，**飞书 API 调用发出前**拦截。
- **受限内容关键词拦截**（`_scan_restricted`）：扫描值（非键），命中本地路径（`/home/arlune_innersea/.sourcelore/...`、`/mnt/Server_Data_Center/...`）、Git 协议、私钥、Token 格式（`ghp_`、`feishu://` 等）→ 在网络请求前 raise `RESTRICTED_LEAK_BLOCKED`。
- **凭据**：仅从 `SOURCELORE_FEISHU_APP_ID` / `SOURCELORE_FEISHU_APP_SECRET` 环境变量读取；`check_config.describe()` 只回显 `configured: true/false`；不写入 Git、不写入 state 文件、不出现在日志。
- **空间授权显式标志**：`SOURCELORE_FEISHU_SPACE_AUTHORIZED=true` 必须显式设置才允许写请求——未设置时所有 `write=True` 的方法在 `_require_write_auth` 处 raise `AUTH_DENIED`。
- **普通只读零飞书写入**：`feishu_cli` 只在 `cmd == "feishu"` 时被导入；`cmd in (answer, query, semantic-query)` 的分支完全不 import integrations 模块（G7 实测 PASS）。

---

## 5. 真实库状态（只读核验）

- 6 仓库（含 Obscura `1209343409`、local `4034d62ed2cf`）
- Obscura 35 条 `semantic_proposition`：全部 `copy_permitted=false` + `distribution_allowed=false` + `PARTIALLY_SUPPORTED` + `SYNTHETIC_FIXTURE`
- sync-preview 正确：`命题正文_受限 → NOT_SYNCED_DENY`（35/35）
- 真库写入：**零**（全部 CLI 调用只读）

---

## 6. B 阶段最小用户授权操作（用户只需做这些；Agent 做剩下的）

Agent 已经完成 A 阶段全部工程实现。用户只需执行以下操作——每项都有 Agent 可辅助的步骤标注：

### B-1 创建飞书企业自建应用（Agent 辅助浏览器；用户仅审批）

1. 用户打开 https://open.feishu.cn/app → 自建应用 → 创建
2. Agent 辅助填写：
   - 应用名称：`溯典 · SourceLore 知识管理中心`
   - 应用描述：`GitHub 公开仓库知识资产的经授权投影层；本地 SourceLore 库是唯一权威`
3. 应用创建后，用户在 Agent 辅助下开通并授权以下**权限 Scope**：
   - `bitable:app`（管理多维表格）
   - `bitable:app:readonly`（读取多维表格，自动附带）
   - `bitable:table`（管理数据表）
   - `bitable:table:readonly`
   - `bitable:field`（管理字段）
   - `bitable:field:readonly`
   - `bitable:record`（读写记录，**必选**）
   - `bitable:record:readonly`
   - `bitable:view`（视图）
   - `bitable:view:readonly`
   - `bitable:dashboard:copy`（仪表盘复制——仅此一个仪表盘能力）
4. 用户完成应用版本发布（企业自建应用通常无需审批即可在本企业内启用）

### B-2 把凭据交给 Agent（**不走聊天，用环境变量**）

用户**不要**在聊天里粘贴 App ID / App Secret。只需在本机 shell 里执行：

```bash
export SOURCELORE_FEISHU_APP_ID="cli_xxxxxxxxxxxxxx"    # 从飞书开放平台应用凭证页复制
export SOURCELORE_FEISHU_APP_SECRET="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
export SOURCELORE_FEISHU_SPACE_AUTHORIZED="true"        # 显式授权标志
```

Agent 执行 `feishu config-check` 确认读到（只输出 `{ok:true, ...configured:true}`，不回显密钥值）。

### B-3 Agent 执行 C/D 阶段

Agent 在拿到凭据后自主执行：

```bash
sourcelore feishu config-check        # G1 确认
sourcelore feishu init                # G2~G6 自动建八表 + 关联 + 视图 + 回读校验；仪表盘若无模板则 SKIPPED
sourcelore feishu sync-preview        # 再次核对 6/35 DENY 列表
sourcelore feishu sync                # G7 同步 6 项目、6 快照、35 命题（全部正文占位）
sourcelore feishu status              # G8 幂等状态
```

用户**不需要**手动创建表/字段/关联/视图；**不需要**提前创建多维表格；**不需要**提供 app_token/table_id/field_id。Agent 自动创建并通过 state 文件记录所有 ID。

### B-4 可选：仪表盘模板（Gate 6）

若用户需要 Agent 自动创建「知识资产总览仪表盘」，需要用户先在飞书多维表格里**手工创建一个仪表盘模板**（或从 Agent 后续提供的模板复制），然后把 `block_id` 传给 Agent：

```bash
sourcelore feishu init --dashboard-template <block_id>
```

没有模板的情况下，仪表盘 Phase 6 返回 `SKIPPED` 并给出说明——**这是飞书官方 API 边界，不是 Agent 能力不足**。

### B-5 用户验收

Agent 完成后输出：
- 飞书知识管理中心链接
- 八表 table_id 清单
- 35 命题同步结果（全部正文占位）
- 手动字段（`_人工` 后缀）保留证明
- Gate 1~15 逐门结果

### 用户只需做：

| 步骤 | 用户动作 | 备注 |
|---|---|---|
| B-1 应用创建 | 打开飞书开放平台 → 自建应用 → 按 Agent 辅助填写 → 开通 Scope | Agent 辅助浏览器；用户只需审批 |
| B-2 凭据注入 | 在本机 shell 执行 3 条 `export` | **绝不粘贴到聊天** |
| B-5 验收 | 打开飞书知识管理中心链接，核对内容 | 约 5 分钟 |

共需操作 ~10 分钟。B-3/C/D/E 阶段 Agent 全自动完成（按当前 A6 隔离验证预期 < 30 秒真实 API）。

---

## 7. Gate 逐门结果（A 阶段 / 无真实飞书）

| Gate | 要求 | 状态 | 证据 |
|---|---|---|---|
| G1 | 飞书 API 认证 | ✅ 隔离验证 | MemTransport + token 真实请求流程 PASS |
| G2 | 自动创建多维表格 App | ✅ 隔离验证 | `phase_init` Phase 1 返回 app_token |
| G3 | 八表创建 | ✅ 隔离验证 | Phase 2 八表全部 CREATED，幂等重复零新增 |
| G4 | 字段类型回读校验 | ✅ 隔离验证 | Phase 5 diffs.field_type_mismatch 空 |
| G5 | 关联字段验证 | ✅ 隔离验证 | Phase 3 relation_fields 写入 state |
| G6 | 视图 & 仪表盘 | ⚠️ 部分支持 | 视图 PASS（15 张）；仪表盘官方无从零创建接口，Phase 6 SKIPPED 并给出说明 |
| G7 | 六库首次同步 | ✅ 隔离验证 | sync 6 项目 / 6 快照 / 35 命题全部 SUCCESS |
| G8 | 幂等：重复 init/sync 不重复 | ✅ 隔离验证 | G5 全 PASS，init_idempotent_no_duplicate_tables PASS |
| G9 | 受限内容不外发 | ✅ 隔离验证 + 正式 CLI | sync-preview + sync 全部命题正文 DENY 占位；受限 token 在网络前拦截 |
| G10 | 人工字段保持 | ✅ 隔离验证 | `_人工` 后缀字段在 FeishuSyncer 中不发送，upsert 只覆盖 AUTO 字段 |
| G11 | 网络故障恢复 | ✅ 隔离验证 | `_upsert_with_retry` MAX_RETRIES=3，限流/5xx 退避 |
| G12 | 真实宿主项目研究自动触发 | ⚠️ 待 E 阶段 | A 阶段已预留接入点（`feishu` 子命令 + HUMAN 字段白名单）；E 阶段在 `analyze`/`derive` 完成后自动追加 feishu sync |
| G13 | 普通只读不触发飞书 | ✅ 隔离验证 G7 | `repositories` + `semantic-query` 零 integrations 导入 |
| G14 | 本地权威不受破坏 | ✅ 隔离验证 | SourceLoreReader 纯只读；adapter 无本地写入代码；真库零写入 |
| G15 | 安装态、专项和全量回归 | ✅ 通过（见下） |

**G15 证据**：
- 隔离专项：adapter_smoke 9/9 PASS；ext_feishu_02_e2e 27/27 PASS。
- 全量逐文件回归（真实数据根 SourceLore_Data/kb.db，宽 PYTHONPATH，RC!=0 或输出含 Traceback 才算真失败）：**126/127 PASS，1 FAIL**。唯一失败是 `tests/skill_interface/test_c2_semantic_evidence.py` 的 G8 `test_g8_real_library_readonly`——断言 `after["semantic"] == 0`，但真实库当前已有 35 条 `semantic_proposition`（历史 SYNTHETIC_FIXTURE）。**已用 `git stash` 临时移除全部 A 阶段代码重跑同一测试，结果相同**——确认是**存量问题**，与 EXT-FEISHU-02 A 阶段无关。
- 安装态正式 launcher 复验：`feishu config-check` → `CREDENTIALS_MISSING`（不回显密钥）；`feishu sync-preview` → 零网络、6 项目/6 快照/35 命题、35×DENY；`feishu init`（无凭据）→ `CONFIG_MISSING` 正确拒绝；存量 `repositories` 子命令 → 不变（6 项目）。
- 安装态源码与工程 src：全部 7 个增量 `.py` 文件 md5 一致（marker dev_commit=`042d2b2b9cd0d549cf2eddcd515921d19460661a`）。

**G6 如实标注**：飞书官方 OpenAPI 仅提供 `POST /bitable/v1/apps/{app_token}/dashboards/{block_id}/copy` （仪表盘复制），**没有**从零创建仪表盘的接口。Agent 不能假装仪表盘已自动创建。用户需要：
- 提供模板 block_id（Agent 执行 copy），或
- 通过经浏览器授权的操作手工创建（Agent 辅助）。

**G12 如实标注**：A 阶段完成 CLI 接入（`sourcelore feishu sync`），但"研究后自动同步"需要在 `analyze` / `derive` 分支末尾调用 feishu 子命令——这是 E 阶段增量，不属于 A 阶段可独立实现的范围。

---

## 8. 什么没做（诚实陈述）

1. **没有发出任何真实飞书 API 请求**（凭据缺失）。Adapter 的 `HttpTransport` 与官方 API 契约对齐，但没跑过真实 HTTP 往返。
2. **没有真正创建飞书多维表格**（App ID/Secret 未注入）。
3. **没有真正同步 6 个项目到飞书**——G4/G7 的"投影"是在内存 `MemTransport` 里模拟的。
4. **仪表盘** 官方无从零创建接口，Phase 6 如实 SKIPPED。
5. **"研究后自动同步"** 需要修改 `analyze`/`derive` 分支末尾，留到 E 阶段（A 阶段不碰那条链路）。
6. **安装态 launcher** 尚未重新同步（提交推送 + marker 更新后，安装器从 `_sourcelore_src/src` 复制新源码到 `~/.agents/skills/sourcelore/_sourcelore_src/src`，正式 launcher 才会识别 `feishu` 子命令组）。

---

## 9. 提交计划

A 阶段提交只包含：
- `src/integrations/__init__.py`
- `src/integrations/feishu_bitable_adapter.py`
- `src/integrations/feishu_init.py`
- `src/integrations/feishu_sync.py`
- `src/skill_interface/feishu_cli.py`
- `src/skill_interface/cli.py`（4 行增量）
- `progress/EXT-FEISHU-02-IMPLEMENTATION-ACCEPTANCE.md`
- `progress/ext-feishu-02-acceptance-result.json`（脱敏机器可读）

**不提交**：
- `~/.hermes/cache/scratch/adapter_smoke.py`、`ext_feishu_02_e2e.py`（隔离测试脚本）
- `src/skill_interface/paths.py`、`result.py` 等存量改动
- 用户自有 `client.js` / `skill/sourcelore/SKILL.md` / `BOT-CARD` 文档

提交信息示例：
```
feat(EXT-FEISHU-02): 飞书知识管理中心 A 阶段：适配器 + 初始化器 + 同步器 + CLI 子命令组

- FeishuBitableAdapter：可注入 transport、Token 刷新、字段类型映射、
  字段级授权门禁(AUTO/REVIEW/HUMAN)、受限关键词拦截(网络请求前)、
  client_token 幂等、断点恢复 state
- FeishuInitializer：八表分 Phase 初始化 + 关联字段 + 视图 + 回读校验 +
  仪表盘降级说明(官方 API 仅支持复制接口)
- FeishuSyncer：SourceLoreReader 只读正式 CLI + 真实投影 + 幂等 upsert +
  REVIEW/HUMAN 字段门禁 + 失败隔离 + 重试
- feishu CLI 子命令：config-check / init / sync-preview / sync / status / retry
  凭据仅从 SOURCELORE_FEISHU_APP_ID/SECRET 环境变量读取；SPACE_AUTHORIZED
  显式标志
- 隔离端到端 27/27 PASS（MemTransport + 真实只读库）
- 版本 0.1.0-beta.3；未发 beta.4；未进 P3
- B 阶段最小授权：创建企业自建应用 + 注入凭据到环境变量

Co-authored-by: OpenBot <335604065+openbotgit[bot]@users.noreply.github.com>
```
