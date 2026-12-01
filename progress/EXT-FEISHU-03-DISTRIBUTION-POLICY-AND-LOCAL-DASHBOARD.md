# EXT-FEISHU-03 · 三级分发策略 + 本地总览看板（零飞书 AI 额度）

**日期**：2026-12-01
**性质**：真实实现 + 真实飞书 API 往返验证（非模拟）
**前置**：EXT-FEISHU-02（授权位改到 evidence 层、33 条已授权）
**结论速览**：分发决策从"逐条人工点"变成代码规则；飞书两张空表（研究与维护任务、同步与操作日志）
已写入真实数据；总览看板改由本地 stdlib 生成，**不消耗任何飞书 AI 额度**。

---

## 1. 为什么要做这件事

| 问题 | 事实依据 |
|---|---|
| 飞书侧仪表盘只能靠 AI 搭建，AI 要额度 | 租户提示「AI 额度已用尽」；官方帮助中心确认侧边栏 AI（含仪表盘生成/高级图表生成）**按实际 token 计费** |
| 官方 API 无从零创建仪表盘/图表 | `POST /bitable/v1/apps/{app}/dashboards` 对 tenant_access_token 与 user_access_token **均返回 404（HTML 页，路由不存在）**；权限清单里没有任何 chart scope |
| Base AI 不能换模型（不能 BYOM） | 侧边栏「模式」里只有「深度思考」开关，**没有模型选择项** |
| 逐条人工授权不可持续 | EXT-FEISHU-02 的 33 条授权是人工点的，没有规则、没有审计、无法复现 |

所以：
1. **决策规则化** → `src/integrations/distribution_policy.py`
2. **看板本地化** → `src/integrations/dashboard_render.py` + `tools/knowledge_dashboard.py`
3. **审计可复现** → 飞书新增档位/计数字段 + 审计视图 + `feishu audit` 对账

---

## 2. 三级分发策略（`distribution-policy/1`）

纯函数、无网络、无副作用、**fail-closed**（拿不准就不发）。

| 档位 | 命中条件 | 正文 | 依据 |
|---|---|---|---|
| `public` 公开分发 | `source_category ∈ {source_code_evidence, source_literal}` | `copy_permitted=true` 时随附 | 源码可直接复核，证据等级最高 |
| `org_internal` 组织内 | `source_category ∈ {documentation_self_report, config_declaration, derived, other}` | `distribution_allowed` 且 `copy_permitted` 时随附 | 文档只能证明「文档这么说」 |
| `deny` 不分发 | `source_category ∈ {unverified, speculation}`、未归类、字段缺失，或 `support_level` 明确不支持 | 永不随附，写 `NOT_SYNCED_DENY` | 未验证内容一旦外发就是错误知识扩散 |

补充规则：
- `source_code_evidence` 但 `verification_status ∈ {insufficient_evidence, unverified, contradicted, rejected}` **且零证据引用** → 降级 `org_internal`（自相矛盾，不许公开）
- 待办自动生成：`deny` → `verify_evidence`；`public` 却证据不足 → `verify_evidence`；可发但授权位没开 → `recheck_distribution`
- **人工只改授权位（`distribution_allowed` / `copy_permitted`），不改档位**——档位是代码事实

### 真实数据上的判定结果（35 条当前视图命题）

```
tiers          = {public: 0, org_internal: 33, deny: 2}
body_allowed   = 33        body_denied = 2
pending_tasks  = 2         (verify_evidence)
reasons:
  33  source_category=documentation_self_report 属自述类，限组织内；verification_status=insufficient_evidence（待补证据）
   2  source_category=unverified 属永不外发清单
```

与 EXT-FEISHU-02 的人工授权结果**逐条一致**（33 允许 / 2 拒绝），证明规则不是拍脑袋。

---

## 3. 飞书侧结构变更（真实 API 往返）

`tools/feishu_policy_migration.py`（默认 dry-run，`--apply` 才写）。实测写入结果：

| 表 | 新字段 | field_id | 类型 |
|---|---|---|---|
| 技术语义知识库 | `SL_distribution_tier` | `fldsPWAp8x` | 单选 public/org_internal/deny |
| 技术语义知识库 | `SL_policy_reason` | `fldYJsHGsj` | 文本（判定理由，可审计） |
| 同步与操作日志 | `SL_created_count` | `fldBOvfMXI` | 数字 |
| 同步与操作日志 | `SL_updated_count` | `fldpWGcE9K` | 数字 |
| 同步与操作日志 | `SL_denied_count` | `fldiyf2hvi` | 数字 |
| 同步与操作日志 | `SL_policy_version` | `fldj96cDhQ` | 文本 |

审计视图：`分发审计（deny 优先）` = `vewvFFOBcI`（技术语义知识库）

### API 实测坑（新增结论）

1. **视图排序只能用 `PATCH`**：
   `PUT /bitable/v1/apps/{app}/tables/{tid}/views/{vid}` → **404 page not found**；
   `PATCH` 同路径 → `{"code":0,"msg":"success"}`。响应体不回显 sort 字段，需 GET 复查。
2. **`adapter.list_records()` 只返回 items 列表**，不含 `has_more`/`page_token`；
   需要分页时必须直接调 `_request("GET", .../records, params=...)`（已封装 `feishu_cli._iter_records`）。
3. **写不存在的字段会让整条记录失败**，所以 `FeishuSyncer._prune()` 先按线上实际字段裁剪，
   保证"先跑同步、后跑迁移"也不会炸（向后兼容）。
4. `SL_time` 是 `created_time`、`备注_人工`/`责任人_人工` 是 HUMAN 字段——**代码一律不写**。

---

## 4. 同步结果（真实一轮全量）

```
feishu sync → ok=true, write_requests=70, errors=[]
summary: projects=6  snapshots=6  propositions=35  tasks=2  audit_rows=15
         tiers={deny:2, org_internal:33, public:0}  body_allowed=33  retry_count=0
```

落库后按 API 复核（分页读全表）：

| 表 | 之前 | 现在 |
|---|---|---|
| 技术语义知识库 | 35 条（无档位字段） | 35 条，`tier={org_internal:33, deny:2}`，正文长度 85–144 字（授权条目） |
| 研究与维护任务 | **0 条** | **2 条**（`verify_evidence:SL-SEM-74f9d1903e…`、`…d79455a400…`，status=pending） |
| 同步与操作日志 | **0 条** | **15 条**（每操作 × 每仓库一行，含 created/updated/denied 计数与策略版本） |

`feishu audit` 对账：**local_total=35，remote_total=35，diff_count=0**
（检查项：飞书缺条目 / deny 条目是否泄露正文 / 允许条目是否仍是占位符 / 档位是否漂移）

---

## 5. 本地总览看板（方案 B）

**产物**：`<data_root>/派生视图/dashboard/index.html`（自包含，约 26 KB）+ `dashboard-metrics.json`

- 纯 stdlib，**内联 CSS + 内联 SVG**，无 CDN、无 JS 依赖，离线可开
- 深浅色随系统（`prefers-color-scheme`），配色顺序固定 → 两次生成像素级一致
- 生成入口三选一：
  ```
  python3 tools/knowledge_dashboard.py                 # 独立工具（cron 用这个）
  python3 tools/knowledge_dashboard.py --check         # 只校验，不落盘
  sourcelore feishu dashboard [--out DIR]              # 走正式 CLI
  ```

### 看板内容（全部来自正式 CLI 只读）

| 区块 | 内容 | 真实值 |
|---|---|---|
| KPI ×9 | 项目/命题/已授权/不分发/待办/事实/声明/裁决/快照 | 6 / 35 / 33 / 2 / 2 / 1065 / 46 / 44 / 6 |
| 分发档位·按项目 | 三档堆叠条 | org_internal 33 + deny 2 |
| 授权漏斗 | 命题→可发→已授权→可公开 | 35 → 33 → 33 → 0 |
| 来源类别 | 环形图 | documentation_self_report 33，unverified 2 |
| 知识类型 | 横条 | architecture 8，api_surface 6，design_rationale 6… |
| 各项目命题/事实 | 横条 | obscura 35 命题；local 607 事实，preact 278… |
| 证据引用分布 | 柱状 | 1 条证据 31，2+ 条 4 |
| 验证/覆盖状态 | 横条 | insufficient_evidence 35，PARTIALLY_ANSWERABLE 35 |
| 策略规则表 | 当前生效规则 + 版本 | distribution-policy/1 |
| 判定理由分布 | 审计用 | 2 类理由 |
| 待办队列 | 策略自动生成 | 2 项 verify_evidence |
| 命题索引 | deny 优先，仅元数据 | 35 行 |
| 投影层状态 | app_token/表数/phase | QrSabNGv…，8 张表，DONE |

### 合规红线（与 `ext-feishu-schema.json` 的 `dashboard.note` 一致）

> 仪表盘只展示管理元数据与计数，不展示受限命题正文 / 证据原文。

`tests/integrations/test_dashboard_render.py` 用哨兵字符串把它变成**可执行断言**：

- `test_no_body_text_in_html` / `test_no_evidence_path_in_html`
- `test_no_body_text_in_metrics_json`（JSON 侧同样不得泄露）
- `test_metrics_json_has_no_proposition_field`（索引里根本没有 `proposition`/`limitations` 键）

另测：零网络、无外链资源、空数据集不崩、读单仓库失败被隔离、输出确定性（两次 JSON 相同）。

---

## 6. 测试与回归

```
tests/integrations/test_distribution_policy.py   Ran 22 tests  OK
tests/integrations/test_dashboard_render.py      Ran 19 tests  OK
tests/integrations/test_sync_pipeline_new_repo.py Ran 9 tests  OK   （端到端仿真，见 §8）
```

修掉的一个真 bug：`DENY_SUPPORT_LEVEL` 原本写成大写枚举，而数据侧统一小写比对，
导致 `support_level=UNSUPPORTED` 没被 deny（测试 `test_unsupported_level_denied_even_with_good_source` 抓到）。

---

## 7. 已知边界

1. **档位字段是新加的**，历史 35 条记录在迁移前没有 tier；本轮 sync 已全量回填。
2. `public` 档当前为 0：本知识库的命题全部来自文档/配置自述或未验证，**没有一条是源码级证据**。
   这不是缺陷，是事实——要出现 public，需要生成 `source_code_evidence` 类命题。
3. 35 条命题的 `verification_status` 全是 `insufficient_evidence`：证据引用有 1–2 条，
   但裁决层没给"充分"。看板把它作为待补证据的总量指标展示。
4. 飞书侧那个空壳仪表盘 `blkMkynLN6LFl9Cz`（名字就叫「仪表盘」）**无法用 API 删除**
   （`DELETE /dashboards/{id}` → 404），只能界面手动删。
5. 本地看板是静态快照，由每日 cron（`sourcelore-daily`，`30 7 * * *`）重跑刷新；
   手动刷新：`python3 tools/knowledge_dashboard.py` 或 `sourcelore feishu dashboard`。

---

## 8. 端到端验收：新加一个 GitHub 项目，飞书会不会跟着长（2026-12-01）

结论：**会，但只到「项目行」那一层**。链路上的三步是独立的，cron 只做最后一步投影：

| 步骤 | 命令 | 谁做 | 飞书效果 |
|---|---|---|---|
| 1 采集 | `sourcelore analyze <url>` | 加项目的 AI | 项目知识总库 +1 行、项目版本与快照 +N 行 |
| 2 语义生产 | `semantic-evidence` → `semantic-produce` | 研究的那个 AI | 技术语义知识库 +N 行（带档位） |
| 3 投影 | `feishu sync` / 每日 07:30 cron | 程序 | 上面两类的实际写入 + 待办 + 审计 |

只做第 1 步的项目，会以 **零命题** 出现在飞书里。现在每日摘要会把这种情况直接报出来：

```
⚠ 有 5 个仓库登记了但零语义命题（需 semantic-produce）：Tobi1chi/arch-grower、…
命题覆盖：1/6 个仓库有语义命题 · 公开 0 / 组织内 33 / 不分发 2
```

仿真验证（`tests/integrations/test_sync_pipeline_new_repo.py`，内存假飞书、零网络）：
新仓库 → 项目/快照/命题/待办/审计全部 `CREATED`，`SL_semantic_count` 回写正确；
再跑一轮 → 全 `UPDATED`、记录数不变；表超过一页（120 条）→ 不重复。

### 8.1 修掉的分页幂等坑（真问题）

`upsert` 原先用 `list_records()` 取现存记录，而该接口**只返回第一页**（默认页大小）。
35 条时侥幸没爆，一旦单表超过一页，后面的记录就看不见 → 每轮同步重复新建。
同时它每条记录都重扫一遍表（O(n²) 读），一轮全量要 6–8 分钟。

改法（`feishu_bitable_adapter.py`）：

- 新增 `list_all_records()`：`page_size=500` + `page_token` 分页扫全表；
- 新增 `_identity_index()`：每轮同步每表只扫一次，建 `{身份值: record_id}` 索引并缓存；
  本轮新建的记录也即时入索引，避免同轮重复建；
- `run_full_sync()` 开头调 `reset_identity_index()`，保证上一轮新建的这轮能扫到；
- 匹配依据是 `fields[identity_field]` 的真实值（`unique_key` 只当幂等 token）。

实测：一轮全量同步 **~6–8 分钟 → 135 秒**，写请求仍是 70、`errors=0`；
4 轮同步后飞书侧仍为 6 项目 / 35 命题 / 命题 id 去重 35/35，无重复。

### 8.2 审计日志增长

`同步与操作日志` 是 append-only，每轮 +15 行（4 轮 = 60 行）。这是设计如此（可回溯每一次投影），
但长期会涨到千行量级——若觉得吵，可加一个按 `SL_sync_id` 日期保留 N 天的清理步（未做）。
