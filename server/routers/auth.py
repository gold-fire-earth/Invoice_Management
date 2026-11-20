"""认证端点：初始化管理员、登录登出、会话状态、自助改密。"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from auth import (COOKIE_NAME, clear_fail, create_session, current_user,
                  hash_password, is_locked, kill_sessions, record_fail,
                  resolve_user, set_session_cookie, verify_password,
                  _client_key)
from db import get_db, sweep_orphan_files, sweep_trashed

router = APIRouter(prefix="/api/auth", tags=["auth"])

MIN_PASSWORD_LEN = 8


class BootstrapIn(BaseModel):
    username: str
    password: str


class LoginIn(BaseModel):
    username: str
    password: str


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str


def _check_credentials(username: str, password: str) -> None:
    username = username.strip()
    if not (2 <= len(username) <= 30):
        raise HTTPException(422, "用户名长度 2-30 个字符")
    if len(password) < MIN_PASSWORD_LEN:
        raise HTTPException(422, f"密码至少 {MIN_PASSWORD_LEN} 位")


@router.get("/status")
def status(request: Request, db=Depends(get_db)):
    """免认证：前端启动时问一次——有没有登录、要不要初始化管理员。"""
    me = resolve_user(db, request.cookies.get(COOKIE_NAME))
    users = db.execute("SELECT COUNT(*) FROM user").fetchone()[0]
    return {"user": me, "needs_bootstrap": users == 0}


@router.post("/bootstrap", status_code=201)
def bootstrap(body: BootstrapIn, request: Request, response: Response, db=Depends(get_db)):
    """首个管理员只能在没有任何用户时创建，并认领本地单人时期的存量数据。"""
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
    me = resolve_user(db, token)
    return {"user": me}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db=Depends(get_db)):
    key = _client_key(request, body.username)
    if is_locked(key):
        raise HTTPException(429, "失败次数过多，请 5 分钟后再试")
    row = db.execute("SELECT * FROM user WHERE username = ?", (body.username.strip(),)).fetchone()
    if not row or not verify_password(row["password_hash"], body.password):
        record_fail(key)
        raise HTTPException(401, "用户名或密码错误")
    if row["disabled"]:
        raise HTTPException(403, "账号已停用，请联系管理员")
    clear_fail(key)
    token = create_session(db, row["id"])
    set_session_cookie(response, request, token)
    # 登录时顺带做例行清扫（单人低频服务，够用了）
    sweep_trashed()
    sweep_orphan_files()
    return {"user": {"id": row["id"], "username": row["username"], "role": row["role"]}}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db=Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        with db:
            db.execute("DELETE FROM session WHERE token = ?", (token,))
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
