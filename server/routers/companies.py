"""公司（报销抬头）管理——按当前用户隔离。"""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from auth import current_user
from db import get_db

router = APIRouter(prefix="/api/companies", tags=["companies"])


class CompanyIn(BaseModel):
    name: str
    tax_id: str | None = None


class CompanyPatch(BaseModel):
    name: str | None = None
    tax_id: str | None = None


@router.get("")
def list_companies(me: dict = Depends(current_user), db=Depends(get_db)):
    rows = db.execute(
        """
        SELECT c.id, c.name, c.tax_id, c.created_at,
               (SELECT COUNT(*) FROM invoice i
                 WHERE i.company_id = c.id AND i.deleted_at IS NULL) AS invoice_count
        FROM company c
        WHERE c.owner_id = ?
        ORDER BY c.id
        """, (me["id"],)).fetchall()
    return [dict(r) for r in rows]


@router.post("", status_code=201)
def create_company(body: CompanyIn, me: dict = Depends(current_user), db=Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "公司名不能为空")
    try:
        with db:
            cur = db.execute("INSERT INTO company (name, tax_id, owner_id) VALUES (?, ?, ?)",
                             (name, body.tax_id, me["id"]))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "同名公司已存在")
    row = db.execute("SELECT * FROM company WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@router.patch("/{company_id}")
def update_company(company_id: int, body: CompanyPatch,
                   me: dict = Depends(current_user), db=Depends(get_db)):
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(422, "没有可更新的字段")
    sets = ", ".join(f"{k} = ?" for k in fields)
    try:
        with db:
            cur = db.execute(f"UPDATE company SET {sets} WHERE id = ? AND owner_id = ?",
                             (*fields.values(), company_id, me["id"]))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "同名公司已存在")
    if cur.rowcount == 0:
        raise HTTPException(404, "公司不存在")
    row = db.execute("SELECT * FROM company WHERE id = ?", (company_id,)).fetchone()
    return dict(row)


@router.delete("/{company_id}", status_code=204)
def delete_company(company_id: int, me: dict = Depends(current_user), db=Depends(get_db)):
    owned = db.execute("SELECT 1 FROM company WHERE id = ? AND owner_id = ?",
                       (company_id, me["id"])).fetchone()
    if not owned:
        raise HTTPException(404, "公司不存在")
    n = db.execute("SELECT COUNT(*) FROM invoice WHERE company_id = ?",
                   (company_id,)).fetchone()[0]
    if n:
        raise HTTPException(409, f"该公司名下仍有 {n} 张发票（含回收站），不能删除")
    with db:
        cur = db.execute("DELETE FROM company WHERE id = ? AND owner_id = ?",
                         (company_id, me["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "公司不存在")
