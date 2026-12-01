#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""飞书多维表格（Bitable）适配器 —— 外部投影层。

权威边界（不可协商）：
  * 本地 SourceLore 库（CAS/SQLite/Facts/Claims/Evidence/semantic_proposition）是唯一权威。
  * 本适配器只做「本地 -> 飞书」的经授权投影；不回写本地、不删本地。
  * 飞书同步失败不使本地知识生产失败或回滚。
  * 普通只读 answer/query/semantic-query 不得触发任何飞书写入——本模块不被它们导入。
  * 受限正文/证据原文/受限技术知识禁止上传；字段级 DENY 发生在网络请求之前。

实现基于飞书官方 OpenAPI（open.feishu.cn/open-apis/bitable/v1/*），
只依赖 Python 标准库 urllib，不引入未安装的 SDK。所有网络出口都经过
可注入的 transport，便于隔离测试（内存模拟 API），真实调用走 HttpTransport。
凭据只从进程环境/显式注入读取，绝不写入 Git、日志或 state。
"""

import hashlib
import json
import os
import time
import uuid
from pathlib import Path

BASE_URL = "https://open.feishu.cn/open-apis"
TOKEN_PATH = "/auth/v3/tenant_access_token/internal"
TOKEN_REFRESH_MARGIN_SEC = 30 * 60          # 剩余有效期 < 30 分钟刷新
MAX_RETRIES = 3                              # 限流/5xx 重试上限
BATCH_CREATE_LIMIT = 1000                    # 官方 batch_create 单次上限

# 字段类型映射：Schema 逻辑类型 -> 飞书 Bitable field type（官方文档枚举）
FIELD_TYPE_MAP = {
    "text": 1,            # 文本（多行文本）
    "number": 2,          # 数字
    "single_select": 3,   # 单选
    "multi_select": 4,    # 多选
    "date": 5,            # 日期
    "checkbox": 7,        # 复选框
    "hyperlink": 15,      # 超链接
    "attachment": 17,     # 附件
    "one_way_link": 18,   # 单向关联
    "formula": 20,        # 公式
    "two_way_link": 21,   # 双向关联
    "created_time": 1001, # 创建时间
    "last_modified_time": 1002,
    "created_by": 1003,
    "modified_by": 1004,
    "auto_number": 1005,  # 自动编号
}
TYPE_TO_SCHEMA = {v: k for k, v in FIELD_TYPE_MAP.items()}

# 受限内容关键词：这些字符串一旦作为值出现（非占位符），即认为泄露受限知识。
# 覆盖路径 OID/Hash/受限元信息——不是字段名前缀（字段名含这些是合法结构）。
RESTRICTED_TOKENS = (
    "file:///mnt/Server_Data",
    "file:///home/",
    "/mnt/Server_Data_Center",
    "/home/arlune_innersea",
    ".sourcelore/blobs/",
    "blob_oid=sha256:",
    "blob_sha=sha256:",
    "content_sha256=sha256:",
    "git://",                       # git 协议含远程路径/密码
    "ssh://git@",
    "BEGIN RSA PRIVATE KEY",        # 私钥
    "BEGIN OPENSSH PRIVATE KEY",
    "ghp_",                         # GitHub token
    "gho_", "ghu_", "ghs_", "ghr_",
    "xoxb-",                        # Slack webhook 等
    "feishu://",                    # 不应泄露内部资源
    "lark://",
)
# 允许的受限字段占位符（明确未同步，不是泄露）
DENY_PLACEHOLDER = "NOT_SYNCED_DENY"


class FeishuError(Exception):
    """适配器错误，code 用于机器可读契约。"""

    def __init__(self, code, message, detail=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail or {}

    def to_dict(self):
        return {"code": self.code, "message": self.message, "detail": self.detail}


def _stable_client_token(key):
    """由业务唯一键生成稳定的 uuidv4 格式 token（用于幂等，格式符合官方 v4 要求）。"""
    h = hashlib.md5(str(key).encode("utf-8")).hexdigest()
    # 强制 version nibble=4、variant nibble 落在 8/9/a/b，满足标准 uuidv4 字符串格式
    return f"{h[0:8]}-{h[8:12]}-4{h[13:16]}-a{h[17:20]}-{h[20:32]}"


class HttpTransport:
    """真实 HTTP transport（stdlib urllib）。"""

    def __init__(self, timeout=20):
        self.timeout = timeout

    def request(self, method, url, headers=None, body=None):
        import urllib.request
        import urllib.error
        data = None
        hdrs = dict(headers or {})
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json; charset=utf-8")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return resp.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                parsed = json.loads(raw) if raw else {}
            except Exception:
                parsed = {"msg": raw}
            return e.code, parsed


class Credentials:
    """飞书凭据：只从环境/显式注入读取，禁止序列化。"""

    ENV_APP_ID = "SOURCELORE_FEISHU_APP_ID"
    ENV_APP_SECRET = "SOURCELORE_FEISHU_APP_SECRET"

    def __init__(self, app_id=None, app_secret=None):
        self.app_id = app_id or os.environ.get(self.ENV_APP_ID) or ""
        self.app_secret = app_secret or os.environ.get(self.ENV_APP_SECRET) or ""

    def is_complete(self):
        return bool(self.app_id and self.app_secret)

    def describe(self):
        """只回显是否配置，绝不回显密钥值。"""
        return {
            "app_id_configured": bool(self.app_id),
            "app_secret_configured": bool(self.app_secret),
            "source": "environment:" + self.ENV_APP_ID,
        }


class FeishuBitableAdapter:
    """飞书 Bitable 适配器：token 管理 + 资源 CRUD + 授权门禁 + 断点恢复。"""

    def __init__(self, credentials=None, transport=None, state_path=None,
                 space_authorized=False, tenant=None, space=None):
        self.credentials = credentials or Credentials()
        self.transport = transport if transport is not None else HttpTransport()
        self.state_path = Path(state_path) if state_path else None
        self.space_authorized = bool(space_authorized)
        self.tenant = tenant
        self.space = space
        self._token = None
        self._token_expire_at = 0.0
        self.write_requests = 0        # 写请求计数（供验收/日志）
        self._index_cache: dict[tuple[str, str], dict[str, str]] = {}
        self.state = self._load_state()

    # ---------- 断点恢复 state ----------
    def _load_state(self):
        empty = {
            "schema_version": "feishu-bitable-schema/1",
            "phase": "NOT_STARTED",
            "completed_steps": [],
            "app_token": None,
            "tables": {},        # table name -> table_id
            "fields": {},        # table name -> {field_name: field_id}
            "views": {},         # table name -> [view_id]
            "last_error": None,
        }
        if not self.state_path or not self.state_path.exists():
            return empty
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                empty.update(data)
        except Exception:
            pass
        return empty

    def save_state(self):
        if not self.state_path:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.state_path)

    def mark_step(self, step, **extra):
        if step not in self.state["completed_steps"]:
            self.state["completed_steps"].append(step)
        for k, v in extra.items():
            self.state[k] = v
        self.state["last_error"] = None
        self.save_state()

    # ---------- 配置与授权 ----------
    def check_config(self):
        result = {
            "ok": self.credentials.is_complete() and self.space_authorized,
            "credentials": self.credentials.describe(),
            "space_authorized": self.space_authorized,
            "tenant": self.tenant,
            "space": self.space,
            "token_cached": bool(self._token),
        }
        if not self.credentials.is_complete():
            result["reason"] = "CREDENTIALS_MISSING"
        elif not self.space_authorized:
            result["reason"] = "FEISHU_SPACE_NOT_AUTHORIZED"
        return result

    def _require_write_auth(self):
        if not self.credentials.is_complete():
            raise FeishuError("CREDENTIALS_MISSING", "飞书凭据未配置")
        if not self.space_authorized:
            # 空间未授权：写请求在发出之前即拒绝（Gate 9 / EXT-FEISHU-01 G4）
            raise FeishuError("AUTH_DENIED", "飞书空间未显式授权，拒绝写入")

    # ---------- Token ----------
    def _get_token(self, force=False):
        if not force and self._token and time.time() < self._token_expire_at:
            return self._token
        if not self.credentials.is_complete():
            raise FeishuError("CREDENTIALS_MISSING", "获取 Token 需要 App ID/Secret")
        status, resp = self.transport.request(
            "POST", BASE_URL + TOKEN_PATH,
            body={"app_id": self.credentials.app_id,
                  "app_secret": self.credentials.app_secret})
        if status != 200 or not isinstance(resp, dict) or resp.get("code") not in (0, None):
            raise FeishuError("TOKEN_FAILED", "获取 tenant_access_token 失败",
                              {"status": status, "code": resp.get("code") if isinstance(resp, dict) else None})
        token = resp.get("tenant_access_token") or resp.get("data", {}).get("tenant_access_token")
        if not token:
            raise FeishuError("TOKEN_FAILED", "响应缺少 tenant_access_token")
        expire = resp.get("expire") or 7200
        self._token = token
        self._token_expire_at = time.time() + max(60, int(expire) - TOKEN_REFRESH_MARGIN_SEC)
        return token

    # ---------- 统一请求 ----------
    def _request(self, method, path, *, body=None, params=None, write=False, retry=True):
        if write:
            self._require_write_auth()
        url = BASE_URL + path
        if params:
            from urllib.parse import urlencode
            url += "?" + urlencode(params)
        headers = {"Authorization": "Bearer " + self._get_token()}
        if write:
            # 受限 token 扫描：所有写请求在发送前扫描（不绕过 DENY）
            self._scan_restricted(body)
            self.write_requests += 1
        status, resp = self.transport.request(method, url, headers=headers, body=body)
        # Token 过期（99991663/99991664 或 401）-> 刷新重试一次
        code = resp.get("code") if isinstance(resp, dict) else None
        token_expired = status in (401,) or code in (99991663, 99991664, 99991661)
        if token_expired and retry:
            self._get_token(force=True)
            return self._request(method, path, body=body, params=params,
                                 write=write, retry=False)
        # 限流(99991400/429) 或 5xx -> 退避重试
        transient = status >= 500 or code in (99991400, 1254290)
        if transient and retry:
            for attempt in range(1, MAX_RETRIES + 1):
                time.sleep(0.3 * attempt)
                status, resp = self.transport.request(method, url, headers=headers, body=body)
                code = resp.get("code") if isinstance(resp, dict) else None
                if not (status >= 500 or code in (99991400, 1254290)):
                    break
        if isinstance(resp, dict) and code not in (0, None):
            raise FeishuError("API_ERROR", f"飞书 API 返回错误码 {code}: {resp.get('msg', '')}",
                              {"status": status, "code": code, "msg": resp.get("msg", "")})
        if status >= 400:
            raise FeishuError("HTTP_ERROR", f"飞书 API HTTP {status}",
                              {"status": status})
        data = resp.get("data", {}) if isinstance(resp, dict) else {}
        return data if isinstance(data, dict) else {}

    def _scan_restricted(self, payload):
        """受限 token 扫描：只拒绝受限 token 作为真实值出现（非占位符）。

        扫的是 **值** 不是键：字段名 `SL_proposition_text_受限` 含 token 子串是合法结构，
        但值不能是受限正文/证据原文/路径/OID/hash——除非值就是 DENY_PLACEHOLDER。
        """
        def _walk(obj, path=""):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    yield from _walk(v, f"{path}.{k}" if path else k)
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    yield from _walk(v, f"{path}[{i}]")
            elif isinstance(obj, str):
                if obj == DENY_PLACEHOLDER:
                    return
                for token in RESTRICTED_TOKENS:
                    if token in obj:
                        raise FeishuError(
                            "RESTRICTED_LEAK_BLOCKED",
                            f"写请求在 {path} 处含受限 token {token!r}（值以真实内容发送），"
                            f"已在网络请求前拦截")
        if payload is None:
            return
        list(_walk(payload))   # 触发生成器执行；命中 token 会 raise

    # ---------- 字段级授权门禁 ----------
    def authorize_field(self, field_spec, value, *, distribution_allowed=False,
                        copy_permitted=False, explicit_auth=False):
        """返回 (allowed, reason, final_value)。DENY 发生在写请求之前。"""
        perm = field_spec.get("perm", "AUTO")
        if perm == "HUMAN":
            return False, "HUMAN_FIELD", None
        if perm == "REVIEW":
            if not explicit_auth:
                return False, "REVIEW_NEEDS_AUTH", None
        # 受限内容：复制/分发授权任一不满足 -> 强制占位符
        if field_spec.get("restricted") or field_spec.get("source", "").endswith("_受限"):
            if not (distribution_allowed and copy_permitted):
                return True, "DENY_PLACEHOLDER", DENY_PLACEHOLDER
        return True, "OK", value

    # ---------- 多维表格 App ----------
    def create_app(self, name, folder_token=None):
        body = {"name": name}
        if folder_token:
            body["folder_token"] = folder_token
        data = self._request("POST", "/bitable/v1/apps", body=body, write=True)
        app_token = data.get("app", {}).get("app_token") or data.get("app_token")
        if not app_token:
            raise FeishuError("APP_CREATE_FAILED", "创建多维表格未返回 app_token", data)
        self.mark_step("app_created", app_token=app_token)
        return app_token

    def get_app(self, app_token):
        return self._request("GET", f"/bitable/v1/apps/{app_token}")

    # ---------- 数据表 ----------
    def list_tables(self, app_token):
        data = self._request("GET", f"/bitable/v1/apps/{app_token}/tables")
        return data.get("items", [])

    def create_table(self, app_token, name, fields=None, default_view_name="表格视图"):
        """fields: [{field_name, type, property?}]，索引字段必须第一个且为非关联类型。"""
        table = {"name": name}
        if fields is not None:
            table["fields"] = fields
            if default_view_name:
                table["default_view_name"] = default_view_name
        data = self._request("POST", f"/bitable/v1/apps/{app_token}/tables",
                             body={"table": table}, write=True)
        table_id = data.get("table", {}).get("table_id") or data.get("table_id")
        if not table_id:
            raise FeishuError("TABLE_CREATE_FAILED", f"创建数据表 {name} 未返回 table_id", data)
        self.state.setdefault("tables", {})[name] = table_id
        self.save_state()
        return table_id, data.get("default_view_id"), data.get("field_id_list", [])

    # ---------- 字段 ----------
    def list_fields(self, app_token, table_id):
        data = self._request("GET", f"/bitable/v1/apps/{app_token}/tables/{table_id}/fields")
        return data.get("items", [])

    def create_field(self, app_token, table_id, field_name, field_type,
                     *, property_=None, idempotency_key=None):
        body = {"field_name": field_name, "type": field_type}
        if property_:
            body["property"] = property_
        params = {}
        if idempotency_key:
            params["client_token"] = _stable_client_token(idempotency_key)
        data = self._request(
            "POST", f"/bitable/v1/apps/{app_token}/tables/{table_id}/fields",
            body=body, params=params, write=True)
        return data.get("field", {}).get("field_id") or data.get("field_id")

    # ---------- 视图 ----------
    def create_view(self, app_token, table_id, view_name, view_type="grid",
                    idempotency_key=None):
        body = {"view_name": view_name, "view_type": view_type}
        data = self._request(
            "POST", f"/bitable/v1/apps/{app_token}/tables/{table_id}/views",
            body=body, write=True)
        view = data.get("view", {}) or {}
        return view.get("view_id") or data.get("view_id")

    def list_views(self, app_token, table_id):
        data = self._request("GET", f"/bitable/v1/apps/{app_token}/tables/{table_id}/views")
        return data.get("items", [])

    # ---------- 记录 ----------
    def list_records(self, app_token, table_id, params=None):
        data = self._request(
            "GET", f"/bitable/v1/apps/{app_token}/tables/{table_id}/records",
            params=params)
        return data.get("items", [])

    def list_all_records(self, app_token, table_id, *, page_size: int = 500):
        """分页扫全表（飞书 records 列表默认只给一页，不能当成全量）。"""
        pt = ""
        while True:
            params = {"page_size": min(max(1, page_size), 500)}
            if pt:
                params["page_token"] = pt
            data = self._request(
                "GET", f"/bitable/v1/apps/{app_token}/tables/{table_id}/records",
                params=params)
            for rec in data.get("items") or []:
                yield rec
            if not data.get("has_more"):
                return
            pt = data.get("page_token") or ""
            if not pt:
                return

    def reset_identity_index(self):
        """新一轮同步开始时调用：丢弃缓存，下次 upsert 重新分页扫描。"""
        self._index_cache = {}

    def _identity_index(self, app_token, table_id, identity_field) -> dict[str, str]:
        """{identity 值: record_id}，每表每字段一跑只扫一次。

        为什么要改：原先 upsert 每条记录都 list_records 一次（0(n^2) 读），
        35 条命题就要 35 次列表请求，一轮全量同步要跑 6 分钟；
        而且 list_records 只返回**第一页**，表一旦超过默认页就会看不到
        后面的记录 -> 重复新增。分页 + 缓存同时修掉这两个问题。
        """
        key = (table_id, identity_field)
        idx = self._index_cache.get(key)
        if idx is None:
            idx = {}
            for rec in self.list_all_records(app_token, table_id):
                f = rec.get("fields") or {}
                val = f.get(identity_field)
                if isinstance(val, dict):
                    val = val.get("text") or val.get("name") or ""
                elif isinstance(val, list):
                    val = "".join(str(x.get("text", x)) if isinstance(x, dict) else str(x)
                                  for x in val)
                idx[str(val)] = rec.get("record_id")
            self._index_cache[key] = idx
        return idx

    def batch_create_records(self, app_token, table_id, records, idempotency_key=None):
        """records: [{"fields": {...}}]，单次 <= 1000。"""
        if len(records) > BATCH_CREATE_LIMIT:
            raise FeishuError("BATCH_LIMIT", f"单次最多 {BATCH_CREATE_LIMIT} 条记录")
        params = {}
        if idempotency_key:
            params["client_token"] = _stable_client_token(idempotency_key)
        data = self._request(
            "POST", f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create",
            body={"records": records}, params=params, write=True)
        return data.get("records", [])

    def batch_update_records(self, app_token, table_id, records, idempotency_key=None):
        """records: [{"record_id": ..., "fields": {...}}]，只覆盖传入字段。"""
        params = {}
        if idempotency_key:
            params["client_token"] = _stable_client_token(idempotency_key)
        data = self._request(
            "POST", f"/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_update",
            body={"records": records}, params=params, write=True)
        return data.get("records", [])

    # ---------- 仪表盘（官方仅「复制」接口，无从零创建） ----------
    def dashboard_copy(self, app_token, source_block_id, name=None):
        """官方仅提供复制仪表盘接口；无 source_block_id 时返回 NOT_SUPPORTED。"""
        if not source_block_id:
            raise FeishuError(
                "DASHBOARD_CREATE_NOT_SUPPORTED",
                "飞书官方 OpenAPI 未提供从零创建仪表盘接口，仅有复制接口；"
                "需用户提供模板 block_id 或经用户授权的浏览器操作")
        body = {}
        if name:
            body["name"] = name
        data = self._request(
            "POST", f"/bitable/v1/apps/{app_token}/dashboards/{source_block_id}/copy",
            body=body or None, write=True)
        return data.get("block_id") or data.get("dashboard", {}).get("block_id")

    # ---------- 幂等 upsert ----------
    def upsert(self, app_token, table_id, unique_key, fields, *, identity_field="SL_repository_id"):
        """按唯一身份幂等新增/更新：存在则更新（只覆盖传入 fields），否则新增。

        匹配看的是 `fields[identity_field]` 的真实值（unique_key 只当幂等 token 用）。
        """
        key_val = fields.get(identity_field)
        if isinstance(key_val, dict):
            key_val = key_val.get("text") or key_val.get("name") or ""
        idx = self._identity_index(app_token, table_id, identity_field)
        hit = idx.get(str(key_val))
        if hit:
            self.batch_update_records(
                app_token, table_id,
                [{"record_id": hit, "fields": fields}],
                idempotency_key=f"update:{unique_key}")
            return "UPDATED", hit
        created = self.batch_create_records(
            app_token, table_id, [{"fields": fields}],
            idempotency_key=f"create:{unique_key}")
        rid = created[0].get("record_id") if created else None
        if rid:
            idx[str(key_val)] = rid   # 本轮新建的也进索引，避免同轮重复建
        return "CREATED", rid
