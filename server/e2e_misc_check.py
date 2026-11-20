# E2E：安全加固 / 加密 zip / 附件 GC / 跨公司同号 / 解析交叉校验（临时目录独立服务）
import io
import os
import sqlite3
import sys

import pyzipper
import requests

from e2e_common import TempServer, bootstrap, login

SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SERVER_DIR)

# ⓪ 单元级：解析交叉校验
from parsing.models import ParsedInvoice

r = ParsedInvoice(invoice_number="12345", total_amount=100.0,
                  amount_excl_tax=90.0, tax_amount=5.0).finalize()
assert r.warnings == ["发票号码位数异常（数电票常见为 20 位）",
                      "金额勾稽不平：不含税 + 税额 ≠ 价税合计"], r.warnings
r2 = ParsedInvoice(invoice_number="25312000000041199807", total_amount=156.04,
                   amount_excl_tax=137.17, tax_amount=18.87).finalize()
assert r2.warnings == [], r2.warnings
print("⓪ 解析交叉校验（位数/勾稽）✓")

SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'

with TempServer(port=8004) as srv:
    B = srv.base
    s = requests.Session()
    bootstrap(s, B)
    c1 = s.post(f"{B}/api/companies", json={"name": "甲公司"}).json()["id"]
    c2 = s.post(f"{B}/api/companies", json={"name": "乙公司"}).json()["id"]

    # ① MIME 伪造防护：SVG 内容谎报 image/svg+xml → 存 .bin → 响应必须 octet-stream
    up = s.post(f"{B}/api/files/upload", files={
        "files": ("evil.svg", io.BytesIO(SVG), "image/svg+xml")}).json()["files"][0]
    ct = s.get(f"{B}/api/files/{up['id']}/preview").headers["Content-Type"]
    assert ct == "application/octet-stream", ct
    dl = s.get(f"{B}/api/files/{up['id']}/download")
    assert dl.headers["Content-Type"] == "application/octet-stream"
    # 扩展名在白名单但声明谎报：按扩展名给 MIME
    up2 = s.post(f"{B}/api/files/upload", files={
        "files": ("lie.png", io.BytesIO(b"\x89PNG\r\n\x1a\n"), "image/svg+xml")}).json()["files"][0]
    ct2 = s.get(f"{B}/api/files/{up2['id']}/preview").headers["Content-Type"]
    assert ct2 == "image/png", ct2
    # 安全响应头
    h = s.get(f"{B}/api/health")
    assert h.headers.get("X-Content-Type-Options") == "nosniff"
    assert h.headers.get("X-Frame-Options") == "DENY"
    print("① MIME 伪造防护 + 安全响应头 ✓")

    # ② 加密 zip：正确密码可解，错误密码拒
    fid = up2["id"]
    inv = s.post(f"{B}/api/invoices", json={
        "company_id": c1, "invoice_number": "25312000000041200001", "type": "普票",
        "seller_name": "测试", "total_amount": 10.0, "issue_date": "2026-11-19",
        "file_ids": [fid]}).json()
    r = s.get(f"{B}/api/export", params={"ids": str(inv["id"]), "format": "zip",
                                         "password": "secret-pw-1"})
    zf = pyzipper.AESZipFile(io.BytesIO(r.content))
    zf.setpassword(b"secret-pw-1")
    names = zf.namelist()
    assert "发票清单.xlsx" in names and any(n.startswith("原件/") for n in names)
    try:
        zf2 = pyzipper.AESZipFile(io.BytesIO(r.content))
        zf2.setpassword(b"wrong")
        zf2.read("发票清单.xlsx")
        raise AssertionError("错误密码居然能解")
    except (RuntimeError, pyzipper.BadZipFile):
        pass
    print("② 加密 zip：对密可解 / 错密拒 ✓")

    # ③ 跨公司同号：同 owner 另一家公司用同号 → 201 + warnings 提醒（不阻断）
    inv2 = s.post(f"{B}/api/invoices", json={
        "company_id": c2, "invoice_number": "25312000000041200001", "type": "普票",
        "seller_name": "测试二", "total_amount": 20.0}).json()
    assert inv2["warnings"] and "甲公司" in inv2["warnings"][0], inv2.get("warnings")
    print("③ 跨公司同号提醒（不阻断）✓", inv2["warnings"][0])

    # ④ 附件 GC：孤儿行回填 8 天前 → 重启触发清扫 → 行与磁盘文件一起消失
    orphan_id = up["id"]
    import glob
    rel = sqlite3.connect(os.path.join(srv.tmp, "invoice.db")).execute(
        "SELECT storage_path FROM invoice_file WHERE id=?", (orphan_id,)).fetchone()[0]
    disk = os.path.join(srv.tmp, "files", rel)
    assert os.path.exists(disk)
    srv.proc.terminate(); srv.proc.wait()
    conn = sqlite3.connect(os.path.join(srv.tmp, "invoice.db"))
    conn.execute("UPDATE invoice_file SET created_at = datetime('now','localtime','-8 days')"
                 " WHERE id=?", (orphan_id,))
    conn.commit(); conn.close()
    with TempServer(port=8004, data_dir=srv.tmp) as srv2:
        # health 就绪 = lifespan 完成 = GC 已跑（启动时触发）
        assert not os.path.exists(disk), "磁盘文件未回收"
        s2 = requests.Session()
        login(s2, srv2.base, "admin", "e2e-admin-pw")
        assert s2.get(f"{srv2.base}/api/files/{orphan_id}/preview").status_code == 404
    print("④ 附件 GC：孤儿行 + 无引用磁盘文件回收 ✓")

print("\n安全与优化项全部通过 ✓")
