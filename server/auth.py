"""认证：argon2 密码哈希、服务端 session、登录限速、当前用户依赖。

会话用 httpOnly + SameSite=Lax cookie（Lax 天然挡跨站 POST 的 CSRF）；
secure 标志跟随实际协议（本机 http / 反代后 https）。
登录限速按 (IP, 用户名) 记失败次数，5 次锁 5 分钟——单进程内存表够用。
"""
import secrets
import time
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request

from db import get_db

COOKIE_NAME = "fapiao_session"
SESSION_DAYS = 30

MAX_FAILS = 5
LOCK_SECONDS = 300
_failures: dict[tuple[str, str], tuple[int, float]] = {}

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _ph.verify(stored_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:  # 哈希损坏/格式异常，一律当不匹配处理
        return False


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _client_key(request: Request, username: str) -> tuple[str, str]:
    ip = request.client.host if request.client else "?"
    return (ip, username)


def is_locked(key: tuple[str, str]) -> bool:
    c = _failures.get(key)
    return bool(c and c[0] >= MAX_FAILS and time.time() < c[1])


def record_fail(key: tuple[str, str]) -> None:
    count, _ = _failures.get(key, (0, 0.0))
    _failures[key] = (count + 1, time.time() + LOCK_SECONDS)


def clear_fail(key: tuple[str, str]) -> None:
    _failures.pop(key, None)


def create_session(db, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.now() + timedelta(days=SESSION_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    # 顺手清掉已过期的会话
    with db:
        db.execute("DELETE FROM session WHERE expires_at < ?", (_now(),))
        db.execute("INSERT INTO session (token, user_id, expires_at) VALUES (?, ?, ?)",
                   (token, user_id, expires))
    return token


def kill_sessions(db, user_id: int, keep_token: str | None = None) -> None:
    if keep_token:
        with db:
            db.execute("DELETE FROM session WHERE user_id = ? AND token != ?", (user_id, keep_token))
    else:
        with db:
            db.execute("DELETE FROM session WHERE user_id = ?", (user_id,))


def resolve_user(db, token: str | None) -> dict | None:
    """按会话 token 解析用户；过期/停用返回 None。"""
    if not token:
        return None
    row = db.execute(
        """SELECT u.id, u.username, u.role, u.disabled, s.expires_at
           FROM session s JOIN user u ON u.id = s.user_id
           WHERE s.token = ?""", (token,)).fetchone()
    if not row:
        return None
    if row["disabled"] or row["expires_at"] <= _now():
        with db:
            db.execute("DELETE FROM session WHERE token = ?", (token,))
        return None
    return {"id": row["id"], "username": row["username"], "role": row["role"]}


def set_session_cookie(response, request: Request, token: str) -> None:
    secure = (request.url.scheme == "https"
              or request.headers.get("x-forwarded-proto") == "https")
    response.set_cookie(
        COOKIE_NAME, token,
        max_age=SESSION_DAYS * 86400,
        httponly=True, samesite="lax", secure=secure,
    )


def current_user(request: Request, db=Depends(get_db)) -> dict:
    """所有业务路由的门票。未登录 401。"""
    me = resolve_user(db, request.cookies.get(COOKIE_NAME))
    if not me:
        raise HTTPException(401, "未登录或会话已过期")
    return me


def require_admin(me: dict = Depends(current_user)) -> dict:
    if me["role"] != "admin":
        raise HTTPException(403, "需要管理员权限")
    return me
