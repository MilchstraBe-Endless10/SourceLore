# 方案 A · Obscura 语义命题分发授权变更（待批准，尚未执行）

**状态**：⚠️ **未执行**。授权标记保持 `false`，飞书 35 条命题正文仍为 `NOT_SYNCED_DENY`。
**工具**：`scripts/grant_distribution_obscura.py`（已随本次提交入库，支持 `--dry-run / --apply / --rollback / --verify`）
**当前真库状态**：`assets` 1254 条，已授权命题 **0** 条（本轮零写入）

---

## 一、为什么需要你拍板

35 条命题正文之所以没有进飞书，**不是飞书拦截，也不是权限不够**：

| 排查 | 结论 |
|---|---|
| 飞书租户 DLP 规则 | **无**。对照实验：写入中文技术文本返回 `code=0`，回读完整 |
| 权限 Scope 不足 | **无**。写入/回读均已验证通过 |
| 真实原因 | 本地 `src/integrations/feishu_sync.py:225` 的双条件门禁 |

门禁逻辑：
```python
"命题正文_受限": DENY_PLACEHOLDER if not (dist_allowed and copy_ok)
                else prop.get("proposition", ...)
```
35 条全部 `distribution_allowed=false` **且** `copy_permitted=false` → 一律占位。

这**没有飞书侧开关可以开**。要让正文进入飞书，唯一途径是改本地授权标记，而这是知识分发边界，属于你的决策权范围。

---

## 二、改动范围（精确）

### 纳入授权：33 条

条件：`asset_type='semantic_proposition'` + `source_category='documentation_self_report'`

| 主题 | 条数 |
|---|---|
| cdp 请求与导航流程 | 4 |
| dom/css/布局与渲染 | 3 |
| javascript runtime 集成 | 4 |
| mcp 接入与可扩展性 | 4 |
| workspace 与接入接口 | 4 |
| 整体架构与模块协作 | 4 |
| 构建/配置/部署/使用 | 4 |
| 网络与 ssrf 安全 | 3 |
| 项目定位与核心功能 | 3 |
| **合计** | **33** |

### 排除：2 条（不授权）

`source_category='unverified'`，只有清单声明、无源码或文档证据：

| asset_id | 主题 | 内容开头 |
|---|---|---|
| `SL-A-9c293e33e70efa5684a0de89028a7eff` | 项目定位与核心功能 | 【清单声明】据 Cargo.toml,项目依赖 html5ever/markup5ever/sele… |
| `SL-A-b8369e1e4e97945987ac89da8dd68c5c` | 网络与 ssrf 安全 | 【清单声明】据 Cargo.toml,workspace 有十个成员 crate,并排除 vendo… |

工具里有硬编码保护：`--verify` 会断言 `unverified` 类命题的授权数必须为 0，不为 0 即返回非零退出码。

### 字段变更

| 字段 | 变更前 | 变更后 |
|---|---|---|
| `copy_permitted` | `false` | `true` |
| `distribution_allowed` | `false` | `true` |
| `limitations[]` | — | **追加一条**审计说明（保留原有全部条目） |
| 其余所有字段 | — | **不变**（`proposition`/`evidence[]`/`support_level`/`coverage_state`/`source_category`/`commit_sha` 等一律不动） |

---

## 三、写入机制（关键：A 层不可变）

真库有触发器强制保护：
```sql
CREATE TRIGGER assets_no_update BEFORE UPDATE ON assets
  BEGIN SELECT RAISE(ABORT, 'A_LAYER_IMMUTABLE'); END
CREATE TRIGGER assets_no_delete BEFORE DELETE ON assets
  BEGIN SELECT RAISE(ABORT, 'A_LAYER_IMMUTABLE'); END
```

所以工具**不就地修改任何旧资产**，而是走既有的追加式版本路径：

1. 读 `current_view` 指向的当前资产 payload
2. 复制 payload，只改两个授权字段 + 追加一条 limitations
3. 调 `semantic_store.ingest_proposition(store, prop, expected_version=N)`
   → 内部走 `append_asset_and_advance`，写入 `asset_version = N+1` 的新资产
4. `current_view` 指针推进到新版本

**旧版本字节原样躺在 `assets` 表里，永不删除**——这就是回滚的物质基础。

---

## 四、操作命令

```bash
cd "/mnt/Server_Data_Center/Team_Flie(团队文件)/GitHub_Knowledge_Base(Gihub知识库)/SourceLore"
export SOURCELORE_DATA_ROOT="/mnt/Server_Data_Center/Team_Flie(团队文件)/GitHub_Knowledge_Base(Gihub知识库)/SourceLore_Data"

# 1. 预览（默认行为，零写入）
python3 scripts/grant_distribution_obscura.py --dry-run

# 2. 实际授权（只在你说"批准"之后执行）
python3 scripts/grant_distribution_obscura.py --apply
#    → 生成 progress/feishu-grant-manifest.json（含每条 old_asset_id / new_asset_id）

# 3. 回读验证
python3 scripts/grant_distribution_obscura.py --verify

# 4. 回滚（把指针推回旧版本，新版本保留但不再是当前视图）
python3 scripts/grant_distribution_obscura.py --rollback
```

### dry-run 当前实测输出

```json
{
  "mode": "DRY_RUN",
  "repository_id": "1209343409",
  "total_propositions_in_current_view": 35,
  "eligible_for_grant": 33,
  "excluded": {
    "source_category_unverified": 2,
    "reason": "unverified 无证据支撑，不纳入授权"
  },
  "change": {
    "copy_permitted": "false -> true",
    "distribution_allowed": "false -> true",
    "other_fields": "unchanged"
  },
  "write_plan": "append new asset_version, advance current_view pointer (A layer immutable preserved)",
  "network_requests": 0,
  "wrote_assets": 0
}
```

真库侧核对：`assets` 仍 1254 条，`copy_permitted=1` 的命题 0 条——**确认零写入**。

---

## 五、回滚保证

| 项目 | 说明 |
|---|---|
| 回滚命令 | `--rollback`，一条命令 |
| 依据 | `progress/feishu-grant-manifest.json` 的 `old_asset_id` |
| 回滚做了什么 | 只把 `current_view.current_asset_id` 指回旧版本，**不删任何资产** |
| 保护检查 | 回滚前核对指针是否仍指向 `new_asset_id`；若已被其他流程改动，报 `POINTER_MOVED_SINCE_GRANT` 并跳过，不强推 |
| 数据丢失风险 | 无。旧版本资产从未被触及 |
| 幂等 | 二次 `--apply` 对已授权命题返回 `ALREADY_GRANTED` 并跳过 |

---

## 六、授权后的连锁影响

执行 `--apply` 之后，还需要一步才会让正文出现在飞书：

```bash
# 重新同步（sync 会读到新授权状态，正文不再写占位符）
python3 ~/.agents/skills/sourcelore/scripts/sourcelore.py feishu sync
```

预期变化：

| 项 | 授权前 | 授权后 |
|---|---|---|
| 飞书 `命题正文_受限` | 35 条 `NOT_SYNCED_DENY` | 33 条真实正文 + 2 条 `NOT_SYNCED_DENY` |
| `SL_copy_permitted` | 全部 `false` | 33 条 `true` |
| `SL_distribution_allowed` | 全部 `false` | 33 条 `true` |
| 本地资产 | 1254 条 | 1254 + 33 = 1287 条（新增版本，旧版本保留） |

---

## 七、我建议你先确认的三件事

1. **Obscura 的文档内容是否允许对外投影？**
   这 33 条全部来自 Obscura 公开仓库的 markdown 文档（README / Architecture-overview / MCP 使用说明等）。
   Obscura 是 Apache 许可的开源项目，文档本身公开可访问——但要投影到你的企业飞书租户，仍需你确认组织合规。

2. **`documentation_self_report` 这个来源等级你接受吗？**
   这 33 条都是「文档说 X」，不是「源码验证 X」。`support_level` 保持 `PARTIALLY_SUPPORTED`。
   授权只改变分发权限，**不会把支持等级提升为 SUPPORTED**。

3. **要不要连带处理 2 条 `unverified`？**
   我的建议是**不授权**——它们只有 Cargo.toml 清单声明，没有对应证据引用。工具已硬性排除。

---

## 八、备选方案 B（如果 A 你不批准）

不做授权变更，而是**为 Obscura 重新跑一次语义生产**，用源码级证据替换历史 SYNTHETIC_FIXTURE 标记。
工作量更大（需要重新采集 + 生产 + 落库），但产出的命题来源更硬，届时授权判断也更容易。

---

## 九、等你回一句话

- 批 33 条 → 我执行 `--apply` + `--verify` + `feishu sync`，然后给你新回读结果
- 只批部分 → 告诉我哪几个 subject，我加过滤条件
- 不批 → 走方案 B，或保持现状（正文永远占位，飞书只显示元数据）

在你回话之前，授权标记保持 `false`，飞书侧不做任何改动。
