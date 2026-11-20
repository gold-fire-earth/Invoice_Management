"""发票二维码解码与字段提取。

数电票/增值税票票面二维码为逗号分隔串：
  [0]=版本号01 [1]=票种标志 [2]=发票代码(数电票为空) [3]=发票号码
  [4]=价税合计(小写) [5]=开票日期YYYYMMDD [6]=校验码…
字段位置稳定、不受版式调整影响，是首选解析路径。
票种标志按常见样本映射：01/03=专票、04/10/11=普票；未识别时留空交人工。
"""
import cv2
import numpy as np

TYPE_FLAGS = {"01": "专票", "03": "专票", "04": "普票", "10": "普票", "11": "普票"}


def decode_qr_image(img: np.ndarray) -> str | None:
    """整页找一遍；找不到再裁左上角（票面二维码固定在左上）找一遍。

    微信/网页截图里的二维码常只有几十像素宽（1 像素/模块），
    这个尺度解不出来——小图先最近邻放大 4 倍再试。
    """
    det = cv2.QRCodeDetector()
    h, w = img.shape[:2]
    candidates = [img, img[: int(h * 0.45), : int(w * 0.55)]]
    if min(h, w) < 400:
        big = cv2.resize(img, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        candidates += [big, big[: int(big.shape[0] * 0.45), : int(big.shape[1] * 0.55)]]
    for cand in candidates:
        if cand.size == 0:
            continue
        try:
            ok, decoded, _, _ = det.detectAndDecodeMulti(cand)
            if ok:
                for s in decoded:
                    if s:
                        return s
            s, _, _ = det.detectAndDecode(cand)
            if s:
                return s
        except cv2.error:
            continue
    return None


def decode_qr_from_bytes(data: bytes) -> str | None:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None
    return decode_qr_image(img)


def parse_qr_payload(payload: str) -> dict:
    tokens = [t.strip() for t in payload.split(",")]
    out: dict = {}
    if len(tokens) < 6 or tokens[0] != "01":
        return out
    if tokens[1] in TYPE_FLAGS:
        out["type"] = TYPE_FLAGS[tokens[1]]
    if tokens[2]:
        out["invoice_code"] = tokens[2]
    if tokens[3]:
        out["invoice_number"] = tokens[3]
    amount = tokens[4].replace("¥", "").replace("￥", "").replace(",", "")
    try:
        out["total_amount"] = float(amount)
    except ValueError:
        pass
    d = tokens[5]
    if len(d) == 8 and d.isdigit():
        out["issue_date"] = f"{d[0:4]}-{d[4:6]}-{d[6:8]}"
    return {k: v for k, v in out.items() if v}
