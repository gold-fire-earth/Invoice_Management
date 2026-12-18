"""概览页（月度对账单）的聚合数字：全部 GROUP BY 现算，按当前用户隔离。"""
from datetime import date

from fastapi import APIRouter, Depends

from auth import current_user
from db import get_db

from .files import (MAX_UPLOAD_BYTES, USER_STORAGE_QUOTA_BYTES,
                    storage_used_bytes)

router = APIRouter(prefix="/api/stats", tags=["stats"])


def _one(db, owner, company_id, extra: str, extra_params: list) -> dict:
    where = ("i.company_id IN (SELECT id FROM company WHERE owner_id = ?)"
             " AND i.deleted_at IS NULL")
    params: list = [owner]
    if company_id:
        where += " AND i.company_id = ?"
        params.append(company_id)
    row = db.execute(
        f"SELECT COUNT(*) AS count,"
        f" ROUND(COALESCE(SUM(i.total_amount), 0), 2) AS amount"
        f" FROM invoice i WHERE {where} AND {extra}",
        params + extra_params,
    ).fetchone()
    return dict(row)


@router.get("")
def stats(company_id: int | None = None,
          month: str | None = None,   # 概览聚焦月，缺省取当月
          me: dict = Depends(current_user),
          db=Depends(get_db)):
    if month is None:
        month = date.today().strftime("%Y-%m")
    owner = me["id"]

    def group(expr: str) -> list[dict]:
        return [dict(r) for r in db.execute(
            f"""SELECT {expr} AS type, COUNT(*) AS count,
                       ROUND(COALESCE(SUM(i.total_amount), 0), 2) AS amount
                FROM invoice i
                WHERE i.company_id IN (SELECT id FROM company WHERE owner_id = ?)
                  AND i.deleted_at IS NULL
                {'AND i.company_id = ?' if company_id else ''}
                GROUP BY {expr}
                ORDER BY amount DESC""",
            [owner] + ([company_id] if company_id else []),
        ).fetchall()]

    reimbursement = [dict(r) for r in db.execute(
        f"""SELECT i.reimbursement_status AS status, COUNT(*) AS count,
                   ROUND(COALESCE(SUM(i.total_amount), 0), 2) AS amount
            FROM invoice i
            WHERE i.company_id IN (SELECT id FROM company WHERE owner_id = ?)
              AND i.deleted_at IS NULL
            {'AND i.company_id = ?' if company_id else ''}
            GROUP BY i.reimbursement_status
            ORDER BY CASE i.reimbursement_status
                     WHEN '未报销' THEN 0 WHEN '报销中' THEN 1 ELSE 2 END""",
        [owner] + ([company_id] if company_id else []),
    ).fetchall()]

    return {
        "month": month,
        "total": _one(db, owner, company_id, "1=1", []),
        "substitute": _one(db, owner, company_id, "i.is_substitute = 1", []),
        "needs_review": _one(db, owner, company_id, "i.needs_review = 1", [])["count"],
        "reimbursement": reimbursement,
        "types": group("i.type"),
        # 前向兼容新增：当前用户附件用量与配额
        "storage_used_bytes": storage_used_bytes(db, owner),
        "storage_quota_bytes": USER_STORAGE_QUOTA_BYTES,
        "max_upload_bytes": MAX_UPLOAD_BYTES,
        # 本月三个口径——同一张发票可能只落在其中一个口径下
        "month_breakdown": {
            "by_issue_date": _one(db, owner, company_id, "substr(i.issue_date, 1, 7) = ?", [month]),
            "by_billing_period": _one(db, owner, company_id, "i.billing_period = ?", [month]),
            "by_upload": _one(db, owner, company_id, "substr(i.created_at, 1, 7) = ?", [month]),
        },
    }
