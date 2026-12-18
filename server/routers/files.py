"""附件：上传（哈希落盘）、下载、预览——上传即记属主，访问按属主/挂靠链校验。"""
import os

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse

from auth import current_user
from db import get_db
from storage import store_bytes, abs_path, mime_of

router = APIRouter(prefix="/api/files", tags=["files"])


def _env_mb(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    return value if value >= 0 else default


# 单文件体积上限（默认 20MB，0 表示不限）；单用户附件总量配额（默认 500MB，0 表示不限）
MAX_UPLOAD_MB = _env_mb("MAX_UPLOAD_MB", 20)
USER_STORAGE_QUOTA_MB = _env_mb("USER_STORAGE_QUOTA_MB", 500)
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
USER_STORAGE_QUOTA_BYTES = USER_STORAGE_QUOTA_MB * 1024 * 1024


def storage_used_bytes(db, owner_id: int) -> int:
    """当前用户名下所有附件记录（含待归属/已挂靠/回收站）的字节数合计。"""
    row = db.execute(
        "SELECT COALESCE(SUM(size), 0) FROM invoice_file WHERE owner_id = ?",
        (owner_id,),
    ).fetchone()
    return int(row[0] or 0)


@router.post("/upload")
async def upload(files: list[UploadFile], me: dict = Depends(current_user), db=Depends(get_db)):
    if not files:
        raise HTTPException(422, "至少上传一个文件")

    # 逐个读取并校验：超单文件上限或累计超配额时立刻 413 早停，避免继续读入内存
    used = storage_used_bytes(db, me["id"]) if USER_STORAGE_QUOTA_BYTES > 0 else 0
    items: list[tuple[UploadFile, bytes]] = []
    running_total = 0
    for f in files:
        if MAX_UPLOAD_BYTES > 0:
            data = await f.read(MAX_UPLOAD_BYTES + 1)
        else:
            data = await f.read()
        if not data:
            raise HTTPException(422, f"「{f.filename}」是空文件")
        if MAX_UPLOAD_BYTES > 0 and len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                413, f"「{f.filename}」超出单文件上限 {MAX_UPLOAD_MB}MB")
        running_total += len(data)
        if USER_STORAGE_QUOTA_BYTES > 0 and used + running_total > USER_STORAGE_QUOTA_BYTES:
            raise HTTPException(
                413,
                f"附件存储空间超出配额：已用 {used / 1024 / 1024:.2f}MB，"
                f"本次需 {running_total / 1024 / 1024:.2f}MB，"
                f"上限 {USER_STORAGE_QUOTA_MB}MB",
            )
        items.append((f, data))

    out = []
    with db:
        for f, data in items:
            sha, rel = store_bytes(data, f.filename or "")
            cur = db.execute(
                "INSERT INTO invoice_file (invoice_id, sha256, storage_path,"
                " original_name, mime, size, owner_id) VALUES (NULL, ?, ?, ?, ?, ?, ?)",
                (sha, rel, f.filename, f.content_type, len(data), me["id"]),
            )
            row = db.execute(
                "SELECT id, sha256, original_name, mime, size FROM invoice_file WHERE id = ?",
                (cur.lastrowid,),
            ).fetchone()
            out.append(dict(row))
    return {"files": out}


def _locate(db, file_id: int, me: dict) -> tuple[dict, object]:
    r = db.execute(
        """SELECT f.*, i.company_id AS inv_company_id
           FROM invoice_file f
           LEFT JOIN invoice i ON i.id = f.invoice_id
           WHERE f.id = ?""", (file_id,)).fetchone()
    if not r:
        raise HTTPException(404, "文件不存在")
    d = dict(r)
    if d["invoice_id"]:  # 已挂靠：沿 发票→公司 链校验属主
        owns = db.execute("SELECT 1 FROM company WHERE id = ? AND owner_id = ?",
                          (d["inv_company_id"], me["id"])).fetchone()
        if not owns:
            raise HTTPException(404, "文件不存在")
    elif d["owner_id"] != me["id"]:  # 待归属：只看属主
        raise HTTPException(404, "文件不存在")
    path = abs_path(d["storage_path"])
    if not path.exists():
        raise HTTPException(410, "文件已从磁盘丢失（备份或迁移不完整）")
    return d, path


@router.get("/{file_id}/download")
def download(file_id: int, me: dict = Depends(current_user), db=Depends(get_db)):
    d, path = _locate(db, file_id, me)
    return FileResponse(path, filename=d["original_name"], media_type=mime_of(d["storage_path"]))


@router.get("/{file_id}/preview")
def preview(file_id: int, me: dict = Depends(current_user), db=Depends(get_db)):
    d, path = _locate(db, file_id, me)
    return FileResponse(path, media_type=mime_of(d["storage_path"]))
