from parsing.invoice_text import parse_invoice_text
from parsing.models import ParsedInvoice, cross_check
from parsing.pipeline import parse_file
from parsing.railway import parse_railway_text


def test_cross_check_flags_abnormal_number_and_mismatch():
    r = ParsedInvoice(invoice_number="123", amount_excl_tax=100.0, tax_amount=6.0, total_amount=107.0)
    warns = cross_check(r)
    assert "发票号码位数异常（数电票常见为 20 位）" in warns
    assert "金额勾稽不平：不含税 + 税额 ≠ 价税合计" in warns


def test_cross_check_accepts_balanced_amounts():
    r = ParsedInvoice(invoice_number="25312000000042000001", amount_excl_tax=100.0, tax_amount=6.0, total_amount=106.0)
    assert cross_check(r) == []


def test_parse_invoice_text_extracts_core_fields():
    text = """
    电子发票（普通发票）
    发票号码：25312000000042000001
    开票日期：2026年11月05日
    购买方 名称：甲方科技有限公司
    销售方 名称：乙方服务有限公司
    合计 ¥100.00 ¥6.00
    价税合计（小写）¥106.00
    """
    r = parse_invoice_text(text)
    assert r.type == "普票"
    assert r.invoice_number == "25312000000042000001"
    assert r.issue_date == "2026-11-05"
    assert r.buyer_name == "甲方科技有限公司"
    assert r.seller_name == "乙方服务有限公司"
    assert r.amount_excl_tax == 100.0
    assert r.tax_amount == 6.0
    assert r.total_amount == 106.0
    fin = r.finalize()
    assert fin.ok is True
    assert fin.needs_review is True


def test_parse_railway_text_extracts_trip_note_and_amount():
    text = """
    铁路电子客票
    2026年10月29日
    金山北站 → 杭州东站 D381
    票价：¥73.00
    """
    r = parse_railway_text(text)
    assert r.type == "铁路电子客票"
    assert r.source == "railway"
    assert r.total_amount == 73.0
    assert r.issue_date == "2026-10-29"
    assert r.notes == "金山北站—杭州东站 D381"
    assert r.finalize().ok is True


def test_parse_file_unknown_binary_degrades_gracefully():
    r = parse_file(b"\x00\x01\x02not-a-known-invoice", "blob.bin")
    assert r.ok is False
    assert r.source is None
    assert r.needs_review is True
    assert r.invoice_number is None
