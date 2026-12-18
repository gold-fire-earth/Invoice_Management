# E2E：Phase 1 后端工单回归——批量操作 / 待核对筛选 / 上传配额（临时目录独立服务）
import io
import os
import sqlite3

import openpyxl
import requests

from e2e_common import TempServer, bootstrap, login

MB = 1024 * 1024
ADMIN_PW = "e2e-admin-pw"


def _disk_file_count(root: str) -> int:
    files_dir = os.path.join(root, "files")
    return sum(len(files) for _, _, files in os.walk(files_dir))


def _db_scalar(tmp: str, sql: str, params=()):
    conn = sqlite3.connect(os.path.join(tmp, "invoice.db"))
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


def _xlsx_rows(content: bytes):
    ws = openpyxl.load_workbook(io.BytesIO(content)).active
    body = []
    row = 4
    while ws.cell(row, 1).value or ws.cell(row, 4).value:
        if str(ws.cell(row, 4).value or "").startswith("合计"):
            break
        body.append([ws.cell(row, c).value for c in range(1, 12)])
        row += 1
    total_label = ws.cell(row, 4).value
    return body, total_label


with TempServer(port=8005, env={
        "MAX_UPLOAD_MB": "1",
        "USER_STORAGE_QUOTA_MB": "2"}) as srv:
    B = srv.base
    admin = requests.Session()
    bootstrap(admin, B, password=ADMIN_PW)
    cid = admin.post(f"{B}/api/companies", json={"name": "甲公司"}).json()["id"]

    # ① T1.3 单文件上限：超 1MB 返回 413，不落盘不写库；状态接口附带用量/配额
    st0 = admin.get(f"{B}/api/auth/status").json()
    assert st0["storage_used_bytes"] == 0
    assert st0["storage_quota_bytes"] == 2 * MB
    assert st0["max_upload_bytes"] == 1 * MB

    big = admin.post(f"{B}/api/files/upload", files={
        "files": ("big.bin", io.BytesIO(b"a" * (MB + 1)), "application/octet-stream")})
    assert big.status_code == 413 and "上限" in big.json()["detail"], big.text
    assert _disk_file_count(srv.tmp) == 0
    assert _db_scalar(srv.tmp, "SELECT COUNT(*) FROM invoice_file") == 0

    ok1 = admin.post(f"{B}/api/files/upload", files={
        "files": ("a.bin", io.BytesIO(b"a" * MB), "application/octet-stream")})
    assert ok1.status_code == 200, ok1.text
    ok2 = admin.post(f"{B}/api/files/upload", files={
        "files": ("b.bin", io.BytesIO(b"b" * MB), "application/octet-stream")})
    assert ok2.status_code == 200, ok2.text

    # ② T1.3 总量配额：已达 2MB，再传 1 字节也 413，且不落盘不写库
    files_before = _disk_file_count(srv.tmp)
    over_quota = admin.post(f"{B}/api/files/upload", files={
        "files": ("c.bin", io.BytesIO(b"c"), "application/octet-stream")})
    assert over_quota.status_code == 413 and "配额" in over_quota.json()["detail"], over_quota.text
    assert _db_scalar(srv.tmp, "SELECT COUNT(*) FROM invoice_file") == 2
    assert _disk_file_count(srv.tmp) == files_before == 2
    st1 = admin.get(f"{B}/api/auth/status").json()
    stats = admin.get(f"{B}/api/stats").json()
    assert st1["storage_used_bytes"] == 2 * MB
    assert stats["storage_used_bytes"] == 2 * MB
    assert stats["storage_quota_bytes"] == 2 * MB
    print("①② 上传体积/配额 413 不落盘不写库 + 用量字段 ✓")

    # ③ T1.2 待核对筛选：列表 / 组合筛选 / 导出行为一致
    def mk(num, needs_review, status="未报销", day="01"):
        r = admin.post(f"{B}/api/invoices", json={
            "company_id": cid, "invoice_number": num, "type": "普票",
            "seller_name": "测试", "total_amount": 10.0,
            "issue_date": f"2026-11-{day}", "reimbursement_status": status,
            "needs_review": needs_review})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    inv_a = mk("25312000000042000001", True, day="01")
    inv_b = mk("25312000000042000002", False, day="02")
    inv_c = mk("25312000000042000003", True, status="已报销", day="03")

    assert admin.get(f"{B}/api/invoices").json()["total"] == 3
    d_true = admin.get(f"{B}/api/invoices", params={"needs_review": "true"}).json()
    d_false = admin.get(f"{B}/api/invoices", params={"needs_review": "false"}).json()
    assert d_true["total"] == 2 and {x["id"] for x in d_true["items"]} == {inv_a, inv_c}
    assert d_false["total"] == 1 and d_false["items"][0]["id"] == inv_b
    combo = admin.get(f"{B}/api/invoices", params={
        "needs_review": "true", "status": "已报销"}).json()
    assert combo["total"] == 1 and combo["items"][0]["id"] == inv_c

    exp_true = admin.get(f"{B}/api/export", params={
        "format": "xlsx", "needs_review": "true"})
    assert exp_true.status_code == 200
    rows, total_label = _xlsx_rows(exp_true.content)
    assert len(rows) == 2 and total_label == "合计 2 张", (rows, total_label)
    assert {r[0] for r in rows} == {"25312000000042000003", "25312000000042000001"}

    exp_false = admin.get(f"{B}/api/export", params={
        "format": "xlsx", "needs_review": "false"})
    rows, total_label = _xlsx_rows(exp_false.content)
    assert len(rows) == 1 and rows[0][0] == "25312000000042000002"
    print("③ needs_review 筛选：列表 / 组合 / 导出 ✓")

    # ④ T1.1 批量操作：owner 隔离、越权/不存在 ID 忽略、计数准确、单事务
    admin.post(f"{B}/api/admin/users", json={"username": "bob", "password": "bob-password-9"})
    bob = requests.Session()
    login(bob, B, "bob", "bob-password-9")
    bob_cid = bob.post(f"{B}/api/companies", json={"name": "乙公司"}).json()["id"]
    inv_bob = bob.post(f"{B}/api/invoices", json={
        "company_id": bob_cid, "invoice_number": "25312000000042000004",
        "type": "普票", "seller_name": "测试", "total_amount": 5.0,
        "needs_review": True}).json()["id"]
    assert admin.get(f"{B}/api/invoices", params={"needs_review": "true"}).json()["total"] == 2

    r = admin.post(f"{B}/api/invoices/batch", json={
        "ids": [inv_a, inv_b, inv_bob, 999999],
        "action": "set_status", "reimbursement_status": "报销中"})
    assert r.status_code == 200 and r.json()["updated"] == 2, r.text
    assert admin.get(f"{B}/api/invoices/{inv_a}").json()["reimbursement_status"] == "报销中"
    assert admin.get(f"{B}/api/invoices/{inv_b}").json()["reimbursement_status"] == "报销中"
    assert bob.get(f"{B}/api/invoices/{inv_bob}").json()["reimbursement_status"] == "未报销"

    r = admin.post(f"{B}/api/invoices/batch", json={
        "ids": [inv_a, inv_c, inv_bob, 999999], "action": "mark_reviewed"})
    assert r.status_code == 200 and r.json()["updated"] == 2, r.text
    assert admin.get(f"{B}/api/invoices/{inv_a}").json()["needs_review"] is False
    assert admin.get(f"{B}/api/invoices/{inv_c}").json()["needs_review"] is False
    assert bob.get(f"{B}/api/invoices/{inv_bob}").json()["needs_review"] is True
    assert admin.get(f"{B}/api/invoices", params={"needs_review": "true"}).json()["total"] == 0

    r = admin.post(f"{B}/api/invoices/batch", json={
        "ids": [inv_b, inv_bob, 999999], "action": "trash"})
    assert r.status_code == 200 and r.json()["updated"] == 1, r.text
    assert admin.get(f"{B}/api/invoices/{inv_b}").json()["deleted_at"] is not None
    assert bob.get(f"{B}/api/invoices/{inv_bob}").json()["deleted_at"] is None
    assert admin.get(f"{B}/api/invoices").json()["total"] == 2
    assert admin.get(f"{B}/api/invoices", params={"trashed": "true"}).json()["total"] == 1
    # 已删除发票重复移入回收站不重复计数
    r = admin.post(f"{B}/api/invoices/batch", json={"ids": [inv_b], "action": "trash"})
    assert r.status_code == 200 and r.json()["updated"] == 0, r.text

    # 非法参数 422
    assert admin.post(f"{B}/api/invoices/batch", json={
        "ids": [], "action": "trash"}).status_code == 422
    assert admin.post(f"{B}/api/invoices/batch", json={
        "ids": [inv_a], "action": "nope"}).status_code == 422
    assert admin.post(f"{B}/api/invoices/batch", json={
        "ids": [inv_a], "action": "set_status"}).status_code == 422
    assert admin.post(f"{B}/api/invoices/batch", json={
        "ids": [inv_a], "action": "set_status",
        "reimbursement_status": "乱填"}).status_code == 422
    print("④ 批量改状态 / 标记已核对 / 移入回收站：隔离 + 计数准确 ✓")

    # ⑤ T1.3 多文件请求整体原子校验：任一超配额则整批不落盘不写库
    bob_ok = bob.post(f"{B}/api/files/upload", files={
        "files": ("bob1.bin", io.BytesIO(b"x" * MB), "application/octet-stream")})
    assert bob_ok.status_code == 200, bob_ok.text
    bob_used_before = bob.get(f"{B}/api/auth/status").json()["storage_used_bytes"]
    disk_before = _disk_file_count(srv.tmp)
    rows_before = _db_scalar(srv.tmp, "SELECT COUNT(*) FROM invoice_file")
    over = bob.post(f"{B}/api/files/upload", files=[
        ("files", ("p1.bin", io.BytesIO(b"p" * (600 * 1024)), "application/octet-stream")),
        ("files", ("p2.bin", io.BytesIO(b"q" * (600 * 1024)), "application/octet-stream")),
    ])
    assert over.status_code == 413, over.text
    assert bob.get(f"{B}/api/auth/status").json()["storage_used_bytes"] == bob_used_before
    assert _db_scalar(srv.tmp, "SELECT COUNT(*) FROM invoice_file") == rows_before
    assert _disk_file_count(srv.tmp) == disk_before
    print("⑤ 多文件批量上传超配额整体拒绝，不落盘不写库 ✓")

print("\nPhase 1 后端工单（T1.1/T1.2/T1.3）全部通过 ✓")
