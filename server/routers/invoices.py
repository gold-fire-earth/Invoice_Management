"""发票主数据：录入、列表筛选分页、行内编辑、回收站——全部按当前用户隔离。"""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from auth import current_user
from db import get_db
from parsing.pipeline import parse_file
from storage import abs_path

router = APIRouter(prefix="/api/invoices", tags=["invoices"])

INVOICE_TYPES = ("普票", "专票", "铁路电子客票", "航空行程单", "其他")
REIMBURSE_STATUSES = ("未报销", "报销中", "已报销")


class InvoiceIn(BaseModel):
    company_id: int
    invoice_number: str | None = None
    invoice_code: str | None = None
    type: str = "普票"
    seller_name: str | None = None
    buyer_name: str | None = None
    amount_excl_tax: float | None = None
    tax_amount: float | None = None
    total_amount: float
    issue_date: str | None = None      # YYYY-MM-DD
    billing_period: str | None = None  # YYYY-MM，人工指定，可与开票月不同
    is_substitute: bool = False
    reimbursement_status: str = "未报销"
    needs_review: bool = False
    notes: str | None = None
    file_ids: list[int] = []


class InvoicePatch(BaseModel):
    invoice_number: str | None = None
    invoice_code: str | None = None
    type: str | None = None
    seller_name: str | None = None
    buyer_name: str | None = None
    amount_excl_tax: float | None = None
    tax_amount: float | None = None
    total_amount: float | None = None
    issue_date: str | None = None
    billing_period: str | None = None
    is_substitute: bool | None = None
    reimbursement_status: str | None = None
    needs_review: bool | None = None
    notes: str | None = None
    file_ids: list[int] | None = None   # 追加挂靠的附件


BOOL_FIELDS = ("is_substitute", "needs_review")


def _serialize(d: dict) -> dict:
    """SQLite 的 0/1 转成真布尔，JSON 契约对前端严格相等判断友好。"""
    for k in BOOL_FIELDS:
        if k in d:
            d[k] = bool(d[k])
    return d


def build_filters(owner: int, company_id=None, month=None, period=None, type=None,
                  status=None, substitute=None, q=None, trashed=False, needs_review=None):
    """列表与导出共用的 WHERE 构造（含 owner 隔离）。返回 (带 WHERE 的 SQL 片段, 参数)。"""
    where = ["i.deleted_at IS NOT NULL"] if trashed else ["i.deleted_at IS NULL"]
    params: list = [owner]
    where.insert(0, "i.company_id IN (SELECT id FROM company WHERE owner_id = ?)")
    if company_id:
        where.append("i.company_id = ?")
        params.append(company_id)
    if month:
        where.append("substr(i.issue_date, 1, 7) = ?")
        params.append(month)
    if period:
        where.append("i.billing_period = ?")
        params.append(period)
    if type:
        where.append("i.type = ?")
        params.append(type)
    if status:
        where.append("i.reimbursement_status = ?")
        params.append(status)
    if substitute is not None:
        where.append("i.is_substitute = ?")
        params.append(int(substitute))
    if needs_review is not None:
        where.append("i.needs_review = ?")
        params.append(int(needs_review))
    if q:
        like = f"%{q.strip()}%"
        conds = ["i.invoice_number LIKE ?", "i.seller_name LIKE ?", "i.notes LIKE ?"]
        qparams: list = [like, like, like]
        try:  # 金额能解析成数字时，支持精确命中（如搜 46.2）
            amount = float(q)
            conds.append("ABS(i.total_amount - ?) < 0.005")
            qparams.append(amount)
        except ValueError:
            pass
        where.append("(" + " OR ".join(conds) + ")")
        params.extend(qparams)
    return " WHERE " + " AND ".join(where), params


def _files_of(db, invoice_id: int) -> list[dict]:
    rows = db.execute(
        "SELECT id, sha256, original_name, mime, size FROM invoice_file"
        " WHERE invoice_id = ? ORDER BY id",
        (invoice_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def _files_for_invoices(db, invoice_ids: list[int]) -> dict[int, list[dict]]:
    """批量取附件，列表/导出避免逐行 N+1 查询。"""
    if not invoice_ids:
        return {}
    marks = ",".join("?" * len(invoice_ids))
    out: dict[int, list[dict]] = {}
    for r in db.execute(
        f"SELECT id, invoice_id, sha256, original_name, mime, size FROM invoice_file"
        f" WHERE invoice_id IN ({marks}) ORDER BY id", invoice_ids):
        out.setdefault(r["invoice_id"], []).append(dict(r))
    return out


def _load(db, invoice_id: int, owner: int) -> dict:
    r = db.execute(
        """SELECT i.* FROM invoice i
           JOIN company c ON c.id = i.company_id
           WHERE i.id = ? AND c.owner_id = ?""",
        (invoice_id, owner)).fetchone()
    if not r:
        raise HTTPException(404, "发票不存在")
    d = _serialize(dict(r))
    d["files"] = _files_of(db, d["id"])
    return d


def _attach_files(db, invoice_id: int, owner: int, file_ids: list[int]) -> None:
    for fid in file_ids:
        cur = db.execute(
            "UPDATE invoice_file SET invoice_id = ?"
            " WHERE id = ? AND invoice_id IS NULL AND owner_id = ?",
            (invoice_id, fid, owner),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, f"附件 {fid} 不存在或已归属其他发票")


@router.get("")
def list_invoices(
    company_id: int | None = None,
    month: str | None = None,          # 开票月份 YYYY-MM
    period: str | None = None,         # 账期 YYYY-MM
    type: str | None = None,
    status: str | None = None,         # 报销状态
    substitute: bool | None = None,    # 替代票筛选
    needs_review: bool | None = None,  # 待核对筛选
    q: str | None = None,              # 号码/销售方/金额/备注 模糊搜索
    trashed: bool = False,             # true = 只看回收站
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    me: dict = Depends(current_user),
    db=Depends(get_db),
):
    wsql, params = build_filters(me["id"], company_id, month, period, type, status,
                                 substitute, q, trashed, needs_review)
    total = db.execute(f"SELECT COUNT(*) FROM invoice i{wsql}", params).fetchone()[0]
    rows = db.execute(
        f"""SELECT i.* FROM invoice i{wsql}
            ORDER BY COALESCE(i.issue_date, i.created_at) DESC, i.id DESC
            LIMIT ? OFFSET ?""",
        params + [page_size, (page - 1) * page_size],
    ).fetchall()
    items = [_serialize(dict(r)) for r in rows]
    files_map = _files_for_invoices(db, [d["id"] for d in items])
    for d in items:
        d["files"] = files_map.get(d["id"], [])
    return {"items": items, "total": total, "page": page, "page_size": page_size}


class BatchIn(BaseModel):
    ids: list[int] = Field(..., max_length=500)
    action: str                        # set_status / trash / mark_reviewed
    reimbursement_status: str | None = None


@router.post("/batch")
def batch_invoices(body: BatchIn, me: dict = Depends(current_user), db=Depends(get_db)):
    """单事务批量操作：改报销状态 / 移入回收站 / 标记已核对。

    只更新当前用户名下在册发票；越权/不存在的 ID 静默忽略，返回真实更新计数。
    """
    ids = list(dict.fromkeys(body.ids))
    if not ids:
        raise HTTPException(422, "ids 不能为空")
    marks = ",".join("?" * len(ids))
    if body.action == "set_status":
        if body.reimbursement_status not in REIMBURSE_STATUSES:
            raise HTTPException(422, f"reimbursement_status 必须是 {REIMBURSE_STATUSES} 之一")
        sql = (f"""UPDATE invoice SET reimbursement_status = ?
                   WHERE id IN ({marks}) AND deleted_at IS NULL
                     AND company_id IN (SELECT id FROM company WHERE owner_id = ?)""")
        params = [body.reimbursement_status, *ids, me["id"]]
    elif body.action == "trash":
        sql = (f"""UPDATE invoice SET deleted_at = datetime('now', 'localtime')
                   WHERE id IN ({marks}) AND deleted_at IS NULL
                     AND company_id IN (SELECT id FROM company WHERE owner_id = ?)""")
        params = [*ids, me["id"]]
    elif body.action == "mark_reviewed":
        sql = (f"""UPDATE invoice SET needs_review = 0
                   WHERE id IN ({marks}) AND deleted_at IS NULL
                     AND company_id IN (SELECT id FROM company WHERE owner_id = ?)""")
        params = [*ids, me["id"]]
    else:
        raise HTTPException(422, "action 必须是 set_status / trash / mark_reviewed 之一")
    with db:
        cur = db.execute(sql, params)
    return {"updated": cur.rowcount, "action": body.action}


class ParseIn(BaseModel):
    file_ids: list[int]


@router.post("/parse")
def parse_invoices(body: ParseIn, me: dict = Depends(current_user), db=Depends(get_db)):
    """两步式录入的第一步：按 file_id 读盘解析，返回预填字段（不写库）。"""
    results = []
    for fid in body.file_ids:
        row = db.execute("SELECT * FROM invoice_file WHERE id = ? AND owner_id = ?",
                         (fid, me["id"])).fetchone()
        if not row:
            raise HTTPException(404, f"文件 {fid} 不存在")
        data = abs_path(row["storage_path"]).read_bytes()
        parsed = parse_file(data, row["original_name"]).model_dump()
        results.append({"file_id": fid, "parsed": parsed})
    return {"results": results}


@router.post("", status_code=201)
def create_invoice(body: InvoiceIn, me: dict = Depends(current_user), db=Depends(get_db)):
    if body.type not in INVOICE_TYPES:
        raise HTTPException(422, f"type 必须是 {INVOICE_TYPES} 之一")
    if body.reimbursement_status not in REIMBURSE_STATUSES:
        raise HTTPException(422, f"reimbursement_status 必须是 {REIMBURSE_STATUSES} 之一")
    if not db.execute("SELECT 1 FROM company WHERE id = ? AND owner_id = ?",
                      (body.company_id, me["id"])).fetchone():
        raise HTTPException(404, "公司不存在")
    try:
        with db:
            cur = db.execute(
                """INSERT INTO invoice
                   (company_id, invoice_number, invoice_code, type, seller_name, buyer_name,
                    amount_excl_tax, tax_amount, total_amount, issue_date, billing_period,
                    is_substitute, reimbursement_status, needs_review, notes)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (body.company_id, body.invoice_number, body.invoice_code, body.type,
                 body.seller_name, body.buyer_name, body.amount_excl_tax, body.tax_amount,
                 body.total_amount, body.issue_date, body.billing_period,
                 int(body.is_substitute), body.reimbursement_status,
                 int(body.needs_review), body.notes),
            )
            invoice_id = cur.lastrowid
            if body.file_ids:
                _attach_files(db, invoice_id, me["id"], body.file_ids)
    except sqlite3.IntegrityError:
        # 唯一索引拦下的重复录入——把已存在的那条带回去，前端好跳转
        dup = db.execute(
            "SELECT i.id FROM invoice i JOIN company c ON c.id = i.company_id"
            " WHERE i.company_id = ? AND i.invoice_number = ? AND i.deleted_at IS NULL"
            " AND c.owner_id = ?",
            (body.company_id, body.invoice_number, me["id"])).fetchone()
        raise HTTPException(409, {"message": "同号发票已存在",
                                   "existing_id": dup["id"] if dup else None})
    resp = _load(db, invoice_id, me["id"])
    resp["warnings"] = _dup_in_other_company(db, me["id"], body.company_id,
                                             body.invoice_number, invoice_id)
    return resp


def _dup_in_other_company(db, owner: int, company_id: int, number: str | None,
                          new_id: int) -> list[str]:
    """跨公司同号：唯一索引只拦同公司；换公司重复报销给个提醒（不阻断）。"""
    if not number:
        return []
    row = db.execute(
        """SELECT i.id, c.name FROM invoice i JOIN company c ON c.id = i.company_id
           WHERE c.owner_id = ? AND i.invoice_number = ? AND i.company_id != ?
             AND i.deleted_at IS NULL AND i.id != ? LIMIT 1""",
        (owner, number, company_id, new_id)).fetchone()
    if not row:
        return []
    return [f"该号码也存在于另一家公司「{row['name']}」名下（#{row['id']}），请确认不是重复报销"]


@router.get("/{invoice_id}")
def get_invoice(invoice_id: int, me: dict = Depends(current_user), db=Depends(get_db)):
    return _load(db, invoice_id, me["id"])


@router.patch("/{invoice_id}")
def patch_invoice(invoice_id: int, body: InvoicePatch,
                  me: dict = Depends(current_user), db=Depends(get_db)):
    fields = body.model_dump(exclude_unset=True)
    file_ids = fields.pop("file_ids", None)
    if "type" in fields and fields["type"] not in INVOICE_TYPES:
        raise HTTPException(422, f"type 必须是 {INVOICE_TYPES} 之一")
    if "reimbursement_status" in fields and fields["reimbursement_status"] not in REIMBURSE_STATUSES:
        raise HTTPException(422, f"reimbursement_status 必须是 {REIMBURSE_STATUSES} 之一")
    if not fields and file_ids is None:
        raise HTTPException(422, "没有可更新的字段")
    try:
        with db:
            if fields:
                bools = {"is_substitute", "needs_review"}
                vals = [int(v) if k in bools else v for k, v in fields.items()]
                sets = ", ".join(f"{k} = ?" for k in fields)
                cur = db.execute(
                    f"""UPDATE invoice SET {sets}
                        WHERE id = ? AND company_id IN
                          (SELECT id FROM company WHERE owner_id = ?)""",
                    (*vals, invoice_id, me["id"]))
                if cur.rowcount == 0:
                    raise HTTPException(404, "发票不存在")
            if file_ids:
                _attach_files(db, invoice_id, me["id"], file_ids)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "修改后的发票号码与在册发票重复")
    return _load(db, invoice_id, me["id"])


@router.delete("/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, purge: bool = False,
                   me: dict = Depends(current_user), db=Depends(get_db)):
    r = db.execute(
        """SELECT i.deleted_at FROM invoice i JOIN company c ON c.id = i.company_id
           WHERE i.id = ? AND c.owner_id = ?""", (invoice_id, me["id"])).fetchone()
    if not r:
        raise HTTPException(404, "发票不存在")
    with db:
        if purge:  # 回收站里的「彻底删除」：附件解除挂靠，磁盘文件留给清理任务回收
            db.execute("UPDATE invoice_file SET invoice_id = NULL WHERE invoice_id = ?",
                       (invoice_id,))
            db.execute("DELETE FROM invoice WHERE id = ?", (invoice_id,))
        else:     # 默认软删除 → 回收站
            db.execute("UPDATE invoice SET deleted_at = datetime('now', 'localtime')"
                       " WHERE id = ?", (invoice_id,))


@router.post("/{invoice_id}/restore", status_code=204)
def restore_invoice(invoice_id: int, me: dict = Depends(current_user), db=Depends(get_db)):
    with db:
        cur = db.execute(
            """UPDATE invoice SET deleted_at = NULL
               WHERE id = ? AND deleted_at IS NOT NULL
                 AND company_id IN (SELECT id FROM company WHERE owner_id = ?)""",
            (invoice_id, me["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "发票不在回收站")
