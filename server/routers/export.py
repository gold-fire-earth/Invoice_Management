"""导出：清单 xlsx（纸墨风）与原件包 zip（清单 + 附件，报销提交一包走）。

筛选参数与 GET /api/invoices 完全一致（复用 build_filters，含 owner 隔离）；
另外支持 ids=1,2,3 指定「导出选中」。
"""
import io
import re
import zipfile
from datetime import date
from pathlib import Path
from urllib.parse import quote

import pyzipper
from fastapi import APIRouter, Depends, HTTPException, Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

from auth import current_user
from db import get_db
from storage import abs_path

from .invoices import build_filters

router = APIRouter(prefix="/api/export", tags=["export"])

# 列：标题 + 列宽（Excel 字符宽）
COLUMNS = [
    ("发票号码", 22), ("发票代码", 14), ("类型", 12), ("销售方", 30),
    ("价税合计", 12), ("开票日期", 13), ("报销状态", 11), ("替代票", 8),
    ("账期", 10), ("备注", 28), ("上传日期", 13),
]
INK, INK2, LINE, SEAL = "1F1B16", "6E6350", "D8CEB8", "A5382E"
MAX_EXPORT = 5000  # 个人工具的护栏，超过这个数该分批了


def _rows(db, owner: int, ids: list[int] | None, **filters) -> list[dict]:
    if ids:
        marks = ",".join("?" * len(ids))
        wsql, params = (f" WHERE i.deleted_at IS NULL AND i.id IN ({marks})"
                        " AND i.company_id IN (SELECT id FROM company WHERE owner_id = ?)",
                        [*ids, owner])
    else:
        wsql, params = build_filters(owner, **filters)
    rows = db.execute(
        f"""SELECT i.* FROM invoice i{wsql}
            ORDER BY COALESCE(i.issue_date, i.created_at) DESC, i.id DESC
            LIMIT {MAX_EXPORT}""",
        params,
    ).fetchall()
    out = [dict(r) for r in rows]
    # 批量取附件（带 storage_path，导出专用字段），避免逐行 N+1
    if out:
        marks = ",".join("?" * len(out))
        files_map: dict[int, list[dict]] = {}
        for f in db.execute(
            f"SELECT id, invoice_id, original_name, storage_path, mime, size FROM invoice_file"
            f" WHERE invoice_id IN ({marks}) ORDER BY id", [d["id"] for d in out]):
            files_map.setdefault(f["invoice_id"], []).append(dict(f))
        for d in out:
            d["files"] = files_map.get(d["id"], [])
    return out


def _xlsx(rows: list[dict], title: str) -> bytes:
    """纸墨风清单：宋体表头压双细线、发丝线行、合计行双线上边、无网格线。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "发票台账"
    ws.sheet_view.showGridLines = False

    hair = Border(bottom=Side(style="thin", color=LINE))
    dbl_bottom = Border(bottom=Side(style="double", color=INK))
    dbl_top = Border(top=Side(style="double", color=INK))

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(COLUMNS))
    t = ws.cell(1, 1, title)
    t.font = Font(name="宋体", bold=True, size=14, color=INK)
    ws.row_dimensions[1].height = 24

    header_row = 3
    for col, (name, width) in enumerate(COLUMNS, 1):
        ws.column_dimensions[get_column_letter(col)].width = width
        c = ws.cell(header_row, col, name)
        c.font = Font(name="宋体", bold=True, size=10.5, color=INK2)
        c.border = dbl_bottom  # 台账签名元素：双细线
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[header_row].height = 20

    for i, r in enumerate(rows):
        rr = header_row + 1 + i
        vals = [r["invoice_number"] or "", r["invoice_code"] or "", r["type"],
                r["seller_name"] or "", r["total_amount"], r["issue_date"] or "",
                r["reimbursement_status"], "是" if r["is_substitute"] else "否",
                r["billing_period"] or "", r["notes"] or "",
                (r["created_at"] or "")[:10]]
        for col, v in enumerate(vals, 1):
            c = ws.cell(rr, col, v)
            c.font = Font(size=10.5, color=INK)
            c.border = hair
            if col == 5:
                c.number_format = "#,##0.00"
                c.alignment = Alignment(horizontal="right")
            elif col in (6, 9, 11):
                c.alignment = Alignment(horizontal="center")
            if col == 8 and v == "是":  # 印章红纪律：替代票标记
                c.font = Font(size=10.5, color=SEAL, bold=True)

    if rows:  # 合计行：双线上边框 + SUM 公式
        tr = header_row + len(rows) + 1
        first = header_row + 1
        ws.cell(tr, 4, f"合计 {len(rows)} 张").font = Font(name="宋体", size=10.5, color=INK2)
        c = ws.cell(tr, 5, f"=SUM(E{first}:E{tr - 1})")
        c.font = Font(bold=True, size=11, color=INK)
        c.number_format = "#,##0.00"
        c.alignment = Alignment(horizontal="right")
        for col in range(1, len(COLUMNS) + 1):
            ws.cell(tr, col).border = dbl_top

    ws.freeze_panes = f"A{header_row + 1}"
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def _safe(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "", s)[:30]


def _zip(rows: list[dict], password: str | None = None) -> bytes:
    """原件包 = 发票清单.xlsx + 按人话命名的附件（日期_销售方_金额_号码.ext）。

    传 password 则用 AES 加密（pyzipper，WinZip 9 兼容；财务收包常要求加密）。
    """
    buf = io.BytesIO()
    used: dict[str, int] = {}
    if password:
        ctx = pyzipper.AESZipFile(buf, "w", compression=pyzipper.ZIP_DEFLATED,
                                  encryption=pyzipper.WZ_AES)
    else:
        ctx = zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED)
    with ctx as zf:
        if password:
            zf.setpassword(password.encode("utf-8"))
        zf.writestr("发票清单.xlsx", _xlsx(rows, "发票台账 · 原件包清单"))
        for r in rows:
            for f in r["files"]:
                ext = Path(f["original_name"] or "").suffix or ".bin"
                stem = "_".join(filter(None, [
                    r["issue_date"] or "",
                    _safe(r["seller_name"] or "未知销售方"),
                    f"{r['total_amount']:.2f}",
                    r["invoice_number"] or f"无号{f['id']}",
                ]))
                name = stem + ext
                used[name] = used.get(name, 0) + 1
                if used[name] > 1:
                    name = f"{stem}({used[name]}){ext}"
                path = abs_path(f["storage_path"])
                if path.exists():
                    zf.write(path, arcname=f"原件/{name}")
    return buf.getvalue()


@router.get("")
def export(
    format: str = "xlsx",
    ids: str | None = None,          # 逗号分隔，"导出选中"用
    password: str | None = None,     # zip 专用：AES 加密密码（可选）
    company_id: int | None = None,
    month: str | None = None,
    period: str | None = None,
    type: str | None = None,
    status: str | None = None,
    substitute: bool | None = None,
    needs_review: bool | None = None,
    q: str | None = None,
    me: dict = Depends(current_user),
    db=Depends(get_db),
):
    if format not in ("xlsx", "zip"):
        raise HTTPException(422, "format 只支持 xlsx / zip")
    id_list = None
    if ids:
        try:
            id_list = [int(x) for x in ids.split(",") if x.strip()]
        except ValueError:
            raise HTTPException(422, "ids 必须是逗号分隔的数字")
        if not id_list:
            raise HTTPException(422, "ids 为空")

    rows = _rows(db, me["id"], id_list, company_id=company_id, month=month, period=period,
                 type=type, status=status, substitute=substitute,
                 needs_review=needs_review, q=q)

    title = "发票台账"
    if company_id:
        c = db.execute("SELECT name FROM company WHERE id = ? AND owner_id = ?",
                       (company_id, me["id"])).fetchone()
        if c:
            title = f"{c['name']} · 发票台账"
    today = date.today().strftime("%Y%m%d")

    if format == "xlsx":
        name = f"发票台账_{today}.xlsx"
        return _file(_xlsx(rows, title), name,
                     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if password is not None and not password:
        raise HTTPException(422, "password 不能为空串（不加密就别传）")
    name = f"发票原件包_{today}.zip"
    return _file(_zip(rows, password), name, "application/zip")


def _file(content: bytes, name: str, media: str) -> Response:
    # RFC 5987：中文文件名走 filename*，兼容主流浏览器
    return Response(content, media_type=media, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})
