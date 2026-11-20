"""用户管理（仅 admin）：开户、改密、停用、删除。

admin 在产品上没有任何查看他人发票数据的入口——这里管的是账号本身。
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth import current_user, hash_password, kill_sessions, require_admin
from db import get_db

router = APIRouter(prefix="/api/admin/users", tags=["admin"])

MIN_PASSWORD_LEN = 8


class UserIn(BaseModel):
    username: str
    password: str
    role: str = "user"


class UserPatch(BaseModel):
    password: str | None = None
    disabled: bool | None = None
    role: str | None = None


def _valid_username(username: str) -> str:
    username = username.strip()
    if not (2 <= len(username) <= 30):
        raise HTTPException(422, "用户名长度 2-30 个字符")
    return username


@router.get("")
def list_users(me: dict = Depends(require_admin), db=Depends(get_db)):
    rows = db.execute(
        """SELECT u.id, u.username, u.role, u.disabled, u.created_at,
                  (SELECT COUNT(*) FROM company c WHERE c.owner_id = u.id) AS company_count
           FROM user u ORDER BY u.id""").fetchall()
    return [dict(r) for r in rows]


@router.post("", status_code=201)
def create_user(body: UserIn, me: dict = Depends(require_admin), db=Depends(get_db)):
    if body.role not in ("admin", "user"):
        raise HTTPException(422, "role 只能是 admin / user")
    if len(body.password) < MIN_PASSWORD_LEN:
        raise HTTPException(422, f"密码至少 {MIN_PASSWORD_LEN} 位")
    username = _valid_username(body.username)
    try:
        with db:
            cur = db.execute(
                "INSERT INTO user (username, password_hash, role) VALUES (?, ?, ?)",
                (username, hash_password(body.password), body.role))
    except Exception:
        raise HTTPException(409, "用户名已存在")
    row = db.execute("SELECT id, username, role, disabled, created_at FROM user WHERE id = ?",
                     (cur.lastrowid,)).fetchone()
    return dict(row)


@router.patch("/{user_id}")
def update_user(user_id: int, body: UserPatch, me: dict = Depends(require_admin), db=Depends(get_db)):
    row = db.execute("SELECT * FROM user WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(404, "用户不存在")
    fields = body.model_dump(exclude_unset=True)

    if "role" in fields and fields["role"] not in ("admin", "user"):
        raise HTTPException(422, "role 只能是 admin / user")
    # 最后一个启用中的 admin 不能降级/停用/删除
    demoting = ("role" in fields and row["role"] == "admin" and fields["role"] != "admin")
    disabling = ("disabled" in fields and fields["disabled"] and not row["disabled"])
    if (demoting or disabling) and row["role"] == "admin":
        admins = db.execute("SELECT COUNT(*) FROM user WHERE role='admin' AND disabled=0").fetchone()[0]
        if admins <= 1:
            raise HTTPException(409, "不能停用/降级最后一个管理员")

    sets, vals = [], []
    if "password" in fields and fields["password"]:
        if len(fields["password"]) < MIN_PASSWORD_LEN:
            raise HTTPException(422, f"密码至少 {MIN_PASSWORD_LEN} 位")
        sets.append("password_hash = ?")
        vals.append(hash_password(fields["password"]))
    if "role" in fields:
        sets.append("role = ?")
        vals.append(fields["role"])
    if "disabled" in fields:
        sets.append("disabled = ?")
        vals.append(int(fields["disabled"]))
    if sets:
        with db:
            db.execute(f"UPDATE user SET {', '.join(sets)} WHERE id = ?", (*vals, user_id))
        if disabling:
            kill_sessions(db, user_id)          # 停用立即踢下线
        if "password" in fields and fields["password"]:
            kill_sessions(db, user_id)          # 改密同理（admin 重置场景）
    row = db.execute("SELECT id, username, role, disabled, created_at FROM user WHERE id = ?",
                     (user_id,)).fetchone()
    return dict(row)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, me: dict = Depends(require_admin), db=Depends(get_db)):
    if user_id == me["id"]:
        raise HTTPException(409, "不能删除自己")
    row = db.execute("SELECT * FROM user WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(404, "用户不存在")
    n_companies = db.execute("SELECT COUNT(*) FROM company WHERE owner_id = ?", (user_id,)).fetchone()[0]
    if n_companies:
        raise HTTPException(409, f"该用户名下仍有 {n_companies} 家公司（含空公司），先处理数据再删号")
    if row["role"] == "admin":
        admins = db.execute("SELECT COUNT(*) FROM user WHERE role='admin' AND disabled=0").fetchone()[0]
        if admins <= 1:
            raise HTTPException(409, "不能删除最后一个管理员")
    with db:
        db.execute("DELETE FROM user WHERE id = ?", (user_id,))  # session 级联删除
