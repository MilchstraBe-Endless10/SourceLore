# 新仓库接入前置门禁（beta17 clean install）

本门禁是 **每次接入新 GitHub 仓库前的强制步骤**。它不下载第三方整仓库、不联网、不写 SourceLore 知识资产；只在一个全新的数据根写入 `.sourcelore-intake-preflight.json`，作为随后正式 CLI 运行的交接凭据。

## 运行前提

必须使用已验证的 `v0.1.0-beta.17` 独立安装目录和官方 ZIP：

- CLI：`0.1.0-beta.17`
- Release ZIP SHA-256：`3ccf3b9043ee8e2fd65383f7b2c5ef353d53d0059d6ec67dd767259b66cce683`
- `install.py doctor --expect-version 0.1.0-beta.17` 必须返回 `ok=true`、`healthy=true`。
- 不使用当前工程 checkout。若显式传入 `--worktree`，它必须干净且不能落后 `origin/main`；dirty 或 behind 立即拒绝。

## 强制命令

将 `<NEW_DATA_ROOT>` 换成一个尚不存在或完全为空的目录；不要填现有 `SourceLore_Data`、Tobs 数据根或任何旧 `kb.db` 所在目录。

```bash
python /path/to/SourceLore/tools/intake_preflight.py \
  --required-version 0.1.0-beta.17 \
  --install-dir /path/to/beta17/installed \
  --zip /path/to/sourcelore-skill-v0.1.0-beta.17.zip \
  --data-root <NEW_DATA_ROOT> \
  --repository-url https://github.com/<owner>/<repo> \
  --repository-id <numeric-repository-id> \
  --commit <40-hex-fixed-commit>
```

如需审核工程工作树，可额外传入 `--worktree`；当前 dirty 或落后 `origin/main` 的工作树会返回非零并停止。脚本不会自动降级到旧 Beta、旧 CLI 或旧数据库。

通过后，门禁会在 `<NEW_DATA_ROOT>/.sourcelore-intake-preflight.json` 记录：

- CLI、安装目录、doctor 状态、ZIP SHA-256 和 `RELEASE_INFO.json`；
- `repository_id`、固定 `commit_sha`、canonical URL；
- 实际 `SOURCELORE_DATA_ROOT`；
- `repository_id + commit_sha` 过滤和“禁止旧库回退”规则。

此时目录中 **不应有 `kb.db`**；正式 CLI 第一次 `analyze`/写入时才会在该目录创建全新数据库。若目录非空或已有 `kb.db`，门禁返回 `DATA_ROOT_NOT_FRESH`/`DATA_ROOT_DB_EXISTS`，不得继续。

## 正式接入顺序

1. 使用门禁输出中的同一 `data_root` 设置 `SOURCELORE_DATA_ROOT`。
2. 先运行正式 CLI `analyze/plan`，再次回读 repository ID、固定 Commit、数据根和 `--version`。
3. 运行 `capture → derive → semantic-evidence → semantic-produce --dry-run → semantic-produce → semantic-query → query/answer/audit`。
4. 所有仓库查询、Blob、FTS、Fact、Claim、Semantic Proposition 必须同时按 `repository_id` 与固定 `commit_sha` 过滤；网站则使用独立 `site_id/snapshot_id` 命名空间。
5. 普通查询必须新进程回读，并确认 `network_requests=0`、`wrote_assets=0`。
6. 失败即停止并报告真实错误，不把旧数据库、旧 Beta 或不相关仓库的数据当成回退结果。

SourceLore_Data、CAS 正文、第三方正文、凭据和用户 dirty worktree 永远不上传源码 GitHub。

## 网站来源

如果链接实际是网站而不是 GitHub 仓库，仍可使用同一已批准版本/data-root 门禁，但必须明确标记网站来源，不得伪造 Repository ID 或 Commit：

```bash
python tools/intake_preflight.py \
  --source-type website \
  --required-version 0.1.0-beta.18 \
  --install-dir /path/to/beta18/installed \
  --zip /path/to/sourcelore-skill-v0.1.0-beta.18.zip \
  --data-root <NEW_DATA_ROOT> \
  --site-url https://openbot.run/news
```

manifest 只记录 `source_type=website` 和 `site_url`，不含 GitHub `repository_id/commit_sha`。通过后走正式 `web plan → discover → capture/ingest → derive → evidence → produce → query/answer/audit`；网站快照使用 `site_id/snapshot_id`，不能传给 GitHub 仓库入口。若网站返回动态、登录、no-store/noindex 或其他 retention 阻塞，必须停止在真实阻塞处并报告，不能改头、伪造 HTML 或下载整站绕过。

源码 checkout 使用 `tools/intake_preflight.py`；beta18 ZIP 安装后使用安装目录内的 `scripts/intake_preflight.py`。两者指向同一实现，避免源码与安装态门禁漂移。

OpenBot 等需要 beta18 tree 修复的任务，必须显式传 `--required-version 0.1.0-beta.18`；门禁不允许把 beta18 ZIP 冒充 beta17，也不允许自动选择旧版本。
