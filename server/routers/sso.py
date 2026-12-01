"""统一身份（SSO）路由：/auth/login、/auth/callback、/auth/logout。

契约见 obsidian-notes 09 与部署文档；ID_BASE 未设置时这些路由返回 404，
应用行为与本地登录模式完全一致。
"""
import hmac
import html
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from auth import (COOKIE_NAME, client_ip, create_session, record_auth_event,
                  set_session_cookie)
from db import get_db
from sso import (STATE_COOKIE, STATE_TTL, SSO_ENABLED, SSOError,
                 build_authorize_url, exchange_code, fetch_me,
                 issue_state_cookie, logout_url, mark_code_used, new_state,
                 new_verifier, read_state_cookie, safe_next)

router = APIRouter(tags=["sso"])

MAX_USERNAME_LEN = 28


class AccountDisabled(Exception):
    pass


def _secure(request: Request) -> bool:
    return (request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto") == "https")


def _unique_username(db, preferred: str, sub: str) -> str:
    base = (preferred or "").strip() or f"u_{sub[:8]}"
    base = base[:MAX_USERNAME_LEN]
    candidate, n = base, 1
    while db.execute("SELECT 1 FROM user WHERE username = ?", (candidate,)).fetchone():
        n += 1
        candidate = f"{base}_{n}"[:MAX_USERNAME_LEN + 8]
    return candidate


def _upsert_user(db, me: dict) -> int:
    """按 external_id = sub 幂等 upsert；resident_no/tier 每次登录刷新（仅缓存）。"""
    sub = str(me.get("sub") or "").strip()
    if not sub:
        raise ValueError("身份响应缺少 sub")
    preferred = str(me.get("preferred_username") or "").strip()
    display = str(me.get("name") or preferred or "")
    resident_no = me.get("resident_no")
    tier = me.get("tier")
    row = db.execute("SELECT id, disabled FROM user WHERE external_id = ?", (sub,)).fetchone()
    if row:
        if row["disabled"]:
            raise AccountDisabled()
        with db:
            db.execute(
                "UPDATE user SET display_name = ?, resident_no = ?, tier = ? WHERE id = ?",
                (display, resident_no, tier, row["id"]))
        return row["id"]
    username = _unique_username(db, preferred, sub)
    try:
        with db:
            cur = db.execute(
                "INSERT INTO user"
                " (username, password_hash, role, external_id, display_name, resident_no, tier)"
                " VALUES (?, '', 'user', ?, ?, ?, ?)",
                (username, sub, display, resident_no, tier))
        return cur.lastrowid
    except sqlite3.IntegrityError:
        # 并发回调：另一个请求先建好了，按 sub 再取一次
        row = db.execute("SELECT id FROM user WHERE external_id = ?", (sub,)).fetchone()
        if row:
            return row["id"]
        raise


def _error_page(step: str, message: str, status: int = 502) -> HTMLResponse:
    """纯 HTML 错误页：中文、说明哪一步失败、可重试，不白屏不循环。"""
    safe_step = html.escape(step)
    safe_message = html.escape(message)
    body = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>登录未完成 · 发票盒</title>
<style>
  :root {{ --paper:#f4f1e8; --ink:#1f1c17; --ink2:#5b554a; --line:#d8d2c2; --seal:#9b2c2c; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --paper:#1b1a17; --ink:#e8e3d6; --ink2:#9c9688; --line:#3a3730; --seal:#c05a5a; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center;
         background:var(--paper); color:var(--ink);
         font-family: -apple-system, "PingFang SC", "Songti SC", serif; padding:24px; }}
  .card {{ width:100%; max-width:420px; border:1px solid var(--line); background:transparent; padding:32px 28px; }}
  .eyebrow {{ font-size:11px; letter-spacing:.22em; color:var(--ink2); }}
  h1 {{ font-size:22px; letter-spacing:.08em; margin:14px 0 10px; }}
  .rule {{ height:3px; border-top:1px solid var(--line); border-bottom:1px solid var(--line); margin:16px 0 18px; }}
  p {{ font-size:13.5px; line-height:1.85; color:var(--ink2); margin:0 0 10px; }}
  p b {{ color:var(--ink); }}
  .actions {{ display:flex; gap:10px; margin-top:22px; flex-wrap:wrap; }}
  a.btn {{ display:inline-flex; align-items:center; justify-content:center; padding:10px 18px;
           border:1px solid var(--ink); color:var(--ink); text-decoration:none; font-size:13px; letter-spacing:.06em; }}
  a.btn.primary {{ background:var(--seal); border-color:var(--seal); color:#fff; }}
  a.btn:hover {{ opacity:.9; }}
</style>
</head>
<body>
  <div class="card">
    <div class="eyebrow">发 票 盒 · 统一通行证</div>
    <h1>登录没有完成</h1>
    <div class="rule"></div>
    <p>失败环节：<b>{safe_step}</b></p>
    <p>{safe_message}</p>
    <p>可以重试一次；如果统一通行证暂时不可用，管理员可使用本地账号登录。</p>
    <div class="actions">
      <a class="btn primary" href="/auth/login">重试</a>
      <a class="btn" href="/?local=1#/login">管理员登录</a>
    </div>
  </div>
</body>
</html>"""
    return HTMLResponse(body, status_code=status)


def _audit(db, request, event, *, user_id=None, external_id=None,
           success=True, detail=None):
    record_auth_event(
        db, event, user_id=user_id, external_id=external_id,
        ip=client_ip(request), user_agent=request.headers.get("user-agent"),
        success=success, detail=detail)


@router.get("/auth/login")
def sso_login(request: Request, next: str = "/"):
    if not SSO_ENABLED:
        raise HTTPException(404, "统一身份未启用")
    next_path = safe_next(next)
    state = new_state()
    verifier = new_verifier()
    resp = RedirectResponse(build_authorize_url(state, verifier), status_code=302)
    resp.set_cookie(
        STATE_COOKIE, issue_state_cookie(state, verifier, next_path),
        max_age=STATE_TTL, httponly=True, samesite="lax", secure=_secure(request))
    return resp


@router.get("/auth/callback")
def sso_callback(request: Request, code: str | None = None, state: str | None = None,
                 error: str | None = None, error_description: str | None = None,
                 db=Depends(get_db)):
    if not SSO_ENABLED:
        raise HTTPException(404, "统一身份未启用")

    saved = read_state_cookie(request.cookies.get(STATE_COOKIE))

    if error:
        _audit(db, request, "sso_login", success=False, detail=f"provider:{error}")
        resp = _error_page("统一通行证返回错误",
                           error_description or error or "身份服务拒绝了本次登录", 400)
        resp.delete_cookie(STATE_COOKIE)
        return resp

    if not saved or not state or not hmac.compare_digest(
            str(saved.get("state")), state):
        _audit(db, request, "sso_login", success=False, detail="state_mismatch")
        resp = _error_page("校验登录状态", "本次登录请求已过期或来源不明，请重新发起登录。", 400)
        resp.delete_cookie(STATE_COOKIE)
        return resp

    if not code:
        _audit(db, request, "sso_login", success=False, detail="missing_code")
        resp = _error_page("接收授权码", "身份服务没有带回授权码，请重新登录。", 400)
        resp.delete_cookie(STATE_COOKIE)
        return resp

    if not mark_code_used(code):
        _audit(db, request, "sso_login", success=False, detail="code_reused")
        resp = _error_page("校验授权码", "该授权码已经使用过，请重新登录。", 400)
        resp.delete_cookie(STATE_COOKIE)
        return resp

    try:
        access_token = exchange_code(code, saved["verifier"])
        me = fetch_me(access_token)
        user_id = _upsert_user(db, me)
    except AccountDisabled:
        _audit(db, request, "sso_login", success=False, detail="disabled")
        resp = _error_page("校验账号", "该账号已被停用，请联系管理员。", 403)
        resp.delete_cookie(STATE_COOKIE)
        return resp
    except SSOError as exc:
        _audit(db, request, "sso_login", success=False,
               detail=f"{exc.step}: {exc.message}")
        resp = _error_page(exc.step, exc.message, 502)
        resp.delete_cookie(STATE_COOKIE)
        return resp
    except Exception:  # 数据库/解析等意外错误也走错误页，不 500 白屏
        _audit(db, request, "sso_login", success=False, detail="local_upsert_error")
        resp = _error_page("写入本地账号", "本地账号创建失败，请稍后重试。", 500)
        resp.delete_cookie(STATE_COOKIE)
        return resp

    token = create_session(db, user_id)
    _audit(db, request, "sso_login", user_id=user_id,
           external_id=str(me.get("sub") or ""), success=True)
    resp = RedirectResponse(saved.get("next") or "/", status_code=302)
    set_session_cookie(resp, request, token)
    resp.delete_cookie(STATE_COOKIE)
    return resp


@router.get("/auth/logout")
def sso_logout(request: Request, db=Depends(get_db)):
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
    resp = RedirectResponse(logout_url() if SSO_ENABLED else "/#/login",
                            status_code=302)
    resp.delete_cookie(COOKIE_NAME)
    return resp
