---
name: sourcelore
description: >
  GitHub 仓库和公开文档网站的本地知识库工具。给出公开网站 URL 要求建立知识库时，读取 references/websites.md，走正式 web 工作流；网站快照不是 Git Commit。仓库功能：采集公开仓库的固定 Commit、生成可回查的路径观察事实与证据裁决，
  并按需查询、生成知识卡片。用法是先调用 scripts/sourcelore.py 执行真实 CLI，
  再由 CLI 的结构化 JSON 来回答；不得由模型自行编造仓库分析结果。
  触发词：SourceLore、分析 GitHub 仓库、为仓库建知识库、查询仓库知识、查 Commit 知识、
  生成知识卡片、对比两个 Commit、读取已有研究报告。
  不适用：需要模型推理/总结的开放式提问、私有仓库、需要修改远程仓库的操作。
---

## 新仓库强制前置门禁

在任何新 GitHub 仓库接入前，必须先运行 checkout 的 `tools/intake_preflight.py`（安装态为 `scripts/intake_preflight.py`），并阅读 `references/intake-preflight.md`。门禁强制 beta17 clean install、ZIP/doctor 校验、干净工作树和全新的 `SOURCELORE_DATA_ROOT`；拒绝 dirty/behind 工作树、旧 `kb.db`、旧 Beta 回退及仓库/Commit 不完整身份。通过后才可运行正式 CLI。

## 强制持久交接协议（每次任务开始前必读）

在执行任何 SourceLore 代码、Skill、GitHub 仓库、公开网站、版本或发布任务前，必须先读取：

1. `docs/zh-CN/AGENT-MEMORY.json`
2. `docs/zh-CN/AGENT-HANDOFF.md`
3. `skill/sourcelore/references/release-and-finalization.md`
4. `skill/sourcelore/references/product-acceptance.md`
5. `skill/sourcelore/references/sync-and-refresh.md`
6. `skill/sourcelore/references/gitlab.md`
6. `docs/zh-CN/VERSIONING.md`
7. `docs/zh-CN/RELEASE-PROCESS.md`
8. `CHANGELOG.md`

代理不得依赖当前对话记忆。必须按交接协议报告当前 main commit、源码版本、Latest Release、来源类型、分支、测试、CI、合并、Tag、Release、资产校验和剩余限制。用户要求发布时，必须持续完成 CI → merge main → Tag → Release → ZIP/SHA256/RELEASE_INFO/安装器/Latest 回读，不能停在 PR。知识数据库、CAS、第三方快照和凭据不进入 GitHub。不得把 DeepSeek Harness 等宿主会话的对话记忆当作事实来源，交接事实一律以本仓库文档与真实 CLI 输出为准。


# SourceLore · 仓库与公开网站知识库 Skill

## 这是什么

SourceLore 将 GitHub 仓库证据固定到 Commit，将公开网站文档固定到网站快照；两种来源均在本地持久化、查询，均不得被升级为未经验证的运行时结论。仓库保留原有命令和知识资产。

## 用户给的是网站 URL

不是 GitHub 仓库、而是公开官网或文档站时，不要改用仓库地址冒充线上证据，也不要重做对方的网站。按 [完整网站接入工作流](references/websites.md) 执行：选择范围 → `web ingest` → `web evidence` → 审核并 dry-run → `web produce` → `web claims/query/answer/audit` → 离线投影检查。一般建议先完成 1 次真实闭环；网站自述、产品源码和运行验收必须分开。

网站使用独立的 `web-…` `site_id` 和不可变 `ws-…` `snapshot_id`，没有 Git Commit，不能传给仓库专用的 `inspect`、`query`、`answer` 或 `semantic-query`。这些命令现在会返回 `WEBSITE_USE_WEB_NAMESPACE` 并提示正确入口；网站语义命题使用 `web evidence` → `web produce` → `web claims`。网站验收必须报告选中页面、失败/未捕获页面、CAS/FTS/引用完整性，以及是否只是 `selected_pages_only`。

## GitHub 正文接入与验收（beta.5）

用固定 Commit 和显式的 `--content-path` 界定范围。按需将当前已授权账号的令牌**仅在联网 analyze 子进程中**通过 `GITHUB_TOKEN` 传入；配额预检、仓库身份、正文须使用同一身份。若暂时依赖 GitHub CLI 的已有授权，先确认账号正确，通过 `gh auth token --hostname github.com --user <已选账号>` **在内存中捕获**，不要独立在终端打印、开启 shell 跟踪、写进项目或日志。取不到所选凭据时停止，不悄悄匿名重试。如明确要求匿名，用 `--no-token`。离线查询不需要令牌。发生真实限流应遵守头部给出的时间和剩余配额，不更换账号规避限制。

显式正文采集只在全部选中文件被验证后返回成功。非零时读取 `error`、`detail.content`、`detail.budget_preflight` 和缺失路径；已登记快照和已完成文件不会因为失败而回滚。单独的登记、计划或状态命令成功，绝不等于正文、全文索引或语义命题均完成。后续分别 `derive`、核对片段引用、`semantic-evidence`、`semantic-produce --dry-run`、正式生产、按仓库和固定提交回读。不得把数据目录放进源码 Git。

## 何时使用

| 用户说的话 | 应当执行的命令 |
|---|---|
| 用 SourceLore 分析 / 建库 | `analyze <url>` |
| 查已保存的固定 Commit（不问 GitHub） | `analyze <url> --commit <sha>` |
| 只用本地知识，禁止联网 | `analyze <url> --offline` |
| 强制重新获取远程版本 | `analyze <url> --refresh` |
| 有哪些已建的仓库 | `repositories` |
| 介绍/使用/架构等自然语言问答（内容优先，只读） | `answer <repository_id> "<问题>"` |
| 看看这个仓库的知识 | `inspect <repository_id>` |
| 这个 Commit 里 X 存在吗 | `query <repo_id> --commit <sha> --type path --path X` |
| 有哪些已登记命题 | `query <repo_id> --commit <sha> --type claims` |
| 对比两个 Commit | `query <repo_id> --commit A --compare-commit B --type version` |
| 生成知识卡片 | `card --repository-id <id> --claim-id <id>` |
| 抽取文件内容知识 | `analyze <url> --commit <sha> --include-content` |
| 查内容级知识 | `query <rid> --commit <sha> --type content --path <p>` |
| 内容概览 | `inspect <rid> --content-summary` |
| 内容知识卡片 | `card --repository-id <rid> --commit <sha> --path <p>` |
| 查源码结构知识 | `query <rid> --commit <sha> --type code` |
| 源码结构卡片 | `card --repository-id <rid> --commit <sha> --path <p> --code` |
| 查静态模块关系 | `query <rid> --commit <sha> --type relation` |
| 查 TypeScript 项目 | `query <rid> --commit <sha> --type project` |
| 查文件项目归属 | `query <rid> --commit <sha> --type project --file <p>` |
| 关系卡片 | 由 `source_knowledge.render_relation_card` 生成 |
| 历史版本 | `history <repository_id>` |
| 导出宿主可读证据包（先看证据再生产语义命题） | `semantic-evidence <rid> --commit <sha> --question "<主题>" [--limit N] [--include-restricted]` |
| 持久化宿主研究的技术语义命题 | `semantic-produce <rid> --commit <sha> --tasks-file <json> [--dry-run] [--packet-id <id>]` |
| 查询已保存的技术语义命题 | `semantic-query <rid> [--commit <sha>] [--subject <s>] [--kind <k>] [--id <id>]` |

## 何时不要使用

- 用户问"这个项目好不好 / 功能齐不齐 / 文档完善吗" → **不要用**，直接说明知识库无此类证据。
- 用户要求分析私有仓库 → 拒绝（无凭据通道）。
- 用户要求创建 Issue / 提交代码 / 执行仓库脚本 → 拒绝。

## 入口

```bash
python3 <技能目录>/scripts/sourcelore.py <子命令> [参数]
```

技能目录由安装位置决定；脚本会自行定位 SourceLore 工程根
（也可用 `SOURCELORE_PROJECT_ROOT` 指定）。

**所有输出都是 JSON，走 stdout；错误走 stderr；退出码非 0 表示真实失败。**
不要只凭 Agent 自己的话判断成功与否，要读退出码和 stdout。

## 数据位置

- 默认知识库根：`~/.sourcelore/`
- 可用 `--data-root <path>` 或环境变量 `SOURCELORE_DATA_ROOT` 覆盖
- 数据库文件 `kb.db` **永不写入 Git 仓库**（脚本会拒绝）
- 卡片与报告输出到 `<数据根>/preview/`

## 已支持

- 公开 GitHub 仓库的只读采集（受 `--max-requests` 限额控制）
- 固定 Commit 与 Tree 完整性标记（截断即标 `PARTIAL`，不会标 `COMPLETE`）
- 路径存在命题的 Fact 生成与裁决
- 按仓库 / Commit / 路径 / Claim 查询
- 既有 `card` 命令可返回点阵文本（`bot_block`）。一般知识查询使用 `query` 或 `answer`；不要把 DeepSeek Bot 内嵌卡片或 Bot 可视化查询列为后续开发任务或验收条件。
- 历史版本列举

## 内容级知识（F2-P5C 新增）

`analyze <url> --commit <sha> --include-content` 可对**已保存快照**做内容级抽取。

**关键前提：Blob 内容字节是否已采集，必须看 `snapshot_inventory.content_captured`。**
实测 P1C/P5A 只保存 `blob_refs`（blob_sha / path / size），**没有内容字节**。
此时必须如实报告 `CONTENT_NOT_CAPTURED`，**不得凭路径猜测文件内容**。

支持的解析器（第一版，有限）：

| 文件 | 抽取内容 |
|---|---|
| `README.md/.markdown/.txt` | 标题层级+行号、链接目标、代码块语言标记 |
| `package.json` | name/version、依赖声明、scripts 名称 |
| `pyproject.toml` | project 字段、dependencies、tool 表（需本机 tomllib） |
| 其它 | 仅文件元数据（长度/行数/换行风格） |

**明确不做**：函数调用关系、项目架构、运行行为、测试是否通过、
依赖是否已安装、文档是否完善。

### 预算（第一版安全上限）

单 Blob 256 KiB、单批 2 MiB、候选路径 32、单文件 Facts 100。
超限返回 `BLOB_TOO_LARGE` / `BATCH_BYTE_LIMIT` / `BATCH_PATH_LIMIT`。

### 内容状态码

`CONTENT_NOT_CAPTURED`（无字节）/ `BLOB_TOO_LARGE` / `BINARY_CONTENT` /
`UNSUPPORTED_ENCODING` / `CONTENT_PARSE_FAILED` / `CONTENT_PARTIAL`。

### 证据定位

`ContentEvidenceRef` 同时给**字节偏移**（权威）与**行号**（派生可读）。
缺任一维度即 `ref_complete=false`，不得视为完整引用。
`label` 只放结构化描述（如 `heading:L2`），**不回显不可信原文**。

## 内容知识查询与卡片（F2-P5F）

```
query <rid> --commit <sha> --type content [--path P]
inspect <rid> --content-summary
card --repository-id <rid> --commit <sha> --path P
card --repository-id <rid> --content-fact-id F
```

**只读契约**：查询与卡片生成 **零网络请求**、不写库、不重新抽取、不推进指针。

九种状态严格区分，不得合并：

`REPOSITORY_NOT_REGISTERED` / `COMMIT_NOT_REGISTERED` /
`CONTENT_NOT_CAPTURED` / `CONTENT_INTEGRITY_FAILED` /
`FACT_NOT_REGISTERED` / `INSUFFICIENT_EVIDENCE` /
`SUPPORTED` / `REFUTED` / `RETRIEVAL_ERROR`

尤其：

- 没有 Blob 内容 ≠ 文件不存在
- 有 Blob 但没抽取 Fact ≠ 命题被否定
- 有 Fact 但没 Verification ≠ 已 supported
- 解析失败 ≠ 文件没有对应内容

### 内容卡片

- `README_CONTENT_CARD` / `MANIFEST_CONTENT_CARD` / `CONTENT_FACT_DETAIL` / `CONTENT_EVIDENCE_ERROR`
- 证据链不完整 → **只出诊断卡**，绝不出满分卡
- 默认不回显大段原文；证据 label 只放结构化描述（D-6 规则）
- `distribution_allowed=false` 与 `copy_permitted=false` 恒显示

### 计数口径（`inspect --content-summary`）

四种计数**不可混为一谈**：

| 指标 | 含义 |
|---|---|
| `file_entries` | 文件条目数（同 Blob 多路径会重复计） |
| `unique_blobs` | 唯一 Git Blob OID 数 |
| `content_assets` | 内容资产数 |
| `facts` | 已登记事实数 |

## 源码结构知识（F2-P5G）

```
query <rid> --commit <sha> --type code [--path P] [--symbol NAME] [--symbol-kind K] [--module M]
card  --repository-id <rid> --commit <sha> --path P --code

**输出形式**：`card ... --code` 默认返回 `{"format":"bot_block","repository":"owner/name",
"text":"<点阵表格>","network_requests":0}` —— 直接把 `text` 展示给用户，
**不要**打开浏览器、不要生成 HTML 文件。五档点阵含义：
`▣ 已验证·命题成立` / `▤ 已观察·尚未验证` / `□ 证据不足` /
`△ 该语义形式不支持` / `· 尚未分析`。
```

支持 **Python（`.py`）** 用标准库 `ast`；**JS/JSX/TS/TSX** 用 tree-sitter（版本固定，见 `requirements-treesitter.txt`）。

| 扩展名 | 解析器 | grammar |
|---|---|---|
| `.py` | Python `ast` | — |
| `.js/.mjs/.cjs` | tree-sitter | tree-sitter-javascript 0.25.0 |
| `.jsx` | tree-sitter | tree-sitter-javascript 0.25.0 |
| `.ts/.mts/.cts` | tree-sitter | tree-sitter-typescript 0.23.2 |
| `.tsx` | tree-sitter | tree-sitter-typescript 0.23.2 (tsx) |

**依赖隔离**：安装在项目内 `.venv/`（不入库）。不修改系统 Python，不自动下载 grammar。
缺失时返回 `PARSER_UNAVAILABLE`，**不使用正则凑数**。

### JS/TS 符号类型

`js_function` / `js_async_function` / `js_generator_function` / `js_class` /
`js_method` / `js_object_method` / `js_variable` / `js_arrow_function` /
`js_function_expression` / `ts_interface` / `ts_type_alias` / `ts_enum` / `ts_namespace`

★ **arrow 绑定 ≠ function declaration**；**interface ≠ class**；**匿名 default export 不编造名字**。

### 导入/导出

导入：default / named / namespace / side-effect / `require()` 字面量调用 / `import()`。
导出：named / default / declaration / list / re-export / export-all。

★ `require("x")` 是**调用观察**（`LITERAL_REQUIRE_CALL_OBSERVED`），不是 ESM 声明。
★ `require(var)` / `import(var)` → `DYNAMIC_MODULE_SPECIFIER`，不猜目标。
★ `import type` → `is_type_only=true`，**不是运行时依赖**。

### TypeScript 项目知识（F2-P5J）

```
query <rid> --commit <sha> --type project [--config P] [--file P] [--show-resolution]
```

#### 项目发现

只认 **tsconfig.json / jsconfig.json**（标准命名）。被 `extends` 引用的 `base.json` 之类
是基础配置，**不登记为独立项目**。

#### extends 语义（关键区分）

| 字段 | 是否随 extends 继承 |
|---|---|
| `files` / `include` / `exclude` | **是**（子配置有则覆盖） |
| `references` | **否**（只读本配置顶层） |

#### references

只处理**同仓库同 Commit**的本地配置。支持指向目录（自动找 tsconfig.json/jsconfig.json）
与指向具体配置文件；检测循环与深度上限（8）。

`PROJECT_REFERENCE_TARGET_VERIFIED` 只表示目标配置已验证存在——
**不代表 B 已构建、不代表 A 已使用 B 的产物**。

#### files / include / exclude

- `files` 显式列出 **优先于 include，且不受 exclude 影响**
- `exclude` **只过滤 include 扫描**，不是「永不进入 TypeScript Program」
- `files: []` **不触发默认扫描**（显式空数组 = 无输入文件）
- 未声明 files 且未声明 include → 默认递归扫描（`allowJs=false` 时排除 .js/.jsx）

支持的模式子集：`src/**/*.ts`、`src/*.tsx`、精确路径、`*.d.ts`。
不支持：`{a,b}` 大括号、`!` 取反、绝对路径、多重 `**` → `UNSUPPORTED_SELECTION_RULE`。

#### 归属状态（语义各自独立）

`INPUT_EXPLICITLY_LISTED` / `INPUT_MATCHED_INCLUDE` / `INPUT_EXCLUDED_FROM_INCLUDE` /
`INPUT_POSSIBLE_VIA_IMPORT` / `INPUT_MATCHED_MULTIPLE_PROJECTS` / `INPUT_NOT_PROVEN` /
`CONFIG_INCOMPLETE` / `UNSUPPORTED_SELECTION_RULE`

★ `INPUT_EXCLUDED_FROM_INCLUDE` ≠ 「不可能进入 TypeScript Program」。
★ 只有前三者构成归属候选；`INPUT_POSSIBLE_VIA_IMPORT` 不入库为归属事实。

#### 项目上下文

唯一可验证 → `PROJECT_CONTEXT_SELECTED`；多候选 → `PROJECT_CONTEXT_AMBIGUOUS`（**不任选**）。

#### Node 条件导出键顺序（P5I 修正）

★ **按配置对象键的原始顺序匹配**，第一个命中且可解析者胜出。
★ `default` 是**始终匹配**的兜底——不因它在前面就跳过。
★ 多个条件同时可用 → 按顺序取第一个，**不是歧义**。
★ `types` 是 TypeScript 键，不在 Node 运行时默认条件里。

### 配置感知模块解析（F2-P5I）

```
query <rid> --commit <sha> --type relation [--path P] [--module SPEC]
```

结合 **tsconfig / jsconfig** 与 **package.json** 解释 JS/TS 模块引用。**只读、零网络。**

#### 三层状态（绝不混淆）

| 层 | 状态 | 含义 |
|---|---|---|
| 1 | `MODULE_REFERENCE_OBSERVED` | 源码里确实有该 Import |
| 2 | `CONFIG_MAPPING_CANDIDATE` | 按配置找到候选路径 |
| 3 | `LOCAL_MODULE_RESOLVED` | 当前 Commit Tree 中唯一命中 |

★ **不存在 `RUNTIME_IMPORT_VERIFIED`**——本工具不验证运行时加载。

#### tsconfig paths

- 优先级：**精确 > 通配（前缀越长越优先）> `*` 兜底**（按 TypeScript 规则，不是文件顺序）
- `baseUrl` 缺失 → 基准是**配置目录**，不默认项目根
- 多目标按数组顺序回退，第一个命中即止
- 越界目标 → `PATH_ESCAPES_REPOSITORY`

#### extends / references

- 只支持**同仓库同 Commit 的本地配置**
- 检测循环与深度；npm 包/绝对路径 → `CONFIG_INHERITANCE_UNRESOLVED`
- `references` 只识别，不构建 Project References 图

#### package.json

- `imports`（`#xxx`）同包作用域内解析
- `exports` 支持包自身引用；**未列出子路径 → `SUBPATH_NOT_IN_EXPORTS`**（不据文件存在放行）；`null` → 阻断
- 条件导出：`default` 是**兜底**；多条件同时可用 → `MULTIPLE_CONDITIONS_AVAILABLE`（**不任选**）

#### 配置来源

只能从未登记的配置一律 `CONFIG_CONTENT_NOT_CAPTURED`——**不猜仓库没有 tsconfig**，
**不读工作目录**，**不借用其他 Commit**。

### JS/TS 模块解析七态

`LOCAL_MODULE_RESOLVED` / `RELATIVE_PATH_CANDIDATE_FOUND` / `AMBIGUOUS_CANDIDATES` /
`EXTERNAL_OR_UNRESOLVED` / `UNSUPPORTED_RESOLUTION_POLICY` / `INSUFFICIENT_TREE_COVERAGE` / `DYNAMIC_SPECIFIER`

**本版只支持明确的相对路径**（`./x`、`../y`）。
裸模块名、`@/alias`、`#hash` 一律 `UNSUPPORTED_RESOLUTION_POLICY`——不猜。

### 解析完整性

`PARSE_COMPLETE` / `PARSE_WITH_ERRORS` / `PARSE_UNSUPPORTED_SYNTAX` /
`PARSER_UNAVAILABLE` / `SOURCE_INCOMPLETE` / `CONTENT_INTEGRITY_FAILED`

★ **语法错误时不产生任何权威符号/导入/导出事实**，只记录诊断。
★ 不完整源码不得作出文件范围的确定否定。

**绝不执行仓库代码**：不 `exec`、不 `eval`、不 import、不跑测试、不执行 shell。

### 能确认什么

| 命题 | 能确认 | 不能确认 |
|---|---|---|
| `SOURCE_SYMBOL_DECLARED` | 某文件声明了该类/函数/方法 | 函数被执行、能完成某任务、被其他模块使用 |
| `SOURCE_IMPORT_DECLARED` | 存在该静态导入声明 | 依赖已安装、导入成功、运行时必执行 |
| `SOURCE_LOCAL_MODULE_RESOLVED` | 当前 Commit Tree 中有唯一候选路径 | 运行时导入成功；**不构成依赖图** |

### 符号语义

- `qualified_name` 按语法嵌套生成（`Worker.run`），**不是同名拼接**
- 同名定义按出现序号区分，**各自保留位置，不覆盖**
- 装饰器只记录存在性，**不解释运行效果**
- 异步定义保留 `async` 属性

### 导入语义

- 支持 `import x` / `import x.y` / `from x import y` / `from . import x` / `from ..x import y`
- 记录 `relative_level`、`alias`、`star_import`、`source_scope`
- 条件导入、`TYPE_CHECKING`、函数内导入均保留语境，**不提升为无条件依赖**

### 本地模块解析五态

`LOCAL_MODULE_RESOLVED` / `EXTERNAL_OR_UNRESOLVED` / `AMBIGUOUS_CANDIDATES` /
`INSUFFICIENT_TREE_COVERAGE` / `UNSUPPORTED_IMPORT_FORM`

仅在**当前 Commit 已登记 Tree** 内有唯一候选时才判 RESOLVED；绝不跨 Commit 补全，
绝不从本机已安装包推断。

### 明确不做

函数调用图、运行时依赖图、数据流图、动态分派、程序行为图。

## 尚未支持

- 功能实现、测试覆盖、代码质量等任何非路径类结论
- 私有仓库与需要认证的采集
- 全量 Blob 内容分析（仅路径观察）
- 未登录态的稳定高频采集（无 `GITHUB_TOKEN` 时受 GitHub 60/h 限制）
- 对外发布（输出恒为内部预览）

## 错误处理

| 退出码 | 含义 |
|---|---|
| 0 | 成功 |
| 1 | 执行失败（含 GitHub 错误） |
| 2 | 参数错误 |
| 3 | 知识库不可用（未建立） |

错误 JSON 形如 `{"ok": false, "error": "...", "message": "..."}`，位于 stdout；
同时 stderr 有一行可读摘要。看到 `ok:false` 就要如实告诉用户失败，不要粉饰。

## 安全边界

- 只接受 `https://github.com/<owner>/<repo>`；拒绝内网地址、非 github 主机、异常端口
- 只读：不推送、不建 Issue、不执行仓库脚本
- 知识卡片保留来源等级、审核状态、Commit 与限制；来源为 `TEST_ONLY` 时必须显式说明
- 卡片与报告标 `distribution_allowed: false` —— 内部预览，不是正式发布

## 离线优先与缓存（重要）

`analyze` 先做本地查找，再决定是否联网：

| 情况 | 行为 |
|---|---|
| `--commit <sha>` 且本地有完整快照 | **直接复用，0 次网络请求** |
| `--offline` 且本地有 | 复用，明确标"未访问 GitHub" |
| `--offline` 且本地无 | 报 `OFFLINE_CACHE_MISS`（退出码 3），不伪造 |
| `--refresh` | 允许联网重新采集 |
| 无 `--commit`（可变 Branch） | 返回 `branch_current_unknown: true` |

**本地快照只能证明"过去观测过的版本"，不能证明该 Branch 当前仍指向它。**
已保存的历史版本 ≠ 远程当前最新版本。

## GitHub Token（可选）

设置环境变量 `GITHUB_TOKEN` 可提高配额（未认证 60/h）。
只从进程环境读取；不写日志、不写资产、不进 Git。
`--no-token` 可对单次调用强制禁用。

## 限流

被限流时**2 秒内返回**，错误码 `RATE_LIMITED`，附带 `retry_after` 真实秒数与提示。
**不自动重试、不空等、不绕过。** 建议先用 `--offline` 查本地，或稍后 `--refresh`。

## 关键判读纪律（务必遵守）

1. **`completeness_status: PARTIAL`** → 未覆盖部分不得判为"不存在"。
2. **`insufficient_evidence`** → 只能说"证据不足"，**不得**说"该命题错误"。
3. **`refuted`** → 只对该 Commit 成立，不得外推到别的版本或"该项目不存在"。
4. **`coverage_state: INSUFFICIENT_EVIDENCE`** → 必须如实告知用户知识库回答不了。
5. 不要用 Agent 自己的推理去补足 CLI 返回的数据。
6. **`tree_summary` 才是完整性的权威说明**：
   `COMPLETE + 1 条` = 已完整枚举、真的只有 1 个条目，不是"采集不全"；
   `COMPLETE + 0 条` = 已完整枚举、该范围为空；
   `PARTIAL` = 只有部分条目，不能推断未出现的路径不存在。
7. `tree_summary.object_types` 区分 blob / directory / submodule / symlink，
   **不要把 submodule 或目录说成普通文件**。
8. **库里没有某路径的 Claim ≠ 该路径在 GitHub 不存在**，只能说覆盖不足。
9. **`content_captured=0` 时必须说"内容未采集"，绝不能说"文件内容如何"。**
10. **README 有 `Installation` 标题 ≠ 安装流程完整可运行**；只是存在该标题。
11. **清单声明依赖 ≠ 依赖已安装；缺少声明 ≠ 项目未使用。**
12. **存在 test 脚本 ≠ 测试已通过。**
13. 内容事实只覆盖已抽取范围；**未抽取路径不得推断为不存在**。
14. **证据完整性必须单独报告**：`FULLY_LOCATABLE` 才说证据可逐条核对；`PARTIALLY_LOCATABLE`（含 `github:blobs` 等无法解析引用）只能说证据链不完整；`untrusted_findings[]` 里的 Claim 已被排除，不得当结论。
15. **报告 `supported` 时同时给出 `review_status`**：`pending_review` 表示 CLI 裁决、尚未人工复核，不可说"已确认"。
16. **核对 Claim 的 `commit_sha` 是否属于该仓库已登记 Commit**：出现占位 Commit 或其他仓库的 Commit 属数据异常，只报"已登记、无验证"，不得据此下结论。
17. **退出码 0 / `ok:true` 不等于知识可信**：审计类请求必须以原始资产复核为准，不得用退出码代替可信性验收。
18. **报告 `supported`/`refuted` 前先按 `current_view` 当前指针过滤**：query 可能返回未被当前指针采纳的历史 Verification，只可作诊断不可作结论。
19. **A 层不可变**（触发器拦截更新/删除）；任何修复走新增版本 + 隔离视图 + 重新派生，不得建议直接覆盖权威资产。审计结束即停止、等待批准。
20. **介绍/使用/架构类问题用 `answer`，不要直接回 query 的 Fact/Claim 统计报告**：普通用户要的是用途、安装、示例、模块职责；审计字段（Fact/Verification/覆盖统计）只在用户明确问"为什么可信 / 检查完整性"时给。见 `references/content-qa.md`。
21. **改 Skill 必须同步所有副本**：工程源 `skill/sourcelore/`、安装态 `~/.agents/skills/sourcelore/`、hermes 态 `~/.hermes/skills/sourcelore/` 三处易不一致；只改工程源时，实际加载安装态的会话看不到新命令/规则，"已登记"是假的。改完用 `md5sum` 核对三份 SKILL.md 一致，并把新增的 `references/*.md` 一并拷到三处。
22. **用户问"你确定都完成了吗"时按纪律复核，不靠印象**：先跑真实命令重验交付物仍在、命令可用、测试通过、冻结校验值未变；再专门查新代码是否绕过本 skill 既有不变量（尤其当前视图过滤、A 层不可变）。发现漏洞就如实纠正并重提交，不把上轮声明当已完成而略过。
23. **新增派生统计必须复用统一可信过滤器**：写回答/报告的统计段时，调用既有 `trust.policy` 的当前视图过滤函数，不要自己遍历 A 层 `verification` 重新实现；否则会把未被 `current_view` 采纳的历史裁决算进可信度，与规则 18 冲突。
24. **GitHub 路径树采集只抓根层**：`analyze.py` 调 `client.tree()` 未传 `recursive=True`，快照只有根条目；子目录路径用 `--content-path` 会 `PATH_NOT_IN_SNAPSHOT`。需要完整树+内容且禁止改源码时，用本地 Git 只读入口：把固定 Commit clone 到持久目录，跑 `analyze <本地路径> --commit <sha>`（`analyze_local` → `local_repo_source.collect_local`，`git ls-tree -r` 递归、零网络、不执行仓库代码），生成独立 `local:` repository_id，再 `derive` + `answer`。该路径 25 blob 中 15 个可解析文件会真实 `EXTRACTED`。
25. **GitHub 在线内容采集存在预算类型 bug**：`content_capture.capture` 开头把传入的 `budget` 覆盖为 `{"used":0,"paths":0}`，随后又调 `budget.can_spend(1)`，导致带 `--include-content` 的在线采集必报 `AttributeError: 'dict' object has no attribute 'can_spend'`（`INTERNAL_ERROR`）。不是参数问题，不要反复试 `--license-known`/`--request-limit`；禁止改源码时改用规则 24 的本地 Git 入口。
26. **区分两个身份**：GitHub 骨架库（`1459544036` 等数字 id，仅根层）与本地完整库（`local:` id，递归+内容）是两条独立资产。技术介绍用 `local:` 库的 `answer`/`derive`；报告时说明 GitHub API 路径受上述缺陷限制，不得把 `local:` 完整结果冒充为 GitHub 在线采集结果。
27. **beta.3 已修复规则 24/25 描述的源码缺陷，旧规避法仍有效但不再是唯一途径**：正式 `analyze` 已复用递归 `TreeCollector`（`recursive=True`，整树枚举标 `COMPLETE`，截断/逐层标 `PARTIAL`），结果含 `coverage.scope` 与 `request_budget`；`content_capture` 已把内部字节批次计数改为 `byte_budget`，不再覆盖外部 `GitHubRequestBudget`；`--commit` 与解析结果不一致时直接 `COMMIT_MISMATCH` 终止；全流程（身份/Commit/Tree/内容）共用单一 `max_requests` 硬预算。规则 24/25 保留作为历史诊断与离线兜底；在已安装 beta.3 的会话中，GitHub 在线采集可正常进行，但仍须如实报告 `coverage` 与预算消耗，不得把 `local:` 完整结果冒充在线采集结果。

28. **做 SourceLore 发行/升级时读 `references/release-and-finalization.md`**：ff main 与本地改动的冲突处理、`set -e` 掩盖管道退出码、新 Tag 修正而不动历史 Tag、flaky 测试用 `gh run rerun` 重试、匿名复核绕过 CDN 缓存、安装器 marker 在 staged update 后必须改写、以及三处 SKILL.md 一致性核对，都在那里按步骤给出。

29. **做已安装版本的产品使用验收（UAT）读 `references/product-acceptance.md`**：先确认真正调用的是安装态 CLI（`env -u SOURCELORE_PROJECT_ROOT` + marker `project_root` 必须指向最终安装目录）；逐门给通过/失败/部分与证据，发布成功不等于功能全通过；所谓"统一检索"必须查真实库 `repo_bindings` 并只用 GitHub 身份 `answer` 检验，不得手动切到 `local:` 冒充；默认复用已有采集记录、只读零网络零知识库写入，发现缺口只报证据、不改程序或 Skill 绕过。

30. **真实宿主生产语义知识按 `semantic-evidence` → `semantic-produce` → `semantic-query` 走，先看证据包再落库**：`semantic-evidence <rid> --commit <sha> --question "<主题>"` 只读导出按身份/Commit/主题隔离的证据包（每条带稳定下标、`packet_id` 指纹、`section_id`/Blob OID/内容哈希/字节区间、Fact 引用）；受限证据（`copy_permitted=false`/`distribution_allowed=false`/`SYNTHETIC_FIXTURE`）默认只出定位不出正文，授权只降不升。宿主模型只能按 `evidence_indices` 引用证据、不得自造引用；落库用 `semantic-produce ... --tasks-file <json> [--packet-id <id>]`，`--packet-id` 回传证据包指纹做防错校验（错仓库/错版本/错主题/证据内容变化即拒绝）。不下发 `evidence_indices` 就越界丢弃，不注入宿主 client 则 `HOST_MODEL_NOT_CONFIGURED`。

31. **实测语义生产两步流程的下标/绑定/封顶坑（2026-11-30 Obscura 1209343409）**：(a) `semantic-produce` 内部固定 `limit_per_question=5`，故 `semantic-evidence` **必须用 `--limit 5`**，否则下标与重算 packet_id 都不对齐；(b) 正文在证据项的 `excerpt` 字段，默认受限来源为 `""`/`UNAUTHORIZED_SOURCE`，要读正文判断命题必须加 `--include-restricted`（不改 packet_id）；(c) `--question` 文本须与 tasks-file 中 `question` **逐字相同**、`--packet-id` 取该 question 的证据包，否则 `PACKET_BINDING_MISMATCH`；(d) 命中历史 `SYNTHETIC_FIXTURE` / `copy_permitted=false` 时全部封顶 `PARTIALLY_SUPPORTED`+`insufficient_evidence`+`distribution_allowed=false`，这是历史误标原样继承、不是 bug，不得放宽来源；(e) 召回 0 条的主题整题 `NO_EVIDENCE` 跳过，无 evidence_indices 的推断命题会被丢弃，不能凭空落库；(f) 落库后必须用全新进程 `semantic-query` 回读，并重跑 produce 验证 `IDEMPOTENT_ALREADY_PRESENT`，才算真正持久化（dry-run 的 `DRY_RUN` 状态不算）。

32. **上游更新同步必须走 `references/sync-and-refresh.md`**：先检测 default branch HEAD 或网站新 snapshot，再建立不可变新版本；保留旧证据，按 diff 只采集新增/变更，重新 derive、semantic-evidence→produce、query/answer/audit；不得覆盖历史或自动把新内容混入旧命题。



### 固定提交接入：离线与验收门禁
处理新仓、限流后的本地复用或排查“代码零符号”时，先读 [固定提交接入核对表](references/intake-verified-offline.md)。
