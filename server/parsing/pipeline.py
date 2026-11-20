"""解析流水线：类型嗅探 → 二维码（首选）→ 文本层兜底 → 铁路客票模板。

原则：永远不让解析失败阻塞录入——失败只是退化成手动填表 + 待核对标记。
"""
from pathlib import Path

from .invoice_text import parse_invoice_text
from .models import ParsedInvoice
from .pdf import extract_text, render_first_page
from .qr import decode_qr_from_bytes, decode_qr_image, parse_qr_payload
from .railway import parse_railway_text


def _sniff(data: bytes, name: str) -> str:
    ext = Path(name or "").suffix.lower()
    if data.startswith(b"%PDF"):
        return "pdf"
    if data[:2] == b"PK":
        return "ofd"  # OFD 是 zip 容器，结构化解析后续版本再做
    if data.startswith(b"\x89PNG") or data.startswith(b"\xff\xd8") or ext in {".png", ".jpg", ".jpeg", ".webp"}:
        return "image"
    if data.lstrip()[:5] == b"<?xml":
        return "xml"
    return "bin"


def parse_file(data: bytes, original_name: str) -> ParsedInvoice:
    kind = _sniff(data, original_name)

    if kind == "pdf":
        text = ""
        try:
            text = extract_text(data)
        except Exception:
            text = ""
        if "铁路电子客票" in text or "铁路客票" in text:
            r = parse_railway_text(text)
        else:
            r = parse_invoice_text(text)

        # 票面二维码优先：字段又准又稳，覆盖文本层结果
        try:
            img = render_first_page(data)
        except Exception:
            img = None
        if img is not None:
            payload = decode_qr_image(img)
            if payload:
                qr = parse_qr_payload(payload)
                if qr:
                    conflicts = [k for k, v in qr.items()
                                 if getattr(r, k, None) is not None and getattr(r, k) != v]
                    if conflicts:
                        r.warnings.append("二维码与票面文本不一致（已采用二维码）：" + "、".join(conflicts))
                    r = r.model_copy(update=qr)
                    r.source = "qr"
        return r.finalize()

    if kind == "image":
        payload = decode_qr_from_bytes(data)
        if payload:
            fields = parse_qr_payload(payload)
            if fields:
                return ParsedInvoice(source="qr", **fields).finalize()
        # 纯拍照件：本地 OCR 属后续里程碑，先退化成手动
        return ParsedInvoice().finalize()

    return ParsedInvoice().finalize()
