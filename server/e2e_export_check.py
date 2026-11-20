# E2E：导出 xlsx / zip（临时目录独立服务，不碰真实数据）
import hashlib
import io
import zipfile

import cv2
import openpyxl
import requests

from e2e_common import TempServer, bootstrap

# 合成二维码 PNG（既是附件也是解析来源）
payload = "01,10,,25312000000041199807,¥156.04,20261115,4A5B6C7D8E"
img = cv2.QRCodeEncoder_create().encode(payload)
ok, buf = cv2.imencode(".png", img)
assert ok
png = buf.tobytes()

with TempServer(port=8003) as srv:
    B = srv.base
    s = requests.Session()
    bootstrap(s, B)
    cid = s.post(f"{B}/api/companies", json={"name": "上海科锐智能科技有限公司"}).json()["id"]

    fid = s.post(f"{B}/api/files/upload",
                 files={"files": ("qr.png", io.BytesIO(png), "image/png")}).json()["files"][0]["id"]
    inv1 = s.post(f"{B}/api/invoices", json={
        "company_id": cid, "invoice_number": "25312000000041199807", "type": "普票",
        "seller_name": "知味观", "total_amount": 156.04, "issue_date": "2026-11-15",
        "file_ids": [fid]}).json()
    s.post(f"{B}/api/invoices", json={
        "company_id": cid, "invoice_number": "25312000000041169333", "type": "铁路电子客票",
        "seller_name": "中国铁路网络有限公司", "total_amount": 73.0, "issue_date": "2026-10-29"})
    s.post(f"{B}/api/invoices", json={
        "company_id": cid, "invoice_number": "25312000000041181207", "type": "专票",
        "seller_name": "如家酒店管理有限公司", "total_amount": 421.0, "issue_date": "2026-11-05",
        "tax_amount": 24.57, "needs_review": True})

    # ① 全量 xlsx：标题/表头/行数/合计与 stats 一致
    r = s.get(f"{B}/api/export", params={"company_id": cid, "format": "xlsx"})
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb.active
    assert ws.cell(1, 1).value == "上海科锐智能科技有限公司 · 发票台账"
    assert [ws.cell(3, c).value for c in range(1, 12)] == [
        "发票号码", "发票代码", "类型", "销售方", "价税合计",
        "开票日期", "报销状态", "替代票", "账期", "备注", "上传日期"]
    body = [[c.value for c in row] for row in ws.iter_rows(min_row=4, max_row=6)]
    stats = s.get(f"{B}/api/stats", params={"company_id": cid}).json()
    assert len(body) == stats["total"]["count"] == 3
    assert abs(sum(row[4] for row in body) - stats["total"]["amount"]) < 0.005
    total_row = [c.value for c in ws[7]]
    assert total_row[3] == "合计 3 张" and total_row[4] == "=SUM(E4:E6)"
    print("① xlsx 全量：表头/行数/合计与 stats 一致 ✓")

    # ② 筛选导出：month=2026-10 只有铁路票
    r = s.get(f"{B}/api/export", params={"company_id": cid, "month": "2026-10", "format": "xlsx"})
    row = [c.value for c in openpyxl.load_workbook(io.BytesIO(r.content)).active[4]]
    assert row[2] == "铁路电子客票" and row[4] == 73.0
    print("② 筛选导出（month=2026-10）命中铁路票 ✓")

    # ③ ids zip：清单 + 附件内容 sha 比对，附件是人话命名
    r = s.get(f"{B}/api/export", params={"ids": inv1["id"], "format": "zip"})
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    assert "发票清单.xlsx" in names
    attachments = [n for n in names if n.startswith("原件/")]
    assert len(attachments) == 1 and attachments[0].endswith(".png") and "156.04" in attachments[0]
    assert hashlib.sha256(zf.read(attachments[0])).hexdigest() == hashlib.sha256(png).hexdigest()
    wb2 = openpyxl.load_workbook(io.BytesIO(zf.read("发票清单.xlsx")))
    assert wb2.active.cell(4, 1).value == "25312000000041199807"
    print("③ zip 原件包：清单 + 可读命名附件，内容一致 ✓", attachments)

    # ④ 空结果 + 非法格式
    r = s.get(f"{B}/api/export", params={"ids": "999", "format": "xlsx"})
    assert openpyxl.load_workbook(io.BytesIO(r.content)).active.cell(4, 1).value is None
    r = s.get(f"{B}/api/export", params={"ids": "999", "format": "zip"})
    assert zipfile.ZipFile(io.BytesIO(r.content)).namelist() == ["发票清单.xlsx"]
    assert s.get(f"{B}/api/export", params={"format": "pdf"}).status_code == 422
    print("④ 空结果 / 非法 format 422 ✓")

print("\n导出端点全部通过 ✓")
