# 已安装版本的产品使用验收（UAT）

用于"用已安装的 SourceLore 对某仓库做一次真实产品验收"：确认调用的是安装态而非工程源码、
逐门核验事实/覆盖/绑定/检索/资产，优先复用已有数据，默认只读、零网络、零知识库写入。
**这不是源码开发任务**：不改源码、不改 Skill、不改安装器、不改 GitHub 仓库，发现缺口只报证据。

## 先确认调用的是安装态 CLI

```bash
L="$HOME/.agents/skills/sourcelore/scripts/sourcelore.py"
env -u SOURCELORE_PROJECT_ROOT python3 "$L" --version   # 必须是目标版本
cat "$HOME/.agents/skills/sourcelore/.sourcelore-install.json"
```

- `env -u SOURCELORE_PROJECT_ROOT` 去掉外部覆盖，逼 launcher 走自身 marker；
  否则可能测到工程源码或旧副本，验收结论无效。
- marker 的 `version` 必须等于目标版本，`install_mode=self_contained`，
  `project_root` 必须指向**最终安装目录**（如 `<skill-dir>/_sourcelore_src`）且其中 `src/skill_interface/cli.py` 存在。
  若 `project_root` 指向临时暂存目录（`*stage*`/临时绝对路径），staged update 后未改写 marker，属缺陷。
- 用工程 worktree 的 launcher 或设了 `SOURCELORE_PROJECT_ROOT` 的结果不算安装态验收。

## 大输出一律落盘再解析

CLI stdout 可能达数十 KB，经工具包装层会被截断/转义，产生假"控制字符"与 JSON 解析失败。
把 stdout/stderr 分别重定向到 scratch 文件，对**原始字节**做严格 `json.loads()`，
并统计 `<0x20` 控制字符；能解析即证明是宿主工具截断，不是程序缺陷（见 `references/trustworthiness-audit.md` 大输出核验）。

## 逐门核验，逐门给证据

发布成功不等于功能全通过，CI 全绿 / 全量回归 N/N / 单测通过也都不等于功能验收通过。
按用户给的每一门单独判"通过/失败/部分"，每项附该项**专属**证据（真实库行、CLI 原始 stdout 字段、
写入前后指纹），不要用退出码 0、"已发布"或别的门的绿灯代替本门判定。常见门：

1. 安装态身份（上面）。
2. GitHub 身份：固定 Commit、`tree_coverage[].completeness_status` 与 `tree_entry_count`、
   `inspect --content-summary` 的 `content_summary.state`（`CONTENT_NOT_CAPTURED` 就是骨架，别当成完整库）。
3. 本地身份：`inspect` 的 facts 数、`content_summary.counts`、派生目录 `<data_root>/派生视图/<rid>/<sha>/` 下文档是否齐全。
4. **两来源内容关联**：只读打开真实库 `kb.db`（`mode=ro`），查 `repo_bindings` 行数与 `evidence_ref`。
   ★ 模块存在、单测通过、隔离副本验证过，**都不等于真实库已写入绑定**——必须查真实库该表。空表即"未建立"。
5. **统一检索检验**：只用 GitHub 身份调 `answer <github-rid> "..."`，看 `blocks[].body` 是否带出本地补充知识。
   ★ 绝不能手动切到 `local:` ID 再宣称统一检索成功——那是用另一个身份答题冒充，判失败。
   GitHub 身份返回"未分析/未采集"而绑定表为空时，如实判两门失败。
6. 在线采集记录：先找已有 `/tmp/*.json`、隔离数据根记录，提取 Commit、条目数、采集/解析文件数、
   预算上限与真实消耗、知识提取状态。**已有记录不重复联网采集**；报告注明"复用既有记录"。
7. 项目技术介绍：走 `answer`/`query` 取真实正文，内容优先，不用统计数字替代项目介绍（见 `references/content-qa.md`）。
   描述源码来源前先用 `query --type code` 核实 AST 产物，避免把"本次未用 AST"说成"系统无 AST 能力"。
8. JSON 完整性（上面大输出核验）。
9. 资产未被改写：只读比对真实库各表计数（`assets`/`current_view`/`index_rows`/`operation_log`）
   与事先备份的计数是否逐项一致；一致且本轮零写入才能说"未被非法改写"。
10. OpenBot 宿主自动发现：`list_local_skills` + `read_agent` + `read_local_skill` 读到的已安装/启用 Skill
   是真实发现证据；但宿主通常没有"调用轨迹导出"工具——发现属实只能证明"已发现并装好"，
   不能证明"自然语言→自动触发"端到端成功，这一门应标"部分完成/宿主验收未完成"，并落盘轨迹证据到 scratch。

## 专项证据补交轮次（evidence-only）

用户有时只要求补交已有验收证据，明确禁止重复全量回归、重新采集、改源码、发版，
并限定"只读优先、仅在缺证据时做必要只读查询；本轮不开启新开发周期"。这类轮次产出判级报告，不是新验证：

- **先盘点再查**：列出现成证据（`/tmp/*.json`、scratch 中 `*accept*`/`*gate*`/任务代号文件、`progress/`、安装态 marker），
  只有确实缺某项才发起必要只读查询；已有证据不重跑、不重新采集。
- **门禁来自原始任务条目**：压缩或换窗丢失门禁定义时，用 history_search 取回用户原始任务消息，
  把条目逐条映射成 PASS/PARTIAL/FAIL 并附依据；不要凭印象自造门禁清单。
- **子范围未覆盖判 PARTIAL**：例如 `query --type relation` 返回 `NO_RELATIONS` 是覆盖缺口，
  不是"已验证无关系"，不能据此把整门判 PASS。

### 两个关键只读核验手法

**A 层资产指纹重算**（证明写入前后 A 层未变）：`file:<kb>?mode=ro` 打开知识库，
按稳定顺序拼装所有资产行再 sha256，与写入记录里的 `a_layer_fingerprint` 比对：

```python
rows = con.execute("SELECT asset_id,asset_type,content_hash FROM assets ORDER BY asset_id").fetchall()
h = hashlib.sha256()
for r in rows:
    h.update(("%s|%s|%s\n" % (r[0], r[1], r[2])).encode())
cur = h.hexdigest()   # 必须等于写入前记录的 a_layer_fingerprint
```

连同写入记录的 `ok` / `dry_run` / `a_layer_unchanged` 一并核对；只信记录字段而不重算，发现不了记录之后的变化。

**安装态对应哪个 commit 要核字节**：marker 里的 `dev_commit` 只是声明，
必须把安装态核心文件字节与该 commit 的 git blob 逐字节比对，才能说"实际执行代码对应此 commit"：

```python
blob = subprocess.run(["git","show",f"{commit}:{repo_rel}"],cwd=repo,capture_output=True).stdout
sha256(blob).hexdigest() == sha256((install_dir/install_rel).read_bytes()).hexdigest()  # 每个核心文件都要 MATCH
```

只核 marker 会在声明与实际文件脱节时误判。

### 统一检索证据字段

真实库 `repo_bindings` 每条含 `subject_id` / `repository_id` / `evidence_ref`；数字身份与 `local:` 补充身份
通常指向同一 CONTENT-ANCHOR，`evidence_ref` 写明 `source_verified=1;method=...;commit=...`。
合规的统一检索结果必须带 `supplement_of`（被补充的数字 ID）、`source_repository_id`（local ID）、
`source_role=verified_local_supplement`、`provenance_level=AUTHORIZED_LOCAL_FIXTURE`，且 `network_requests=0`；
缺这些身份标注就没保留原始证据身份，不能判 PASS。query 各 type 要分别实测：
`content` 必须带 `--commit`（否则 rc=2 参数错误），`code` 给符号/facts 计数，`relation` 可能无关系记录。

## 报告结构

- 先给项目实际技术知识（用途/架构/模块/机制/入口），再附逐门验收表。
- 表格列：门 / 结果 / 证据；失败门把证据和根因写清（如 `repo_bindings=0 行`）。
- 结尾给术语表（Tree 覆盖、`CONTENT_NOT_CAPTURED`、绑定记录、Shadow Git、AST 产物）、
  "未能核验"清单、"本轮写入"清单（通常只有 scratch 临时文件，知识库/源码/远端零改动）。
- 用户明确禁止改程序绕过时，缺口只报不改：需要写入绑定这类动作要单独请求授权。
