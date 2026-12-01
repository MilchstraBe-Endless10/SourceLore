# 飞书 Bitable 真实 API 契约实测记录

**性质**：真实飞书 API 往返验证，非模拟。所有结论均来自实际 HTTP 响应或官方权威源。
**环境**：企业自建应用 `cli_ab842f1d82f89d17`，已发布版本 1.0.3，目标多维表格 `QrSabNGv…`。
**用途**：修正 A 阶段基于文档推断、与真实 API 不一致的实现细节。

---

## 1. 权限 Scope 真实名称体系是 `base:*`，不是 `bitable:*`

A 阶段设计文档假设存在 `bitable:table` / `bitable:field` / `bitable:record` / `bitable:view` 等权限名。
**实测：这些名称在权限列表里不存在**，勾选会失败。

实际有效的权限名（逐个实测确认）：

| 能力 | 真实 Scope |
|---|---|
| 创建多维表格 | `base:app:create` |
| 读多维表格信息 | `base:app:read` |
| 更新多维表格 | `base:app:update` |
| 复制多维表格 | `base:app:copy` |
| 建表 | `base:table:create` |
| 读表 | `base:table:read` |
| 更新表 | `base:table:update` |
| 删表 | `base:table:delete` |
| 建字段 | `base:field:create` |
| 读字段 | `base:field:read` |
| 更新字段 | `base:field:update` |
| 删字段 | `base:field:delete` |
| 建记录 | `base:record:create` |
| 读记录 | `base:record:read` |
| 更新记录 | `base:record:update` |
| 删记录 | `base:record:delete` |
| 条件检索记录 | `base:record:retrieve` |
| 读视图 | `base:view:read` |
| **写视图**（建/改/删） | `base:view:write_only` |
| 读仪表盘 | `base:dashboard:read` |
| 复制仪表盘 | `base:dashboard:copy` |
| 协作者列表 | `base:collaborator:read` |
| 删除云文档 | `space:document:delete` |

**例外**：`bitable:app` 与 `bitable:app:readonly` 是真实存在的（旧体系兼容），但只覆盖「查看、评论、编辑和管理多维表格」这一整包权限。

**教训**：实现时不能按「资源类型 → scope」推断命名；必须以权限列表实际可选项为准。

---

## 2. 单选/多选字段的 `property` 必须是 `{"options": [...]}`

**错误写法**（报 `1254001 WrongRequestBody` 或 `800074082`）：
```json
{"field_name": "SL_state", "type": 3, "property": [{"name": "A"}]}
```

**正确写法**：
```json
{"field_name": "SL_state", "type": 3, "property": {"options": [{"name": "A"}]}}
```

**空选项会报错**（`800074082 SingleSelect field property's options is not an array`）。
处理策略：无预定义选项的单选字段降级为文本字段（`type: 1`），避免建表失败。

实测确认有效、且可在 `create_table` 时一并创建的字段类型：

| 类型 | type 值 | 建表时可用 |
|---|---|---|
| 文本 | 1 | ✓ |
| 数字 | 2 | ✓ |
| 单选 | 3 | ✓（须带 `property.options`） |
| 多选 | 4 | ✓ |
| 日期 | 5 | ✓ |
| 复选框 | 7 | ✓ |
| 超链接 | 15 | ✓ |
| 创建时间 | 1001 | ✓ |
| 最后修改时间 | 1002 | ✓ |
| **双向关联** | 21 | ✗ 必须建表后单独创建 |

---

## 3. 关联字段 `property` 只接受 `table_id` + `multiple`

**错误写法**（报 `1254092 DuplexLinkFieldPropertyError`）：
```json
{"table_id": "tblXXX", "multiple": true, "bind_primary_field_id": "SL_repository_id"}
```

**正确写法**：
```json
{"table_id": "tblXXX", "multiple": true}
```

`bind_primary_field_id` 不被接受。飞书会在响应里自动回填 `back_field_id` / `back_field_name` 建立反向字段。

单向关联（type 18）同样只接受 `table_id` + `multiple`。

---

## 4. 视图 `view_type` 必须是字符串，不是数字

**错误写法**（报 `99992402 field validation failed`）：
```json
{"view_name": "全部项目", "view_type": 1}
```

**正确写法**：
```json
{"view_name": "全部项目", "view_type": "grid"}
```

有效值：`grid`、`kanban`、`gallery`、`form`。

**权限前置**：创建视图需要 `base:view:write_only`。仅有 `base:view:read` 时报
`99991672 Access denied. One of the following scopes is required: [bitable:app, base:view:write_only]`。

---

## 5. 权限变更必须发布新版本才生效

修改权限 Scope 后，立即用 `tenant_access_token` 调用对应 API 仍会报权限不足。
**必须在「版本管理与发布」创建新版本并发布**，新权限才对 tenant token 生效。

实测：加 `base:view:write_only` 后未发布 → 视图创建仍报 `99991672`；
发布 1.0.2 后 → 视图创建返回 `code:0`。

---

## 6. 仪表盘没有创建 API（关键结论）

用户要求「用 `base:dashboard:create` 做仪表盘」。实测结论：**该权限存在，但没有对应的 API 端点。**

验证矩阵：

| 验证方式 | 结果 |
|---|---|
| `POST /bitable/v1/apps/{app_token}/dashboards` | HTTP 404 |
| 同上，body 换成 `{"dashboard": {...}}` | HTTP 404 |
| `POST /bitable/v1/apps/{app_token}/blocks`（block_type=dashboard） | HTTP 404 |
| `POST /bitable/v1/apps/{app_token}/dashboards/create` | HTTP 404 |
| 官方文档 `/document/server-docs/docs/bitable-v1/app-dashboard/create` | 页面不存在（The documentation could not be found） |
| **官方 Python SDK `lark_oapi/api/bitable/v1/resource/app_dashboard.py`** | **只有 `copy` 和 `list` 两个方法** |
| 官方 API 列表（bitable-overview） | 仪表盘仅「复制仪表盘」「列出仪表盘」 |

可用的仪表盘 API 只有两个：

| 方法 | 端点 | 所需权限 |
|---|---|---|
| 列出仪表盘 | `GET /open-apis/bitable/v1/apps/:app_token/dashboards` | `base:dashboard:read` 或 `bitable:app` |
| 复制仪表盘 | `POST /open-apis/bitable/v1/apps/:app_token/dashboards/:block_id/copy` | `base:dashboard:copy` 或 `bitable:app` |

**结论**：`base:dashboard:create` 只对飞书网页控制台 UI 生效，不对 OpenAPI 生效。
自动化创建仪表盘在官方 API 层面不可能实现，必须先在 UI 里存在一个仪表盘，才能用 `copy` 复制。

**UI 自动化也走不通**：飞书多维表格前端使用 canvas 渲染，CDP 的 DOM 选择器和坐标点击都无法命中内部控件——实测点击「新建」后无任何 XHR 发出（已挂 hook 捕获，0 条记录）。

**可行路径**：用户在飞书网页版手工建一个空仪表盘（约 30 秒），提供 `block_id`，之后可用 `copy` 接口自动化复制。

---

## 7. 数据表/仪表盘数量上限

官方文档明确：单个多维表格内「数据表 + 仪表盘」合计最多 100 个；字段最多 300 个（公式字段最多 100）；视图最多 200；记录上限按租户而定。

当前知识管理中心占用：9 张数据表（8 业务 + 1 飞书默认空表），远低于上限。

---

## 8. 批量记录上限

单次 `batch_create` / `batch_update` 最多 1000 条；响应是全成功或全失败，不存在部分成功。
`update` 只覆盖传入字段，未传字段保持原值——这是「保留人工维护字段」的实现基础。

---

## 9. 本机实际贯通结果

| 项 | 实测值 |
|---|---|
| 自建应用 | `cli_ab842f1d82f89d17`，已发布 1.0.3 |
| 多维表格 | `QrSabNGv7a4Bgtsnr3Jc8s0wnZg` |
| 业务数据表 | 8 / 8 |
| 字段总数 | 97 |
| 视图总数 | 23 |
| 关联字段 | 29 |
| 记录总数 | 47（项目 6 + 快照 6 + 命题 35） |
| 仪表盘 | 0（无 create API） |

---

## 10. 未验证项

- 仪表盘 `copy` 接口的真实往返（当前无源仪表盘可复制）
- 高级权限（`base:role:*`）与非破坏性 Schema 升级的真实行为
- 限流阈值（官方标称 20 次/秒读、10 次/秒写，未压测）
- 跨租户行为
