# SourceLore 发行与收尾

把已通过门禁的修复合并、打 Tag、发 Pre-release、验证公开产物、升级本机安装态的完整流程。仅在做发行/升级时读；日常查询知识库不需要。

## 顺序

1. 用独立 worktree + 发行分支隔离，绝不在原工程工作区直接改源码（原工程常留用户未提交改动）。
2. 提交前跑全量测试：逐文件 `python3 <file>`（cwd 为文件目录、`PYTHONPATH=src`、指向真实数据根），不用 `unittest discover`（脚本式测试会误报导入错误）。CI 与 Release workflow 是两道独立门禁，都要绿。
3. ff main → push → Tag → Release/Pre-release → 匿名下载校验 → 升级本机安装态。
4. 收尾一致性核验：`main`/`origin/main`/Tag/Release 指向同一 commit，ahead/behind `0/0`，更早的 beta Tag 未动，仓库 visibility，匿名页面与 ZIP HTTP 200，最新 CI/Release conclusion 均为 success。

## 开发 Commit 收尾（不发布新版本）

用户明确要求「提交并推送 main + 同步安装态、标注开发 Commit、不冒充已发布版本」时，
走这条**不同于完整发行**的路径——不建 Tag、不建 Release、不升 RELEASE_VERSION、不动已有 Beta Tag。

1. 隔离 worktree/分支上提交（提交信息注明「unreleased development commit」），确认待提交文件全属本次任务、
   没混入用户自有改动。用户自有未提交文件与主库并存是正常的，不 `git add -A` 卷入。
2. 主库 `git merge --ff-only <dev-branch>` → `git push origin main` → 核对 `main`/`origin/main`/dev 同 commit、
   ahead/behind `0/0`，且 `git status` 里用户自有改动原样还在。
3. 同步本机安装态（self_contained 模式执行的是 `~/.agents/skills/sourcelore/_sourcelore_src/src`）：
   先 `cp -a` 备份整个 `_sourcelore_src`（带时间戳，可回滚），再把 dev 的 `src/` 复制过去（先 `rm -rf` 旧 src 再 `cp -a`，
   保证新增/删除一致），用 `md5sum` 核对若干关键文件与 dev 一致。
4. 更新**两份** marker：`.sourcelore-install.json` 与 `.sourcelore-skill.json`（后者是 launcher 实际读取的）。
   写 `dev_commit`/`dev_branch` 和明确说明「NOT a released version，RELEASE_VERSION 不变」；
   不改 `version` 字段、`source_hash` 等发行信息。
5. 验证安装态确实跑新代码：`sourcelore.py --version` 仍返回安装版对应的 RELEASE_VERSION（示例写作时为 beta.3）（不冒充发布版）；
   `--help` 含新子命令；真实调用一次新子命令确认 rc=0；用 `runpy.run_path` 或看 `cli.__file__`
   确认 `PROJECT_ROOT`/cli.py 指向 `_sourcelore_src`（不要内联 `exec` 启动器源码——缺 `__file__` 会 NameError，是验证脚本的问题不是启动器问题）。
6. 收尾核验：`RELEASE_VERSION` 未变、三个已发布 Beta Tag 锚点未移动、无新 beta Tag；
   `gh run watch <id> --exit-status` 确认推送触发的 CI success。**CI 与全量回归只作背景，不作功能判级依据。**

### 开发 Commit 收尾 pitfall

- **核对 annotated tag 锚点用 `git rev-parse <tag>^{commit}`**：直接 `git rev-parse <tag>` 返回的是 tag 对象哈希，
  与 commit 哈希不同，会误判「Tag 被移动」。带 `^{commit}` 解引用后再比对。
- 安装态 marker 有两份且用途不同：`.sourcelore-skill.json` 是 launcher `_find_project_root()` 实际读取的，
  `.sourcelore-install.json` 是 owner/install doctor 用的；同步 dev 标注时两份都要改，否则 doctor 与实际执行不一致。
- 用户要求「完成后停在 X 阶段、不进入下一阶段、不发布新版本」是硬边界：推送 main 后停止，
  不因 CI 全绿就顺手建 Tag/Release。
- **提交信息用 `git commit -F <file>`，不要用 `git commit -F -`**：`-F -` 从 stdin 读取，在 automation
  的 shell 里没有输入会一直阻塞直到超时，且可能留下已 staged 但未提交的半状态。把多行 message 写进
  scratch 文件再 `git commit -F <file>`；超时后先 `git status` / `git diff --cached --stat` 确认暂存区完整，
  再用文件方式补提交，不要重跑一遍 `git add`。
- **验收/机器可读结果里不要硬编码会被 amend 或后续提交改写的 commit SHA**：写描述性引用
  （如「HEAD of <dev-branch>」+ `git log -1`），或确认提交冻结后再回填真实 SHA。否则每次 amend 都得
  再改一次 JSON、再造一个提交去 ff main，既制造分叉风险又让文档与实际 HEAD 对不上。
- **主工作树自带用户改动、又不能直接 ff 时，用 `git reset --soft` 移引用而非覆盖用户文件**：若开发提交
  已从 dev 分支直推 `origin/main`，而主工作树 HEAD 仍落后且混有用户自有未提交文件，`git merge --ff-only`
  会因这些改动拒绝。此时在主工作树 `git reset --soft origin/main` 把 HEAD 移到新提交（保留所有工作区改动
  为 staged），再只对**本任务 touched 的路径** `git checkout HEAD -- <path>` 刷新到新内容；用户自有文件
  （无关的 `client.js`、未跟踪文档等）一律不碰。收尾 `git status --short` 必须仍只显示用户原有那几项。
  先 `git fetch origin` 确认远端未被他人推进，再决定直推还是 ff。

## 收尾 pitfall

- ff main 前，若 `skill/sourcelore/SKILL.md` 等文件有本地改动且内容已完整包含在待合并提交里，先用 `git checkout -- <file>` 把工作区重置到旧 HEAD 再 ff；否则 `git merge --ff-only` 会因这些改动拒绝合并。先逐行确认改动内容已被提交吸收，再丢弃工作区副本。
- 不要用 `set -e` 依赖 `cmd | tail` 的退出码——管道返回 `tail` 的退出码，前面命令失败会被吞掉，导致后续 Tag 打在错误提交上。要么去掉管道看真实退出码，要么 `set -o pipefail`。
- Tag 建早了或指错提交时，新 Tag 可用 `git tag -f -a <tag> -m ... <sha>` + `git push -f origin <tag>` 修正；已发布的旧 Tag（如已有 beta）绝不移动。每次移动后复核所有历史 Tag 的 commit 未变。
- CI/Release 的并发测试偶发失败（如 `UNIQUE constraint failed: meta.k`）：先本机重复跑同一测试判定是否 flaky，再用 `gh run rerun <id>` 重跑同一 run。不要为过门禁剔除或跳过测试、不要降低验收标准。
- 用户要求把已知问题登记为独立技术债务、且明确暂不修复时：写 `progress/TECH_DEBT.md`，每个债务一条独立 TD 条目（编号 / 登记日期 / 状态 / 现象 / 已知出现处 / 归属判定 / 未确认根因 / 影响 / 现行缓解 / 后续建议），只登记不改源码或测试；把疑似根因位置标为"未确认"，不要写成定论。债务可有多类——flaky 并发冲突、静态关系覆盖缺口、来源验证边界、宿主端到端触发限制——不要只登记用户点名的那一项，一轮里已知的其他边界也要一并入册。
- 重建 Release 资产后做匿名复核要给下载 URL 加缓存绕过：`...?t=$(date +%s)`，否则 CDN 可能仍返回旧 ZIP。校验从 Release 页现取的 `SHA256SUMS.txt`，并确认包内 installer 含最新修复。
- `gh release view` 有效字段为 `tagName/isPrerelease/isDraft/name/assets`（无 `isLatest`）；`gh run list` 用 `attempt` 而非 `runAttempt`——用错字段会直接报 Unknown JSON field。

## 全量回归脚本的坑

- **先确认脚本 ROOT 指向含修复的提交**：逐文件回归脚本常把 worktree 路径写死。若修复落在 main 工程源、脚本却指向落后的 dev worktree，会一直测旧代码并稳定复现同一个"失败"，改完源码仍不变。改完先核对脚本里的 `ROOT`/`WT` 与真正要验的 commit 一致，再信它的结论。
- **安装态逐字节比对必须跳过构建产物**：`安装 vs 源` 的 `rglob('*')` 比对会把 `__pycache__/*.pyc` 算进去，而安装态通常没有这些缓存 → 稳定误报"缺失"。比对时排除 `__pycache__` 目录与 `.pyc` 后缀；字节码缓存不是源码资产。
- **脱离终端的长回归靠日志 + pgrep 判定，别靠启动器会话**：`setsid nohup ... &` 配 `terminal(background=true)` 会在 spawn 后立即退出，`process_manage wait` 只等到启动器而非真正的测试进程。判定完成用轮询输出日志尾行 + `pgrep -f <脚本名>`，以日志里最终的 `TOTAL_FILES/FAILED` 为准；`pgrep` 会匹配到自己的命令行，看到 RUNNING 未必真有测试在跑。
- **全量回归出现失败先与干净 HEAD 对照，再判定是否本轮回归**：在干净 HEAD 建 detached worktree
  （`git worktree add --detach <path> HEAD`），只复跑失败项；若干净 HEAD 同样失败，归为既有可选依赖/环境
  缺口（如缺 tree-sitter grammar 导致符号解析全空），不是本次改动引入。不要把环境缺口当缺陷去修，也不要
  为刷绿去装包改环境或删测试；如实登记口径（如单目录基线 ≠ 全仓总数）并在报告里标明。

## 安装器 marker 契约

- staged update 在临时目录写 marker，随后 `shutil.move(stage, dest)` 把目录移到最终位置、临时目录被清理。必须在 move 成功后把主 marker 与 legacy marker 的 `project_root` 改写为 `<dest>/_sourcelore_src`，否则 launcher 找不到工程根。
- 回归测试要断言：marker `project_root` 位于最终安装目录内、其 `src/skill_interface/cli.py` 存在、去掉 `SOURCELORE_PROJECT_ROOT` 的干净环境里 launcher `--version` 正常。
- 升级本机安装态用官方 ZIP 内 `install.py update`；随后验证 marker、`install.py doctor` 的 `status: ok`，并 `md5sum` 核对三处 SKILL.md（工程源 / `~/.agents/skills` / `~/.hermes/skills`）一致。

## 发布后发现的缺陷

发行 artifact 已上传后再发现缺陷：正常做法是修复源码 → 新提交 → 重跑 CI → ff main → 把本次新 Tag 移到修复提交 → 重建并上传 Release 资产 → 重新匿名校验。历史已发布 Tag 不动。不要静默替换本地文件而不更新 Tag/Release，否则 Tag 与实际产物不一致。
