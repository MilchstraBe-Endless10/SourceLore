# SourceLore 版本发布闭环

本文是 SourceLore 的**默认中文发行流程**。它把“代码更新”与“可下载发行版”区分开，并规定只有完成远程回读后才能报告“已发布”。项目数据、知识库数据库、已捕获字节、证据、命题、凭据和本地路径永远不进入源码仓库或 ZIP。

## 目标状态

一次完整发布必须同时满足：

1. `src/skill_interface/version.py` 的 `RELEASE_VERSION` 是唯一版本来源。
2. `CHANGELOG.md`、中文版本文档和必要的首页状态已说明这次变更。
3. 改动在独立主题分支中完成，工作树没有夹带用户已有修改。
4. PR 已通过 GitHub CI 并合并到 `main`。
5. Tag 严格等于 `v` + `RELEASE_VERSION`，不改写历史 Tag。
6. Release 已发布，且发行状态符合策略：当前 `v0.1.0-beta.15` 是 Latest；之后的 beta/rc/alpha 默认是预发布版，只有在自动化白名单中明确批准的版本才可成为 Latest。
7. Release 有 `sourcelore-skill-vX.Y.Z.zip`、`SHA256SUMS.txt`、`RELEASE_INFO.json` 三类资产。
8. ZIP 的 SHA-256、内置版本和安装器均通过验证。
9. 远程 `releases/latest`、Tag、Release、资产和安装后的 CLI 版本全部回读一致。
10. Release body 已按 [RELEASE-NOTES-STANDARD.md](RELEASE-NOTES-STANDARD.md) 的四要素撰写，并保留原有 PR 链接段与版本比较链接；不得只留 GitHub 自动生成的 PR 列表。

## 标准执行顺序

### 1. 记录基线并隔离工作树

不要在用户有未提交改动的工作树中提交发行变更。先保存基线，使用独立的干净检出：

```sh
git status --short --branch
git switch -c release/<topic>
```

禁止把 `kb.db`、`SOURCELORE_DATA_ROOT` 指向的知识库、`upstreams/`、捕获字节、本地配置、Token 或安装 marker 加入提交。

### 2. 同步版本与说明

在同一个变更中更新：

- `src/skill_interface/version.py` 的 `RELEASE_VERSION`；
- `CHANGELOG.md`，写明原问题、修复行为、限制和发布状态；
- Release body 按 [RELEASE-NOTES-STANDARD.md](RELEASE-NOTES-STANDARD.md) 的四要素撰写（本版做了什么 / 优化了哪些 / 改了哪些东西 / 验证与日志），四节在前、原 `## What's Changed` PR 链接段与 `**Full Changelog**` 比较链接保留在后；不得只留 GitHub 自动生成的 PR 列表；
- `docs/zh-CN/` 中受影响的中文说明；
- 如首页显示当前版本，也要同步 `README.md`。

不要在其他文件硬编码第二份版本号。先运行：

```sh
python3 skill/sourcelore/scripts/sourcelore.py --version
```

### 3. 本地构建和验收

发行工作流使用同一个正式检查器：

```sh
rm -rf dist
python3 tools/build_release.py --out dist
python3 tools/release_acceptance.py local --dist dist
```

`release_acceptance.py local` 会检查版本/tag 对应、`RELEASE_INFO.json`、`SHA256SUMS.txt`、ZIP 内容边界、ZIP 自举安装、安装后的 `--version` 和 `doctor`。任何一项失败都不能推 Tag。

### 4. 分支、PR、CI、合并

```sh
git add <明确的源码、测试和文档>
git commit -m "<聚焦的变更>"
git push -u origin release/<topic>
```

创建 PR 后必须等待 CI 结束并确认 `success`。CI 通过后才合并 PR；“PR 已创建”“分支已推送”都不是完成状态。合并后重新读取 `main` 的提交和版本文件，确认它就是要发行的源码。

### 5. 创建 Tag 并触发 Release

只对已合并的 `main` 提交创建 Tag：

```sh
git fetch origin main
git rev-parse origin/main
python3 - <<'PY'
version=$(sed -n 's/^RELEASE_VERSION = \"\(.*\)\"/\1/p' src/skill_interface/version.py)
echo v$version
PY
git tag -a vX.Y.Z <已核对的 main 提交> -m "SourceLore vX.Y.Z"
git push origin vX.Y.Z
```

Tag 推送会触发 `.github/workflows/release.yml`。工作流会再次检查 Tag 与版本一致，运行发行测试，构建 ZIP 和校验和，发布 Release，然后调用 `tools/release_acceptance.py remote` 进行远程闭环验收。

### 6. Latest 与预发布规则

- `v0.1.0-beta.15` 是当前用户可见的 Latest，必须 `draft=false`、`prerelease=false`，并且 `releases/latest` 返回它。
- `tools/release_acceptance.py` 与 `.github/workflows/release.yml` 必须共享同一份 Latest 例外策略；切换 Latest 时两者必须一起更新并通过 CI。
- 后续 `-beta.N`、`-rc.N`、`-alpha.N` 默认 `prerelease=true`，不会悄悄取代 Latest。
- 如果将来要改变 Latest 策略，必须先更新工作流和本文件，再发布，不要只在网页上手工改一次。

### 7. 最终远程验收

必须记录以下证据后才报告完成：

```sh
python3 tools/release_acceptance.py remote \
  --repo MilchstraBe-Endless10/SourceLore \
  --tag vX.Y.Z \
  --token "$GITHUB_TOKEN"
```

检查结果必须包括：

- main 合并提交；
- CI run 及结论；
- Tag 指向的提交；
- Release URL、`draft`、`prerelease` 和 Latest 端点；
- 三类发行资产；
- ZIP 字节数与 SHA-256；
- `RELEASE_INFO.json` 的版本、Tag、文件名和校验和；
- 从远程 ZIP 安装后 `sourcelore.py --version` 与 `doctor` 的结果。

若任何远程回读失败，状态只能报告为“发布未验收”，继续修复或说明具体阻塞，不能把本地构建成功当成 GitHub 发布成功。

## 停止条件

只有在 PR 合并、Tag 推送、Release 发布、资产与校验和验证、安装器验证以及远程回读全部通过后才能停止。不要自动进入下一个仓库，也不要上传用户知识数据。
