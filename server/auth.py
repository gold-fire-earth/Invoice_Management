"""认证：argon2 密码哈希、服务端 session、登录限速、当前用户依赖。

会话用 httpOnly + SameSite=Lax cookie（Lax 天然挡跨站 POST 的 CSRF）；
secure 标志跟随实际协议（本机 http / 反代后 https）。
登录限速按 (真实客户端 IP, 用户名) 记失败次数，5 次锁 5 分钟——单进程内存表够用。

真实 IP：反代后 request.client.host 是网关地址，必须从 X-Forwarded-For 取；
但只在直连对端属于受信代理网段时才采信，否则任何人都能伪造 XFF 绕过限速。
"""
import ipaddress
import os
import secrets
import time
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request

from db import get_db

COOKIE_NAME = "fapiao_session"
SESSION_DAYS = 30

# 受信代理网段：直连对端落在这些网段时，才采信 X-Forwarded-For。
# 默认覆盖本机与 Docker/内网（线上 app 只经网关接入，直连对端必是内网地址）；
# 直接暴露在公网、或反代不在这些网段时，用 TRUSTED_PROXIES 覆盖；
# 设为空字符串 = 完全不信任任何代理头。
DEFAULT_TRUSTED_PROXIES = "127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"


def _parse_networks(raw: str) -> tuple:
    nets = []
    for part in (raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            nets.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            continue  # 写错的条目直接忽略：宁可不信任，也不放宽
    return tuple(nets)


def _ip(text: str):
    """解析 IP，并把 IPv4-mapped IPv6（::ffff:172.17.0.1）归一成 IPv4。"""
    try:
        addr = ipaddress.ip_address((text or "").strip())
    except ValueError:
        return None
    if addr.version == 6 and addr.ipv4_mapped:
        return addr.ipv4_mapped
    return addr


TRUSTED_PROXIES = _parse_networks(
    os.environ.get("TRUSTED_PROXIES", DEFAULT_TRUSTED_PROXIES))


def _trusted(addr, nets) -> bool:
    return any(addr.version == n.version and addr in n for n in nets)


def client_ip(request: Request, trusted=TRUSTED_PROXIES) -> str:
    """真实客户端 IP。

    XFF 是「客户端, 代理1, 代理2…」的追加链：最左可被客户端随意伪造，
    所以从右往左找第一个非受信地址。直连对端不受信时一律用对端地址。
    """
    peer = request.client.host if request.client else "?"
    addr = _ip(peer)
    if addr is None or not _trusted(addr, trusted):
        return peer
    hops = [h.strip() for h in (request.headers.get("x-forwarded-for") or "").split(",")
            if h.strip()]
    for hop in reversed(hops):
        hop_addr = _ip(hop)
        if hop_addr is None:
            return hop
        if not _trusted(hop_addr, trusted):
            return str(hop_addr)
    return hops[0] if hops else peer

MAX_FAILS = 5
LOCK_SECONDS = 300
_failures: dict[tuple[str, str], tuple[int, float]] = {}

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    # SSO 用户的 password_hash 是空串：任何本地密码都不匹配，且不抛异常
    if not stored_hash:
        return False
    try:
        return _ph.verify(stored_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:  # 哈希损坏/格式异常，一律当不匹配处理
        return False


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _client_key(request: Request, username: str) -> tuple[str, str]:
    return (client_ip(request), username)


def is_locked(key: tuple[str, str]) -> bool:
    c = _failures.get(key)
    return bool(c and c[0] >= MAX_FAILS and time.time() < c[1])


def record_fail(key: tuple[str, str]) -> None:
    count, _ = _failures.get(key, (0, 0.0))
    _failures[key] = (count + 1, time.time() + LOCK_SECONDS)


def clear_fail(key: tuple[str, str]) -> None:
    _failures.pop(key, None)


def record_auth_event(db, event: str, *, user_id=None, external_id=None,
                       ip=None, user_agent=None, success=True, detail=None) -> None:
    """登录/登出审计。写失败不能影响认证流程，因此吞掉异常。"""
    try:
        with db:
            db.execute(
                "INSERT INTO auth_event"
                " (user_id, external_id, event, ip, user_agent, success, detail)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, external_id, event, ip, (user_agent or "")[:300],
                 1 if success else 0, detail))
    except Exception:
        pass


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
