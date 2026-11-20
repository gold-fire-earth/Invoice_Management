"""12306 铁路电子客票（报销凭证）文本解析。

除常规字段外，自动拼行程备注——前同事系统里
「2026-10-29-金山北-杭州东-D381」那种备注就是这条流水线的产品。
"""
import re

from .invoice_text import parse_invoice_text, _norm_date

# 站名后缀常见的方位词，避免把上一行的「次」等字吞进站名
_STATION = r"[\u4e00-\u9fa5]{2,8}?(?:东|西|南|北)?站"


def _clean_station(s: str) -> str:
    return re.sub(r"^[次至自从到达乘]+", "", s)


def parse_railway_text(text: str) -> object:
    r = parse_invoice_text(text)
    r.source = "railway"
    r.type = "铁路电子客票"

    t = re.sub(r"[ \t\u3000]+", "", text)

    # 报销凭证没有「价税合计」字样，金额写作「票价 ¥73.00」——抓第一处带币符的两位小数
    if r.total_amount is None:
        m = re.search(r"[¥￥]([\d,]+\.\d{2})", t)
        if m:
            r.total_amount = float(m.group(1).replace(",", ""))

    if not r.issue_date:
        m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", t) or \
            re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
        if m:
            r.issue_date = _norm_date(*m.groups())

    # 车次号：\b 在 CJK 接字母处不可靠（中文也是 \w），用环视限定独立车次号
    trip = re.search(r"(?<![A-Z0-9])([GDCZTK]\d{1,5})(?![0-9])", t)
    seg = re.search(rf"({_STATION})\s*(?:→|—|－|--|至)\s*({_STATION})", t)

    parts = []
    if seg:
        parts.append(f"{_clean_station(seg.group(1))}—{_clean_station(seg.group(2))}")
    if trip:
        parts.append(trip.group(1))
    if parts:
        r.notes = " ".join(parts)

    return r
