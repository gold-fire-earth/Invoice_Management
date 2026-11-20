"""内容寻址的附件存储：data/files/ab/cd/<sha256>.<ext>。

同一份内容无论传多少次，磁盘上只有一份；重复上传零成本。
"""
import hashlib
from pathlib import Path

from db import FILES_DIR

ALLOWED_EXT = {".pdf", ".ofd", ".xml", ".jpg", ".jpeg", ".png", ".webp", ".heic", ".zip"}
DEFAULT_EXT = ".bin"

# 响应 MIME 一律从「存储扩展名」推导，绝不信任上传者声明的 content_type——
# 否则 SVG 内容谎报 image/svg+xml 会被浏览器内联渲染成存储型 XSS（07 踩坑）。
MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".heic": "image/heic",
    ".ofd": "application/octet-stream",
    ".xml": "application/xml",
    ".zip": "application/zip",
    ".bin": "application/octet-stream",
}


def mime_of(storage_rel: str) -> str:
    """按存储路径的扩展名给 MIME；白名单外一律 octet-stream（浏览器只下载不渲染）。"""
    return MIME_BY_EXT.get(Path(storage_rel).suffix.lower(), "application/octet-stream")


def store_bytes(data: bytes, original_name: str) -> tuple[str, str]:
    """落盘并返回 (sha256, 相对存储路径)。内容已存在时直接复用，不重复写盘。"""
    sha = hashlib.sha256(data).hexdigest()
    ext = Path(original_name or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        ext = DEFAULT_EXT
    rel = f"{sha[:2]}/{sha[2:4]}/{sha}{ext}"
    path = FILES_DIR / rel
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return sha, rel


def abs_path(rel: str) -> Path:
    return FILES_DIR / rel
