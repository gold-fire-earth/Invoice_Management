import io

import openpyxl
import requests

from tests.conftest import bootstrap, login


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


def _mk(s: requests.Session, base: str, cid: int, num: str, *, needs_review: bool, status="未报销", day="01"):
    r = s.post(f"{base}/api/invoices", json={
        "company_id": cid, "invoice_number": num, "type": "普票",
        "seller_name": "测试", "total_amount": 10.0,
        "issue_date": f"2026-11-{day}", "reimbursement_status": status,
        "needs_review": needs_review})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_batch_ops_owner_isolation_and_limits(temp_server):
    B = temp_server.base
    admin = requests.Session()
    bootstrap(admin, B)
    cid = admin.post(f"{B}/api/companies", json={"name": "甲公司"}).json()["id"]
    inv_a = _mk(admin, B, cid, "25312000000042010001", needs_review=True, day="01")
    inv_b = _mk(admin, B, cid, "25312000000042010002", needs_review=False, day="02")
    inv_c = _mk(admin, B, cid, "25312000000042010003", needs_review=True, status="已报销", day="03")

    admin.post(f"{B}/api/admin/users", json={"username": "bob", "password": "bob-password-9"})
    bob = requests.Session()
    login(bob, B, "bob", "bob-password-9")
    bob_cid = bob.post(f"{B}/api/companies", json={"name": "乙公司"}).json()["id"]
    inv_bob = _mk(bob, B, bob_cid, "25312000000042010004", needs_review=True, day="04")

    r = admin.post(f"{B}/api/invoices/batch", json={
        "ids": [inv_a, inv_b, inv_bob, 999999], "action": "set_status",
        "reimbursement_status": "报销中"})
    assert r.status_code == 200
    assert r.json()["updated"] == 2
    assert admin.get(f"{B}/api/invoices/{inv_a}").json()["reimbursement_status"] == "报销中"
    assert bob.get(f"{B}/api/invoices/{inv_bob}").json()["reimbursement_status"] == "未报销"

    r = admin.post(f"{B}/api/invoices/batch", json={
        "ids": [inv_a, inv_c, inv_bob, 999999], "action": "mark_reviewed"})
    assert r.status_code == 200 and r.json()["updated"] == 2
    assert admin.get(f"{B}/api/invoices/{inv_c}").json()["needs_review"] is False
    assert bob.get(f"{B}/api/invoices/{inv_bob}").json()["needs_review"] is True

    r = admin.post(f"{B}/api/invoices/batch", json={"ids": [inv_b, inv_bob], "action": "trash"})
    assert r.status_code == 200 and r.json()["updated"] == 1
    assert admin.get(f"{B}/api/invoices/{inv_b}").json()["deleted_at"] is not None
    assert bob.get(f"{B}/api/invoices/{inv_bob}").json()["deleted_at"] is None

    # upper bound: max_length=500
    too_many = list(range(1, 502))
    r = admin.post(f"{B}/api/invoices/batch", json={"ids": too_many, "action": "trash"})
    assert r.status_code == 422, r.text

    # invalid action / missing status / empty ids
    assert admin.post(f"{B}/api/invoices/batch", json={"ids": [inv_a], "action": "nope"}).status_code == 422
    assert admin.post(f"{B}/api/invoices/batch", json={"ids": [inv_a], "action": "set_status"}).status_code == 422
    assert admin.post(f"{B}/api/invoices/batch", json={"ids": [], "action": "trash"}).status_code == 422


def test_needs_review_filter_and_export(temp_server):
    B = temp_server.base
    admin = requests.Session()
    bootstrap(admin, B)
    cid = admin.post(f"{B}/api/companies", json={"name": "甲公司"}).json()["id"]
    inv_a = _mk(admin, B, cid, "25312000000042020001", needs_review=True, day="01")
    inv_b = _mk(admin, B, cid, "25312000000042020002", needs_review=False, day="02")
    inv_c = _mk(admin, B, cid, "25312000000042020003", needs_review=True, status="已报销", day="03")

    assert admin.get(f"{B}/api/invoices").json()["total"] == 3
    d_true = admin.get(f"{B}/api/invoices", params={"needs_review": "true"}).json()
    d_false = admin.get(f"{B}/api/invoices", params={"needs_review": "false"}).json()
    assert d_true["total"] == 2 and {x["id"] for x in d_true["items"]} == {inv_a, inv_c}
    assert d_false["total"] == 1 and d_false["items"][0]["id"] == inv_b

    combo = admin.get(f"{B}/api/invoices", params={"needs_review": "true", "status": "已报销"}).json()
    assert combo["total"] == 1 and combo["items"][0]["id"] == inv_c

    exp = admin.get(f"{B}/api/export", params={"format": "xlsx", "needs_review": "true"})
    assert exp.status_code == 200
    rows, total_label = _xlsx_rows(exp.content)
    assert len(rows) == 2 and total_label == "合计 2 张"
    assert {r[0] for r in rows} == {"25312000000042020001", "25312000000042020003"}

    exp_false = admin.get(f"{B}/api/export", params={"format": "xlsx", "needs_review": "false"})
    rows, _ = _xlsx_rows(exp_false.content)
    assert len(rows) == 1 and rows[0][0] == "25312000000042020002"
