"""认证端点：初始化管理员、自助注册、登录登出、会话状态、自助改密。"""
import os
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from auth import (COOKIE_NAME, clear_fail, client_ip, create_session,
                  current_user, hash_password, is_locked, kill_sessions,
                  record_auth_event, record_fail, resolve_user,
                  set_session_cookie, verify_password, _client_key)
from db import get_db, sweep_orphan_files, sweep_trashed
from sso import SSO_ENABLED, local_login_allowed

from .files import (MAX_UPLOAD_BYTES, USER_STORAGE_QUOTA_BYTES,
                    storage_used_bytes)

router = APIRouter(prefix="/api/auth", tags=["auth"])

MIN_PASSWORD_LEN = 8

# 自助注册默认开放；运营方可用 ALLOW_REGISTRATION=0 关闭（关闭后仅 admin 手工开户）
ALLOW_REGISTRATION = os.environ.get("ALLOW_REGISTRATION", "1").strip().lower() not in (
    "0", "false", "no", "off")
# 防批量注册的粗限速：同一真实客户端 IP 每小时最多 N 个（默认 20）。
# 真实 IP 由 auth.client_ip 解析：反代后取受信网段的 X-Forwarded-For，
# 不再把全站算成同一个额度。REGISTER_LIMIT_PER_HOUR 可调。
def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, ""))
    except (TypeError, ValueError):
        return default


_REG_LIMIT = max(1, _env_int("REGISTER_LIMIT_PER_HOUR", 20))
_REG_WINDOW = 3600
_reg_log: dict[str, list[float]] = {}


class BootstrapIn(BaseModel):
    username: str
    password: str


class RegisterIn(BaseModel):
    username: str
    password: str


class LoginIn(BaseModel):
    username: str
    password: str


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str


def _require_local_login() -> None:
    """SSO 开启且未保留本地登录时，用户名密码通道一律 403（break-glass 开关）。"""
    if not local_login_allowed():
        raise HTTPException(403, "请使用统一通行证登录")


def _audit(db, request, event: str, *, user_id=None, external_id=None,
           success=True, detail=None) -> None:
    record_auth_event(
        db, event, user_id=user_id, external_id=external_id,
        ip=client_ip(request), user_agent=request.headers.get("user-agent"),
        success=success, detail=detail)


def _check_credentials(username: str, password: str) -> None:
    username = username.strip()
    if not (2 <= len(username) <= 30):
        raise HTTPException(422, "用户名长度 2-30 个字符")
    if len(password) < MIN_PASSWORD_LEN:
        raise HTTPException(422, f"密码至少 {MIN_PASSWORD_LEN} 位")


def _register_allowed(ip: str) -> bool:
    now = time.time()
    log = [t for t in _reg_log.get(ip, []) if now - t < _REG_WINDOW]
    _reg_log[ip] = log
    # 顺手清掉过期的空桶，防止被大量来源 IP 撑大内存表
    if len(_reg_log) > 1000:
        for key in [k for k, v in _reg_log.items() if not v]:
            _reg_log.pop(key, None)
    return len(log) < _REG_LIMIT


@router.get("/status")
def status(request: Request, db=Depends(get_db)):
    """免认证：前端启动时问一次——有没有登录、要不要初始化管理员、能否自助注册。"""
    me = resolve_user(db, request.cookies.get(COOKIE_NAME))
    users = db.execute("SELECT COUNT(*) FROM user").fetchone()[0]
    return {
        "user": me,
        "needs_bootstrap": users == 0,
        "allow_registration": ALLOW_REGISTRATION,
        "allow_local_login": local_login_allowed(),
        "sso": {
            "enabled": SSO_ENABLED,
            "login_url": "/auth/login",
            "logout_url": "/auth/logout",
        },
        # 前向兼容新增：当前用户附件用量与配额（未登录为 0）
        "storage_used_bytes": storage_used_bytes(db, me["id"]) if me else 0,
        "storage_quota_bytes": USER_STORAGE_QUOTA_BYTES,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
    }


@router.post("/bootstrap", status_code=201)
def bootstrap(body: BootstrapIn, request: Request, response: Response, db=Depends(get_db)):
    """首个管理员只能在没有任何用户时创建，并认领本地单人时期的存量数据。"""
    _require_local_login()
    if db.execute("SELECT COUNT(*) FROM user").fetchone()[0]:
        raise HTTPException(409, "管理员已初始化")
    _check_credentials(body.username, body.password)
    with db:
        cur = db.execute(
            "INSERT INTO user (username, password_hash, role) VALUES (?, ?, 'admin')",
            (body.username.strip(), hash_password(body.password)))
        uid = cur.lastrowid
        # 存量认领：无主的公司与待归属附件归首个管理员
        db.execute("UPDATE company SET owner_id = ? WHERE owner_id IS NULL", (uid,))
        db.execute("UPDATE invoice_file SET owner_id = ? WHERE owner_id IS NULL", (uid,))
    token = create_session(db, uid)
    set_session_cookie(response, request, token)
    _audit(db, request, "bootstrap", user_id=uid)
    me = resolve_user(db, token)
    return {"user": me}


@router.post("/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db=Depends(get_db)):
    """自助注册普通用户（role=user），成功后直接建会话。

    首个管理员仍走 /bootstrap；注册不改变任何既有账号，也不触碰存量数据。
    用户名全局唯一，密码规则与 bootstrap/admin 开户一致。
    """
    _require_local_login()
    if not ALLOW_REGISTRATION:
        raise HTTPException(403, "本站未开放自助注册，请联系管理员开户")
    ip = client_ip(request)
    if not _register_allowed(ip):
        raise HTTPException(429, "注册过于频繁，请稍后再试")
    _check_credentials(body.username, body.password)
    username = body.username.strip()
    try:
        with db:
            cur = db.execute(
                "INSERT INTO user (username, password_hash, role) VALUES (?, ?, 'user')",
                (username, hash_password(body.password)))
    except Exception:
        raise HTTPException(409, "用户名已被占用")
    uid = cur.lastrowid
    _reg_log.setdefault(ip, []).append(time.time())
    token = create_session(db, uid)
    set_session_cookie(response, request, token)
    _audit(db, request, "register", user_id=uid)
    return {"user": resolve_user(db, token)}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db=Depends(get_db)):
    _require_local_login()
    key = _client_key(request, body.username)
    if is_locked(key):
        _audit(db, request, "login", success=False, detail="locked")
        raise HTTPException(429, "失败次数过多，请 5 分钟后再试")
    row = db.execute("SELECT * FROM user WHERE username = ?", (body.username.strip(),)).fetchone()
    if not row or not verify_password(row["password_hash"], body.password):
        record_fail(key)
        _audit(db, request, "login", success=False, detail="bad_credentials")
        raise HTTPException(401, "用户名或密码错误")
    if row["disabled"]:
        _audit(db, request, "login", user_id=row["id"], success=False, detail="disabled")
        raise HTTPException(403, "账号已停用，请联系管理员")
    clear_fail(key)
    token = create_session(db, row["id"])
    set_session_cookie(response, request, token)
    _audit(db, request, "login", user_id=row["id"],
           external_id=row["external_id"], success=True)
    # 登录时顺带做例行清扫（单人低频服务，够用了）
    sweep_trashed()
    sweep_orphan_files()
    return {"user": {"id": row["id"], "username": row["username"], "role": row["role"]}}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db=Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        row = db.execute(
            "SELECT u.id, u.external_id FROM session s JOIN user u ON u.id = s.user_id"
            " WHERE s.token = ?", (token,)).fetchone()
        with db:
            db.execute("DELETE FROM session WHERE token = ?", (token,))
        if row:
            _audit(db, request, "logout", user_id=row["id"],
                   external_id=row["external_id"], success=True)
    response.delete_cookie(COOKIE_NAME)


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, request: Request,
                    me: dict = Depends(current_user), db=Depends(get_db)):
    row = db.execute("SELECT password_hash FROM user WHERE id = ?", (me["id"],)).fetchone()
    if not verify_password(row["password_hash"], body.old_password):
        raise HTTPException(400, "原密码不正确")
    if len(body.new_password) < MIN_PASSWORD_LEN:
        raise HTTPException(422, f"新密码至少 {MIN_PASSWORD_LEN} 位")
    with db:
        db.execute("UPDATE user SET password_hash = ? WHERE id = ?",
                   (hash_password(body.new_password), me["id"]))
    # 改密后其他会话全部失效，当前会话保留
    kill_sessions(db, me["id"], keep_token=request.cookies.get(COOKIE_NAME))
