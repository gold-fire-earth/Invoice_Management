"""数电票/增值税票的 PDF 文本层正则解析（二维码的兜底路径）。"""
import re

from .models import ParsedInvoice


def _norm_date(y: str, m: str, d: str) -> str:
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def parse_invoice_text(text: str) -> ParsedInvoice:
    r = ParsedInvoice(source="text")
    t = text.replace(" ", "").replace("\u3000", "")

    # 票种（票面标题）
    if "增值税专用发票" in t:
        r.type = "专票"
    elif "普通发票" in t:
        r.type = "普票"

    m = re.search(r"发票号码[：:]?(\d{8,20})", t)
    if m:
        r.invoice_number = m.group(1)
    m = re.search(r"发票代码[：:]?(\d{10,12})", t)
    if m:
        r.invoice_code = m.group(1)

    m = re.search(r"开票日期[：:]?(\d{4})年(\d{1,2})月(\d{1,2})日", t)
    if m:
        r.issue_date = _norm_date(*m.groups())
    else:
        m = re.search(r"开票日期[：:]?(\d{4})-(\d{2})-(\d{2})", t)
        if m:
            r.issue_date = _norm_date(*m.groups())

    # 价税合计（小写）——主展示口径
    m = re.search(r"价税合计[（(]小写[）][：:]?[¥￥]?([\d,]+\.\d{2})", t)
    if m:
        r.total_amount = float(m.group(1).replace(",", ""))

    # 合计行：¥金额 ¥税额（价税合计前的第一处「合计」，排除「价税合计」自身）
    m = re.search(r"(?<!价)合计[¥￥]?([\d,]+\.\d{2})[¥￥]?([\d,]+\.\d{2})", t)
    if m:
        r.amount_excl_tax = float(m.group(1).replace(",", ""))
        r.tax_amount = float(m.group(2).replace(",", ""))

    # 购买方在前、销售方在后（发票版式固定）
    names = re.findall(r"名\s*称[：:]([^\n：]{3,40})", t)
    names = [n.strip() for n in names if n.strip()]
    if len(names) >= 2:
        r.buyer_name, r.seller_name = names[0], names[1]
    elif len(names) == 1:
        r.seller_name = names[0]

    return r
