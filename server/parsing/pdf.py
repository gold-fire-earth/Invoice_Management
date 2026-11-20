"""PDF 文本提取与首页渲染（pypdfium2）。"""
import numpy as np
import pypdfium2 as pdfium


def extract_text(data: bytes) -> str:
    """取第一页文本层。数电票/12306 凭证均有文本层。"""
    pdf = pdfium.PdfDocument(data)
    try:
        page = pdf[0]
        textpage = page.get_textpage()
        return textpage.get_text_range() or ""
    finally:
        pdf.close()


def render_first_page(data: bytes, scale: float = 3.0) -> np.ndarray | None:
    """首页渲染成 BGR 图（用于二维码识别），scale 3 ≈ 216dpi。"""
    pdf = pdfium.PdfDocument(data)
    try:
        page = pdf[0]
        bitmap = page.render(scale=scale)
        pil = bitmap.to_pil().convert("RGB")
        return np.asarray(pil)[:, :, ::-1]  # RGB → BGR
    finally:
        pdf.close()
