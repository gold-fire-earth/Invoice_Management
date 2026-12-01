"""统一身份（Wayne Apps ID）客户端：授权码 + PKCE 流程。

身份服务是外部依赖，本模块只做四件事：
  1. 拼 /authorize 地址（state + PKCE S256）
  2. 服务端换令牌 /api/token（secret 只在这里用，绝不进前端）
  3. 读 /api/me
  4. 拼 /logout 地址

ID_BASE 未设置 → SSO_ENABLED 为 False，整套流程关闭，行为与原来一致。
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from urllib.parse import quote, urlencode, urlparse

import requests

STATE_COOKIE = "fapiao_sso_state"
STATE_TTL = 120


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


ID_BASE = _env("ID_BASE").rstrip("/")
CLIENT_ID = _env("ID_CLIENT_ID", "fapiaohe")
CLIENT_SECRET = _env("ID_CLIENT_SECRET")
REDIRECT_URI = _env("ID_REDIRECT_URI")
SSO_ENABLED = bool(ID_BASE)

# break-glass：SSO 开启时，本地用户名密码登录是否保留（默认保留，身份服务挂了还能进）
ALLOW_LOCAL_LOGIN = _env("ALLOW_LOCAL_LOGIN", "1").lower() not in ("0", "false", "no", "off")


def local_login_allowed() -> bool:
    """SSO 关闭时行为与原来完全一致；SSO 开启时由 ALLOW_LOCAL_LOGIN 决定。"""
    return (not SSO_ENABLED) or ALLOW_LOCAL_LOGIN


class SSOError(Exception):
    """某一步失败；step 是给用户看的中文环节名，message 是原因（不含 secret）。"""

    def __init__(self, step: str, message: str):
        super().__init__(f"{step}：{message}")
        self.step = step
        self.message = message


def new_state() -> str:
    return secrets.token_urlsafe(32)


def new_verifier() -> str:
    return secrets.token_urlsafe(64)


def challenge_for(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def build_authorize_url(state: str, verifier: str) -> str:
    query = urlencode({
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "state": state,
        "code_challenge": challenge_for(verifier),
        "code_challenge_method": "S256",
    })
    return f"{ID_BASE}/authorize?{query}"


def exchange_code(code: str, verifier: str) -> str:
    """服务端换 access_token。任何网络/协议错误都转成 SSOError，由路由渲染错误页。"""
    try:
        resp = requests.post(
            f"{ID_BASE}/api/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT_URI,
                "code_verifier": verifier,
            },
            auth=(CLIENT_ID, CLIENT_SECRET),
            timeout=5,
        )
    except requests.RequestException as exc:
        raise SSOError("连接身份服务", f"无法访问 {ID_BASE}（{type(exc).__name__}）") from exc
    if resp.status_code != 200:
        raise SSOError("换取令牌", f"身份服务返回 {resp.status_code}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise SSOError("换取令牌", "身份服务返回的不是 JSON") from exc
    token = data.get("access_token")
    if not token:
        raise SSOError("换取令牌", "响应里没有 access_token")
    return token


def fetch_me(access_token: str) -> dict:
    try:
        resp = requests.get(
            f"{ID_BASE}/api/me",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=5,
        )
    except requests.RequestException as exc:
        raise SSOError("读取身份", f"无法访问 {ID_BASE}（{type(exc).__name__}）") from exc
    if resp.status_code != 200:
        raise SSOError("读取身份", f"身份服务返回 {resp.status_code}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise SSOError("读取身份", "身份服务返回的不是 JSON") from exc
    if not isinstance(data, dict) or not data.get("sub"):
        raise SSOError("读取身份", "响应里缺少 sub")
    return data


def logout_url() -> str:
    """登出后回到发票盒登录页；同源取自注册的 redirect_uri，不信任 Host 头。"""
    back = "/#/login"
    if REDIRECT_URI:
        parsed = urlparse(REDIRECT_URI)
        if parsed.scheme and parsed.netloc:
            back = f"{parsed.scheme}://{parsed.netloc}/#/login"
    return f"{ID_BASE}/logout?post_logout_redirect_uri={quote(back, safe='')}"


# ---------- 临时 state/verifier cookie（签名，不进数据库） ----------

# 没配 client_secret 时用进程内随机值（仅开发/E2E；生产必须配 secret）
_FALLBACK_KEY = secrets.token_urlsafe(32)


def _sign(payload: bytes) -> str:
    key = (CLIENT_SECRET or _FALLBACK_KEY).encode("utf-8")
    return base64.urlsafe_b64encode(
        hmac.new(key, payload, hashlib.sha256).digest()).decode("ascii").rstrip("=")


def issue_state_cookie(state: str, verifier: str, next_path: str) -> str:
    payload = json.dumps({
        "state": state,
        "verifier": verifier,
        "next": next_path,
        "exp": int(time.time()) + STATE_TTL,
    }, separators=(",", ":")).encode("utf-8")
    raw = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    return f"{raw}.{_sign(payload)}"


def read_state_cookie(value: str | None) -> dict | None:
    if not value or "." not in value:
        return None
    raw, sig = value.rsplit(".", 1)
    try:
        padded = raw + "=" * (-len(raw) % 4)
        payload = base64.urlsafe_b64decode(padded.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return None
    if not hmac.compare_digest(sig, _sign(payload)):
        return None
    try:
        data = json.loads(payload)
    except ValueError:
        return None
    if not isinstance(data, dict) or int(data.get("exp", 0)) < int(time.time()):
        return None
    if not data.get("state") or not data.get("verifier"):
        return None
    return data


def safe_next(value: str | None) -> str:
    """站内相对路径白名单：必须是单个 / 开头，不含 //、反斜杠、控制字符。"""
    if not value:
        return "/"
    value = value.strip()
    if len(value) > 500 or not value.startswith("/"):
        return "/"
    if value.startswith("//") or "\\" in value:
        return "/"
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        return "/"
    return value


# ---------- 授权码一次性使用（单进程内存表，与登录限速同策略） ----------

_used_codes: dict[str, float] = {}
_USED_TTL = 600


def mark_code_used(code: str) -> bool:
    """第一次见到返回 True；重复使用返回 False。"""
    now = time.time()
    for key, exp in list(_used_codes.items()):
        if exp < now:
            _used_codes.pop(key, None)
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
    if digest in _used_codes:
        return False
    _used_codes[digest] = now + _USED_TTL
    return True
