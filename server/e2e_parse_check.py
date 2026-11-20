# E2E：解析流水线（临时目录独立服务，不碰真实数据）
import io

import cv2
import requests

from e2e_common import TempServer, bootstrap

# 合成数电票二维码（cv2 生成的是 37px 原生模块图，顺带覆盖小图放大路径）
payload = "01,10,,25312000000041199807,¥156.04,20261115,4A5B6C7D8E"
img = cv2.QRCodeEncoder_create().encode(payload)
ok, buf = cv2.imencode(".png", img)
assert ok
png = buf.tobytes()

with TempServer(port=8002) as srv:
    B = srv.base
    s = requests.Session()
    bootstrap(s, B)
    cid = s.post(f"{B}/api/companies", json={"name": "测试公司"}).json()["id"]

    # ① 上传 → parse：二维码字段全带出
    fid = s.post(f"{B}/api/files/upload",
                 files={"files": ("25312000000041199807.png", io.BytesIO(png), "image/png")}
                 ).json()["files"][0]["id"]
    parsed = s.post(f"{B}/api/invoices/parse", json={"file_ids": [fid]}).json()["results"][0]["parsed"]
    assert parsed["ok"] and parsed["source"] == "qr"
    assert parsed["invoice_number"] == "25312000000041199807"
    assert parsed["total_amount"] == 156.04 and parsed["issue_date"] == "2026-11-15"
    assert parsed["type"] == "普票" and parsed["needs_review"] is True
    print("① 二维码解析 ✓", {k: parsed[k] for k in ("source", "invoice_number", "total_amount", "issue_date")})

    # ② 解析 → 入库闭环，同号 409
    inv = s.post(f"{B}/api/invoices", json={
        "company_id": cid, "invoice_number": parsed["invoice_number"],
        "type": parsed["type"], "total_amount": parsed["total_amount"],
        "issue_date": parsed["issue_date"], "file_ids": [fid], "needs_review": True}).json()
    assert inv["files"][0]["id"] == fid
    r = s.post(f"{B}/api/invoices", json={
        "company_id": cid, "invoice_number": parsed["invoice_number"],
        "type": "普票", "total_amount": 1.0})
    assert r.status_code == 409 and r.json()["detail"]["existing_id"] == inv["id"]
    print("② 入库挂附件 + 同号 409 ✓")

    # ③ 垃圾字节 → ok:false 手动兜底；批量独立降级
    gid = s.post(f"{B}/api/files/upload",
                 files={"files": ("garbage.bin", io.BytesIO(b"\x00\x01garbage"), "application/octet-stream")}
                 ).json()["files"][0]["id"]
    rows = s.post(f"{B}/api/invoices/parse", json={"file_ids": [fid, gid]}).json()["results"]
    assert [(x["file_id"], x["parsed"]["ok"]) for x in rows] == [(fid, True), (gid, False)]
    print("③ 垃圾降级 + 批量独立 ✓")

print("\n解析端点全部通过 ✓")
