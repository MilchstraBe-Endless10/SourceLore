# P2-D4-C2 · 语义证据包入口与绑定校验验收

## 基准与边界

- 基准提交：`2d6524e`（P2-D4 交付提交），版本保持 `0.1.0-beta.3`，未创建 beta.4。
- 本轮新增：正式宿主可读证据包入口 `semantic-evidence`、`semantic-produce` 的可选 `--packet-id` 绑定校验、三处 SKILL.md 的工程源/安装态最小指引。
- 真实知识库保持只读：`semantic_proposition` 仍为 `0`，A 层资产指纹与 CAS 内容未变；本轮未写入真库、未 UPDATE A 层、未提高分发权限。
- 未使用手写候选数据冒充真实宿主模型研究成果；未模拟宿主已调用；真实宿主生产留待用户随后验收。

## 缺口与修复

D4-C 调研确认：`_evidence_packet` 只在 `semantic_pipeline.produce` 内部，CLI 无独立证据包导出入口，宿主无法在不落库的前提下先审证据。C2 补齐：

- `src/semantic_knowledge/semantic_evidence.py`（新增）：`PACKET_SCHEMA_VERSION = semantic-evidence/1`。复用 `SI.query_sections` 与 `semantic_pipeline._evidence_packet`，导出与落库逐项同序、同下标的证据包；稳定 `packet_id` 绑定仓库 ID、Commit、主题、`limit` 与证据内容；`section_id`/Blob OID/内容哈希/字节区间/Fact 引用齐全。
- `src/skill_interface/cli.py`：新增 `semantic-evidence` 子命令；`semantic-produce` 新增可选 `--packet-id`，落库前重算比对。

## 授权与可信传递

- Obscura 正文证据全部 `copy_permitted=false`、`distribution_allowed=false`；证据包原样透传，授权只降不升。
- 默认只出定位与 Fact 引用，**不导出受限正文**；`--include-restricted` 才带出正文，且不改授权标志，分发责任由调用方承担。
- 历史 `SYNTHETIC_FIXTURE` 来源按原样继承，不升级、不洗白；不新增来源纠正存储机制（保留 `ASSET_TYPES` 无裁决类型的技术债务）。

## 端到端验收（隔离副本，正式 launcher，无 `SOURCELORE_PROJECT_ROOT` 覆盖数据）

| 门 | 检查 | 结果 |
|---|---|---|
| 1 | 证据包结构与稳定指纹 | 5 条证据、下标/引用完整、`packet_id` 为 64 位指纹、零网络零写入 |
| 2 | 授权透传 | 受限证据不出正文、授权标志不被升级、整体 DENY |
| 3 | Fact 引用保留 | 证据含 Fact 引用 |
| 4 | `--include-restricted` | 带出正文，授权标志仍为 false |
| 5 | 绑定校验正反例 | 正确通过；错仓库/错主题/错版本/错 limit 全部拒绝 |
| 6 | 内容变化失效 | 修改证据所指 section 的字节区间后 `packet_id` 变化，还原后一致 |
| 7 | 下标越界 | 越界下标被丢弃，合法下标通过 |
| 8 | 真库只读 | 真库 A 层指纹与数量不变、`semantic=0` |
| 9 | 未传 packet-id | 校验跳过，不阻断既有 `semantic-produce` 流程 |
| 10 | CLI 端到端 | 正确 `--packet-id` 正常落库；错误指纹返回 `PACKET_BINDING_FAILED` |
| 11 | 幂等 | 重复落库 `PRODUCED` → `IDEMPOTENT_ALREADY_PRESENT`，数量不增 |
| 12 | Rust 源码问题 | 证据召回不足时如实降级，不伪造源码实现结论 |

## 专项与全量回归

- 专项测试：`tests/skill_interface/test_c2_semantic_evidence.py`，9/9 PASS，RC=0。
- 全量回归：逐文件执行全部 `test_*.py`（脚本式模块级 `sys.exit`，不走 `unittest discover`）。安装态 SKILL.md 同步、补齐回归库数据后最终 **126/127 PASS，1 FAIL**。唯一 FAIL 为 `test_knowledge_answer` 的 `'Install' not found in '技术栈与清单'`——在干净基线 `2d6524e` 用同一数据根同样失败，属测试 fixture 与真实数据口径差异，非本轮引入；C2 未引入任何新回归失败。
- 交付后复核（真实数据根 `SourceLore_Data/kb.db`，逐文件 127 个 `test_*.py`，宽 `PYTHONPATH` 覆盖 `src/` 及一级子目录）：**127/127 PASS，0 FAIL**。单独复跑 `test_knowledge_answer`（带/不带 `SOURCELORE_PROJECT_ROOT` 两种环境）均为 8/8 PASS。上条 1 FAIL 仅在另一套回归数据根口径下复现，与本轮改动无关。

## SKILL.md 三处核对

- 工程源与安装态：原先 md5 一致但缺语义命令；本轮各加三行命令表格与一条纪律（规则 30），说明 `semantic-evidence → semantic-produce → semantic-query`、先看证据包、绑定校验与授权透传。
- hermes 超集：用户累积版本，含 `semantic-produce` 与规则 37/38；本轮**未覆盖、未回退**，保持原样。

## 交付停止边界

交付后停止，等待用户以真实宿主执行语义知识生产并在新会话验收。不进入 P3、不发布 beta.4、不重新采集 Obscura、不批量修改历史知识。
