# GitLab canonical 接入工作流

当项目上游在 GitLab（例如 FUTO GitLab 上的 Grayjay，canonical 项目 `https://gitlab.futo.org/videostreaming/grayjay`，Project ID 122，`master`），而 GitHub 上只有只读镜像时，不得以 GitHub 镜像冒充 canonical 源。用 `gitlab-analyze` 建立 GitLab 固定 Commit 证据链；GitHub 镜像若已入库，应保留并明确标注为镜像，不与 `gitlab:122` 混用身份。

## 适用范围与硬边界

- 仅允许 `gitlab.futo.org` + `/api/v4/`；其他 GitLab 主机一律拒绝，不提供任意主机参数。
- 令牌只从环境变量 `GITLAB_TOKEN` 读取，绝不写入 URL、参数或日志；公开项目用 `--no-token`。
- 单一 `GitHubRequestBudget`，GitLab 限流头映射为 `x-ratelimit-*`，不绕过预算；默认 `--max-requests 40`。
- 树采集 `recursive=true&per_page=100&page=N&ref=<commit>`，由 `X-Next-Page` 驱动并交叉核对 `X-Total/X-Total-Pages`，状态为 `COMPLETE/PARTIAL/INCOMPLETE`。
- blob 经 `/repository/blobs/<sha>?ref=<commit>` base64 解码，校验 Git OID、SHA-256、字节长度、固定 Commit 与来源身份。
- REST v4 不暴露 `commit.tree.sha`，故 `root_tree_sha=None`、`tree_query_ref=commit_sha`；二者不可互换或相等。
- 不调用 `status.record_operation()`（该函数写死 `DEFAULT_DATA_ROOT`，会误导主库状态）；不调用 GitHub 专用 `_preflight_budget`。

## 正式命令

```bash
python3 src/skill_interface/cli.py --data-root <独立根> \
  gitlab-analyze https://gitlab.futo.org/videostreaming/grayjay \
  --commit <sha> --max-requests 40 --include-content --license-known --no-token \
  --content-path README.md
```

`analyze --provider gitlab` 为等价别名。常用参数：`--ref`、`--commit`、`--identity-only`、`--offline`、`--refresh`、`--path`、`--content-path`（可重复）、`--include-content`、`--license-known`、`--no-token`。

采集后用离线链完成派生与问答：`derive <repository_id>` → `query claims` / `answer` / `audit`，全过程 `network_requests=0`、不写知识正文。仓库身份为 `gitlab:<project_id>`，与 GitHub 数字 ID 命名空间严格隔离。

## 证据语义

- 项目自述与 README 文本属于文档自述等级；不因采集成功而升级为运行时事实。
- `license=None` 表示 GitLab API 未声明许可，不等于「无许可」；分布标记 `distribution_allowed=False`。
- `--offline` 复用已有快照，零网络；缓存不存在时失败关闭，不静默补网。
