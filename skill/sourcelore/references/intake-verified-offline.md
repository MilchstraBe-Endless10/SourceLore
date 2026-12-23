# 固定提交接入：离线复用与验收
- 固定 GitHub repository ID、Commit 与清单。数值区分仓、提交、文件路径、唯一 CAS Blob、派生片段和实际索引行。未跑的程序或测试不算运行验证。
- JavaScript/TypeScript 静态分析请核对工程 requirements-treesitter.txt；若已有工程 .venv，用它的 bin/python 启动正式 sourcelore.py。不运行被采集工程。逐文件检查 parser_status：PARSER_UNAVAILABLE 不代表没有符号。
- 已注册且已捕获的文件可用 analyze <GitHub URL> --commit <sha> --include-content --offline --content-path <path> 重复指定路径。只重新抽取同仓同提交已经验证的 CAS，不联网，不把缺失内容改标为成功。不切换身份或网络绕过限流。
- 再执行 derive <仓库ID> --commit <sha>，检查 section_index.ok、indexed==present，并与 UTF-8 半开字节范围逐段对上。树结构不代表动态调用。
- semantic-evidence 检索须匹配实际证据，再凭相同 packet_id 做 semantic-produce dry-run 和生产。相同命题更新证据以追加新版本保存；code_text_only/config_text_only 表示材料种类，不是运行验证，也不放开分发。
- feishu policy-preview 与 feishu sync-preview 可用 --repository-id <id> --commit <sha> 做本地预览；不能把预览当作同步。audit 缺凭据或空间授权时应如实报告，不进行远端操作。
