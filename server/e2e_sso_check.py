# E2E：统一身份（SSO）流程——假身份服务 + 临时数据目录，不碰真实数据
import base64
import hashlib
import json
import os
import secrets
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

import requests

from e2e_common import TempServer, bootstrap, login

CLIENT_ID = "fapiaohe"
CLIENT_SECRET = "e2e-secret-not-real"


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _challenge(verifier: str) -> str:
    return _b64url(hashlib.sha256(verifier.encode("ascii")).digest())


class IdState:
    def __init__(self):
        self.codes = {}       # code -> {challenge, redirect_uri, sub, used}
        self.tokens = {}      # token -> claims
        self.current_sub = "u_wayne"
        self.current_username = "wayne"
        self.fail_token = False
        self.authorize_calls = []
        self.logout_calls = []


class IdHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status, body=b"", headers=None):
        self.send_response(status)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, status, obj):
        body = json.dumps(obj).encode()
        self._send(status, body, {"Content-Type": "application/json"})

    def _redirect(self, location):
        self._send(302, b"", {"Location": location})

    def do_GET(self):
        st = self.server.state
        parsed = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        if parsed.path == "/authorize":
            st.authorize_calls.append(q)
            required = ("client_id", "redirect_uri", "response_type",
                        "state", "code_challenge", "code_challenge_method")
            if any(k not in q or not q[k] for k in required):
                return self._json(400, {"error": "invalid_request"})
            if q["client_id"] != CLIENT_ID or q["response_type"] != "code":
                return self._json(400, {"error": "invalid_client"})
            if q["code_challenge_method"] != "S256":
                return self._json(400, {"error": "invalid_request", "detail": "PKCE required"})
            code = secrets.token_urlsafe(16)
            st.codes[code] = {
                "challenge": q["code_challenge"],
                "redirect_uri": q["redirect_uri"],
                "sub": st.current_sub,
                "username": st.current_username,
                "used": False,
            }
            loc = f"{q['redirect_uri']}?code={quote(code)}&state={quote(q['state'])}"
            return self._redirect(loc)

        if parsed.path == "/api/me":
            auth = self.headers.get("Authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else ""
            claims = st.tokens.get(token)
            if not claims:
                return self._json(401, {"error": "invalid_token"})
            return self._json(200, claims)

        if parsed.path == "/logout":
            st.logout_calls.append(q.get("post_logout_redirect_uri", ""))
            return self._redirect(q.get("post_logout_redirect_uri") or "/")

        return self._json(404, {"error": "not_found"})

    def do_POST(self):
        st = self.server.state
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length).decode()
        form = {k: v[0] for k, v in parse_qs(body).items()}

        if parsed.path != "/api/token":
            return self._json(404, {"error": "not_found"})

        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Basic "):
            return self._json(401, {"error": "invalid_client"})
        try:
            user, _, pw = base64.b64decode(auth[6:]).decode().partition(":")
        except Exception:
            return self._json(401, {"error": "invalid_client"})
        if (user, pw) != (CLIENT_ID, CLIENT_SECRET):
            return self._json(401, {"error": "invalid_client"})
        if st.fail_token:
            return self._json(503, {"error": "temporarily_unavailable"})
        if form.get("grant_type") != "authorization_code":
            return self._json(400, {"error": "unsupported_grant_type"})

        entry = st.codes.get(form.get("code"))
        if not entry or entry["used"]:
            return self._json(400, {"error": "invalid_grant", "detail": "code used"})
        if form.get("redirect_uri") != entry["redirect_uri"]:
            return self._json(400, {"error": "invalid_grant", "detail": "redirect mismatch"})
        if _challenge(form.get("code_verifier", "")) != entry["challenge"]:
            return self._json(400, {"error": "invalid_grant", "detail": "pkce mismatch"})

        entry["used"] = True
        token = secrets.token_urlsafe(24)
        st.tokens[token] = {
            "sub": entry["sub"],
            "preferred_username": entry["username"],
            "name": entry["username"].capitalize(),
            "resident_no": 7,
            "role": "owner",
            "tier": 3,
            "apartment": {"building": "B", "unit": "302"},
            "entitlements": ["fapiaohe:read", "fapiaohe:write"],
            "exp": 4102444800,
        }
        return self._json(200, {"access_token": token, "token_type": "Bearer",
                                "expires_in": 900})


class FakeId:
    def __init__(self):
        self.state = IdState()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), IdHandler)
        self.httpd.state = self.state
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


def _sso_env(id_base):
    return {
        "ID_BASE": id_base,
        "ID_CLIENT_ID": CLIENT_ID,
        "ID_CLIENT_SECRET": CLIENT_SECRET,
    }


def _bootstrap_admin(s, B, username="admin", password="e2e-admin-pw"):
    return bootstrap(s, B, username=username, password=password)


def _start_login(s, B):
    """GET /auth/login 并返回 (state, authorize_url)。"""
    r = s.get(f"{B}/auth/login?next=/", allow_redirects=False)
    assert r.status_code == 302, r.text
    loc = r.headers["Location"]
    assert loc.startswith("http"), loc
    state = parse_qs(urlparse(loc).query)["state"][0]
    return state, loc


def _login_flow(s, B, id_base):
    """完整来回：/ → /auth/login → 假 id /authorize → 回调 → 回到 /。"""
    r = s.get(f"{B}/", allow_redirects=False)
    assert r.status_code == 302 and "/auth/login" in r.headers["Location"], r.status_code
    r = s.get(f"{B}{r.headers['Location']}", allow_redirects=False)
    assert r.status_code == 302 and r.headers["Location"].startswith(id_base + "/authorize"), r.text
    r = s.get(r.headers["Location"], allow_redirects=False)
    assert r.status_code == 302, r.text
    callback = r.headers["Location"]
    assert callback.startswith(B + "/auth/callback"), callback
    r = s.get(callback, allow_redirects=False)
    assert r.status_code == 302, r.text
    assert r.headers["Location"] == "/", r.headers["Location"]
    return r


# ① 回归：ID_BASE 未设置 → 与原来完全一致（本地登录、SSO 关闭、/ 不跳转）
with TempServer(port=8011, env={"ID_BASE": ""}) as srv:
    B = srv.base
    s = requests.Session()
    st = s.get(f"{B}/api/auth/status").json()
    assert st["sso"] == {"enabled": False, "login_url": "/auth/login",
                         "logout_url": "/auth/logout"}, st
    assert st["allow_local_login"] is True, st
    assert s.get(f"{B}/", allow_redirects=False).status_code != 302
    _bootstrap_admin(s, B)
    login(s, B, "admin", "e2e-admin-pw")
    assert s.get(f"{B}/api/invoices").status_code == 200
    r = s.get(f"{B}/auth/logout", allow_redirects=False)
    assert r.status_code == 302 and r.headers["Location"] == "/#/login"
    assert s.get(f"{B}/api/auth/status").json()["user"] is None
    print("① 回归：ID_BASE 未设 → SSO 关闭、本地登录照常、/ 不跳转 ✓")

# ② 完整 SSO 流程 + 审计落库 + 登出走统一登出
with FakeId() as fake, TempServer(port=8012, env={
        **_sso_env(fake.base),
        "ID_REDIRECT_URI": "http://127.0.0.1:8012/auth/callback"}) as srv:
    B = srv.base
    s = requests.Session()
    fake.state.current_sub = "u_wayne"
    fake.state.current_username = "wayne"
    _login_flow(s, B, fake.base)
    st = s.get(f"{B}/api/auth/status").json()
    assert st["user"] and st["user"]["username"] == "wayne", st
    assert st["needs_bootstrap"] is False
    assert s.get(f"{B}/api/invoices").status_code == 200
    # SSO 用户没有本地密码：本地登录必须 401（不能 500）
    r = requests.post(f"{B}/api/auth/login", json={"username": "wayne", "password": "whatever"})
    assert r.status_code == 401, r.text
    # 授权请求带齐契约参数，且 secret 不在 URL 里
    call = fake.state.authorize_calls[-1]
    assert call["client_id"] == CLIENT_ID and call["code_challenge_method"] == "S256"
    assert "client_secret" not in call and "secret" not in json.dumps(call)
    # 审计：sub + result
    conn = sqlite3.connect(os.path.join(srv.tmp, "invoice.db"))
    row = conn.execute("SELECT external_id, success FROM auth_event"
                       " WHERE event='sso_login' ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    assert row == ("u_wayne", 1), row
    # 登出：服务端销毁会话 + 302 到身份服务，post_logout 回登录页
    r = s.get(f"{B}/auth/logout", allow_redirects=False)
    assert r.status_code == 302 and r.headers["Location"].startswith(fake.base + "/logout"), r.headers
    assert s.get(f"{B}/api/auth/status").json()["user"] is None
    # 跟随到假身份服务的 /logout，确认 post_logout_redirect_uri 指回登录页
    s.get(r.headers["Location"], allow_redirects=False)
    assert fake.state.logout_calls and fake.state.logout_calls[-1].endswith("/#/login")
    print("② 完整流程：/ → 302 → 假 id → 回调 → 回原页；审计留痕；登出销毁会话 ✓")

# ③ state 不匹配 → 400 且没有新会话
with FakeId() as fake, TempServer(port=8013, env={
        **_sso_env(fake.base),
        "ID_REDIRECT_URI": "http://127.0.0.1:8013/auth/callback"}) as srv:
    B = srv.base
    s = requests.Session()
    state, _ = _start_login(s, B)
    r = s.get(f"{B}/auth/callback?code=fake-code&state=not-the-state", allow_redirects=False)
    assert r.status_code == 400, r.status_code
    assert "重试" in r.text
    assert "fapiao_session" not in s.cookies
    assert s.get(f"{B}/api/auth/status").json()["user"] is None
    print("③ state 不匹配 → 400 错误页，未建会话 ✓")

# ④ 同一 sub 回调两次 → user 表仍只有一行（upsert 幂等）
with FakeId() as fake, TempServer(port=8014, env={
        **_sso_env(fake.base),
        "ID_REDIRECT_URI": "http://127.0.0.1:8014/auth/callback"}) as srv:
    B = srv.base
    fake.state.current_sub = "u_dup"
    fake.state.current_username = "dup"
    for _ in range(2):
        s = requests.Session()
        _login_flow(s, B, fake.base)
        assert s.get(f"{B}/api/auth/status").json()["user"]["username"] == "dup"
    conn = sqlite3.connect(os.path.join(srv.tmp, "invoice.db"))
    count = conn.execute("SELECT COUNT(*) FROM user WHERE external_id='u_dup'").fetchone()[0]
    conn.close()
    assert count == 1, count
    print("④ 同一 sub 两次登录 → user 仍一行（upsert 幂等）✓")

# ⑤ next 开放重定向被丢弃 → 回落到 /
with FakeId() as fake, TempServer(port=8015, env={
        **_sso_env(fake.base),
        "ID_REDIRECT_URI": "http://127.0.0.1:8015/auth/callback"}) as srv:
    B = srv.base
    for bad in ("//evil.com", "https://evil.com", "\\\\evil.com"):
        s = requests.Session()
        r = s.get(f"{B}/auth/login?next={quote(bad)}", allow_redirects=False)
        assert r.status_code == 302
        auth_url = r.headers["Location"]
        r = s.get(auth_url, allow_redirects=False)
        callback = r.headers["Location"]
        r = s.get(callback, allow_redirects=False)
        assert r.status_code == 302 and r.headers["Location"] == "/", (bad, r.headers)
    print("⑤ next=//evil.com、https://evil.com、反斜杠 → 一律回落 / ✓")

# ⑥ ALLOW_LOCAL_LOGIN=0 → 本地登录/注册/初始化全部 403
with FakeId() as fake, TempServer(port=8016, env={
        **_sso_env(fake.base),
        "ID_REDIRECT_URI": "http://127.0.0.1:8016/auth/callback",
        "ALLOW_LOCAL_LOGIN": "0"}) as srv:
    B = srv.base
    st = requests.get(f"{B}/api/auth/status").json()
    assert st["allow_local_login"] is False
    r = requests.post(f"{B}/api/auth/login", json={"username": "a", "password": "12345678"})
    assert r.status_code == 403 and "统一通行证" in r.json()["detail"], r.text
    assert requests.post(f"{B}/api/auth/register",
                         json={"username": "a", "password": "12345678"}).status_code == 403
    assert requests.post(f"{B}/api/auth/bootstrap",
                         json={"username": "a", "password": "12345678"}).status_code == 403
    print("⑥ ALLOW_LOCAL_LOGIN=0 → 本地登录/注册/初始化 403，提示走通行证 ✓")

# ⑦ 身份服务挂掉 → 错误页（非 500 / 非重定向循环）
with TempServer(port=8017, env={
        **_sso_env("http://127.0.0.1:1"),
        "ID_REDIRECT_URI": "http://127.0.0.1:8017/auth/callback"}) as srv:
    B = srv.base
    s = requests.Session()
    state, _ = _start_login(s, B)
    r = s.get(f"{B}/auth/callback?code=x&state={quote(state)}", allow_redirects=False)
    assert r.status_code == 502, r.status_code
    assert r.headers["content-type"].startswith("text/html")
    assert "重试" in r.text and "无法访问" in r.text
    assert s.get(f"{B}/api/auth/status").json()["user"] is None
    print("⑦ 身份服务不可用 → 中文错误页 + 重试，无会话、无循环 ✓")

print("\n统一身份 SSO 全部通过 ✓")
