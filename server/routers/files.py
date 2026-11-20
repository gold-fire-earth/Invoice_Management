"""附件：上传（哈希落盘）、下载、预览——上传即记属主，访问按属主/挂靠链校验。"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse

from auth import current_user
from db import get_db
from storage import store_bytes, abs_path, mime_of

router = APIRouter(prefix="/api/files", tags=["files"])


@router.post("/upload")
async def upload(files: list[UploadFile], me: dict = Depends(current_user), db=Depends(get_db)):
    if not files:
        raise HTTPException(422, "至少上传一个文件")
    out = []
    for f in files:
        data = await f.read()
        if not data:
            raise HTTPException(422, f"「{f.filename}」是空文件")
        sha, rel = store_bytes(data, f.filename or "")
        with db:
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
