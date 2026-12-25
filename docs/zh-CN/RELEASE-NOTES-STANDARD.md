# SourceLore 发布说明四要素标准

本文规定 SourceLore 每个 GitHub Release 的 body 必须怎么写。它同时约束
Release 页面的发布说明与 `CHANGELOG.md` 的版本条目；发布流程本身见
[RELEASE-PROCESS.md](RELEASE-PROCESS.md)，发布相关交接清单见
[AGENT-HANDOFF.md](AGENT-HANDOFF.md)。

## 为什么需要这个标准

历史上有版本的 Release body 只留下 GitHub 自动生成的 `## What's Changed`
PR 列表，读者无法从 Release 页知道这一版做了什么、优化了什么、改了哪些
东西、是否验证过。发布说明是发行版的组成部分，缺四要素的 Release 视为
未完成的发布，不得报告"已发布"。

## 每个 Release body 必须包含的四节

四节写在 body 前部，按以下顺序排列：

### 1. 本版做了什么

- 2~5 条要点，面向使用者讲行为变化。
- 只写这一版相对上一版的变化，不写实现细节流水账。
- 每条一句话说清"升级后使用者会感受到什么不同"。

### 2. 优化了哪些

- 性能、可靠性、正确性、体验层面的改进。
- 没有专项优化时，明确写"本版无专项优化"，不得留空或省略本节。

### 3. 改了哪些东西

- 模块/文件级改动清单（如 `src/xxx`、`skill/xxx`、`tools/xxx`、`docs/`）。
- 清单必须来自 `git log --stat <上一版本 Tag>..<本版本 Tag>` 或等价的
  git 命令输出，不得凭印象编造。
- 查不到实证的改动不要写。

### 4. 验证与日志

- CI run 编号与结论、测试数量与结果、关键 SHA（合并 commit、ZIP 的
  SHA-256）。
- 只写工具输出中真实存在的数字；查不到就写"暂无记录"。
- 本地验证与 GitHub Actions 运行结果必须区分表述，不得把本地测试
  说成 CI 通过。

## 必须保留的既有段落

四节之后保留原 Release body 中的：

- `## What's Changed` PR 链接段（如存在）；
- `**Full Changelog**` 版本比较链接。

四要素写在前，旧链接段保留在后，不得删除或改写这些链接。

## CHANGELOG 必须随版本更新

- 每发一个版本，`CHANGELOG.md` 必须同步新增 `## [0.1.0-beta.N] - <发布日期>`
  节；日期使用 GitHub Release 的创建日期（`gh release list` / API 的
  createdAt 所在日期）。
- 节内容按本标准四要素精神组织（Added/Fixed/Changed 等分组可粗，但必须
  真实，每版至少一条；确实无法考证的版本节写明该版为发布流水线维护
  版本并指向 Release 页）。
- 版本节按 `## [Unreleased]` 在前、其余按版本号从新到旧排列，文件尾部
  的版本比较链接区必须与版本节一一对应补齐。
- 未更新 CHANGELOG 的发版不得推 Tag（见 [RELEASE-PROCESS.md](RELEASE-PROCESS.md)
  "同步版本与说明"一节）。

## 硬规则

- 事实只来自 git log、gh 命令输出、CI 结果与仓库内文档；查不到就写
  "暂无记录"，禁止编造。
- 发布说明以中文为主，术语保留英文。
- 不出现本机路径、用户名或任何内部会话信息。
- 发版前 Release body 必须按本标准四要素撰写；只留 GitHub 自动生成的
  PR 列表不接受为完成状态（同见 [AGENT-HANDOFF.md](AGENT-HANDOFF.md)
  "GitHub 发布闭环"）。
