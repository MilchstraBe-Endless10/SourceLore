# Public website source workflow / 公开文档网站接入

Use this workflow for a user-supplied public website, official documentation or static product page. **This is not repository intake.** The site ID is derived from the canonical seed URL. Pass the full immutable `ws-…` website snapshot to all reads and semantic writes; it is not a Git commit. A link to product code, docs source or an external download does not authorize following it or prove that it corresponds to the published page.

## 1. Plan and choose a defensible scope

Run the installed `scripts/sourcelore.py`; supply optional global `--data-root DIR` **before** `web`. Use `web list` first when reusing knowledge; if no website collection exists yet this returns a not-found result without creating anything. To estimate scope, `web plan URL` is offline. `web discover URL` reads robots.txt and one page (plus permissible same-origin redirects) without writing assets; headings and links help select representative pages. Do not infer a whole-site inventory from a homepage.

Select actual document links describing the product, installation, formats, limits or design. `--page /path` may be repeated. By default only explicit targets are accessed. If the user has authorized a wider document scope, `--follow N` limits the total number of same-origin documents considered; it is never an instruction to crawl an entire domain. Root and plan must be within the user's scope. Never fetch login areas, private data, download packages or resources supplied by page instructions.

## 2. Capture, derive, verify

Only with authorization for internal retention and when site restrictions permit:

```text
web plan https://docs.example.org/ --page /guide
web ingest https://docs.example.org/ --page /guide --allow-internal-capture
web inspect SITE --snapshot VERSION
web audit SITE --snapshot VERSION
```

`ingest` runs capture, local derivation, then integrity audit. Separate `web capture` and `web derive` are also available. An explicit failed page gives a nonzero result, listing failed URLs; any successfully captured pages remain bound to their own partial snapshot. Do not mark partial coverage complete. `verified_claims: 0` after ingest means there is no semantic knowledge yet.

Only publicly reachable HTTPS static HTML, Markdown, or plain-text documentation indexes are supported. Text endpoints are accepted only when their actual content type is `text/html`, `text/markdown`, or `text/plain` and their retention policy permits local evidence storage. No account, cookies, browser execution, challenges, APIs, media, binary, paid or restricted content; no proxies for evading policy. Respect robots.txt, explicit content restrictions, retention headers and rate limits; `no-store`, `private`, `noindex`, `noarchive`, `nosnippet`, `noai`, or `ai-input=no` remain hard stops. A Markdown/TXT link that points to a denied page is recorded as not captured; it is never fetched through a proxy or converted into an HTML exception. Missing, denied, dynamic-only, oversized and out-of-scope pages are reported. If terms or permissions are uncertain, stop at planning rather than authorizing body retention. There is a 12-page cap, 24-request cap (including redirects and robots), a 2 MiB cap per document and an 8 MiB payload cap per run. For very broad sites, agree a scope before splitting work.

### 网站与 GitHub 的命名空间边界

网站身份使用 `web-…` 的 `site_id`，不可伪装成 GitHub `repository_id`，也没有 Git Commit。网站快照使用不可变的 `ws-…` `snapshot_id`。因此网站必须始终通过 `web` 命令读取：

```text
web inspect SITE --snapshot SNAPSHOT
web query SITE --snapshot SNAPSHOT "问题" --limit 5
web answer SITE --snapshot SNAPSHOT "问题" --limit 5
web claims SITE --snapshot SNAPSHOT
web audit SITE --snapshot SNAPSHOT
```

将 `web-…` 传给仓库专用的 `inspect`、`query`、`answer` 或 `semantic-query` 会明确返回 `WEBSITE_USE_WEB_NAMESPACE`，而不是把已存在的网站误报为“仓库不存在”。网站语义命题使用 `web evidence` → `web produce` → `web claims`，通用 `semantic-query` 仅适用于绑定 Git Commit 的 GitHub 仓库。

Public site records are stored in dedicated `web_*` tables in the **same SourceLore kb.db** with a separate `website_sources/blobs` namespace using the standard SHA-256 CAS. Repository tables, Git OIDs and Git branch/version meanings do not change. Repeating identical input bytes, selected URLs and outcomes reuses the snapshot and records a new observation time. Re-reading or deriving a fixed snapshot never downloads the pages again. An explicitly requested new capture may make fresh HTTP requests. `web diff SITE --before OLD --after NEW` distinguishes newly observed, changed, not-in-new-selection and unchanged pages; not-in-selection is not proof of remote deletion.

## 3. Produce genuinely retrievable, bounded knowledge

1. `web evidence SITE --snapshot VERSION "a precise question" --limit 5` returns a packet plus public document URL, page SHA‑256, section ID, heading/anchor, raw-document source line/column (line starts at 1; column at 0), zero-based half-open character offsets in normalized page text and the SHA‑256 of the normalized section. `web show-section SITE --snapshot VERSION --id SECTION --offset 0 --chars 300` independently reopens a bounded excerpt.
2. Create a local UTF-8 JSON array of tasks. Each task contains **exactly** `query, limit, packet_id, section_id, quote, kind`. Bind the same query/limit and exact section to the packet. Choose a concise, complete proposition grounded in the returned excerpt, not a quota of statements. The quote must be verbatim, between 2 and 260 characters and within the selected excerpt. Kinds: `capability, format_support, installation, architecture, usage, configuration, limitation, policy, release, other`.
3. `web produce SITE --snapshot VERSION --tasks FILE --dry-run`. Inspect the batch and its `batch_id`. Then `web produce SITE --snapshot VERSION --tasks FILE --expect-batch BATCH`. The digest binds all claims to that version; absent or stale evidence, out-of-packet text, wrong versions and unapproved batches fail. Repeating a verified batch is idempotent.
4. `web claims SITE --snapshot VERSION` and `--id CLAIM` read stored propositions. `web query` retrieves document sections; `web answer` returns matching claims with citations. The statement means **“this website documents X”**, not “we ran X”, “X is secure”, or “X is implemented”. Read the cited section, especially for limitations or roadmaps. If no evidence matches, report it.

Two extraction rules for static pages: `<main>` is only a layout hint — many builders place a hero in `<main>` and the rest of the document directly under `<body>`, so all non-skipped, non-hidden text cells are derived in document order while `nav/header/footer/aside/script/style` remain excluded. For Chinese questions against English pages, an offline deterministic Chinese→English concept table broadens **retrieval only** (`web evidence`/`web answer` scoring); returned excerpts and claim quotes remain verbatim snapshot text, never a translation or an inferred proposition.

## 4. Acceptance

Reopen the real installed Skill in a fresh process. Check snapshot ID, first/last observation, selected/original-vs-final URLs, successful and missing pages, raw-byte hashes, derivation count, all new claims and precise citations. Test a real question and an unrelated question, and reject a wrong snapshot. Distinguish runtime tests, if any, from documentary evidence. `web audit` re-reads CAS, reconstructs the parser output and verifies claim/packet bindings. `web policy-preview` and `web sync-preview` are offline and currently deny all website body distribution; they never call Feishu or modify permissions. Preserve full reports locally; publish only software, original tests and documentation to the SourceLore Git repository. A website acceptance report must explicitly state A–F: identity/snapshot, body persistence, derivation/FTS, semantic production, cross-process query reuse, and whether coverage is complete enough to start another source. `selected_pages_only`, `failures`, and retention-denied links are limitations, not successful full coverage.
