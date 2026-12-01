# E2E：认证、owner 隔离、登录限速、账号管理、v1→v2 迁移（全部在临时目录，独立端口）
import io
import os
import sqlite3
import tempfile

import requests

from e2e_common import TempServer, bootstrap, login

ADMIN_PW = "e2e-admin-pw"

with TempServer(port=8001) as srv:
    B = srv.base
    admin = requests.Session()

    # ① 初始状态：需要初始化管理员，未登录一律 401
    st = admin.get(f"{B}/api/auth/status").json()
    assert st["user"] is None and st["needs_bootstrap"] is True, st
    assert st["allow_registration"] is True, st
    assert admin.get(f"{B}/api/invoices").status_code == 401
    assert admin.get(f"{B}/api/stats").status_code == 401
    print("① 未登录全 401，status 报 needs_bootstrap ✓")

    # ② bootstrap 校验：弱密码 422；二次 bootstrap 409
    r = admin.post(f"{B}/api/auth/bootstrap", json={"username": "admin", "password": "short"})
    assert r.status_code == 422
    me = bootstrap(admin, B, password=ADMIN_PW)
    assert me["role"] == "admin"
    r = admin.post(f"{B}/api/auth/bootstrap", json={"username": "x", "password": "12345678"})
    assert r.status_code == 409
    print("② bootstrap（弱密码 422 / 创建 / 重复 409）✓")

    # ③ admin 建数据：公司 + 发票 + 附件
    r = admin.post(f"{B}/api/companies", json={"name": "上海科锐智能科技有限公司"})
    cid = r.json()["id"]
    png = b"\x89PNG\r\n\x1a\nfakepngbytes"
    fid = admin.post(f"{B}/api/files/upload",
                     files={"files": ("a.png", io.BytesIO(png), "image/png")}).json()["files"][0]["id"]
    inv = admin.post(f"{B}/api/invoices", json={
        "company_id": cid, "invoice_number": "25312000000041100001", "type": "普票",
        "seller_name": "高德软件有限公司", "total_amount": 23.5,
        "issue_date": "2026-11-12", "file_ids": [fid]}).json()
    print("③ admin 建司/上传/录票 ✓ 发票 id:", inv["id"])

    # ④ 隔离：bob 看不见 admin 的任何东西，但能建同名公司
    admin.post(f"{B}/api/admin/users", json={"username": "bob", "password": "bob-password-9"})
    bob = requests.Session()
    login(bob, B, "bob", "bob-password-9")
    assert bob.get(f"{B}/api/companies").json() == []
    assert bob.get(f"{B}/api/invoices").json()["total"] == 0
    assert bob.get(f"{B}/api/invoices/{inv['id']}").status_code == 404
    assert bob.get(f"{B}/api/files/{fid}/download").status_code == 404
    assert bob.post(f"{B}/api/invoices/parse", json={"file_ids": [fid]}).status_code == 404
    assert bob.post(f"{B}/api/companies", json={"name": "上海科锐智能科技有限公司"}).status_code == 201
    assert bob.get(f"{B}/api/stats").json()["total"]["count"] == 0
    print("④ owner 隔离：公司/发票/附件/parse/stats 全部不可见，同名公司可建 ✓")

    # ⑤ bob 的附件 admin 也 parse 不了（附件属主校验是双向的）
    bf = bob.post(f"{B}/api/files/upload",
                  files={"files": ("b.pdf", io.BytesIO(b"%PDF-bob"), "application/pdf")}).json()["files"][0]["id"]
    assert admin.post(f"{B}/api/invoices/parse", json={"file_ids": [bf]}).status_code == 404
    print("⑤ 附件属主双向校验 ✓")

    # ⑥ 登录限速：carol 连错 5 次后锁定（正确密码也 429）
    admin.post(f"{B}/api/admin/users", json={"username": "carol", "password": "carol-pw-12345"})
    carol = requests.Session()
    for _ in range(5):
        r = carol.post(f"{B}/api/auth/login", json={"username": "carol", "password": "wrong-password"})
        assert r.status_code == 401
    r = carol.post(f"{B}/api/auth/login", json={"username": "carol", "password": "carol-pw-12345"})
    assert r.status_code == 429, r.text
    print("⑥ 登录限速：5 错锁定，正确密码也暂拒 ✓")

    # ⑦ 改密：旧密码失效、新密码可登；其他会话被踢、当前会话保留
    s1 = requests.Session()
    login(s1, B, "bob", "bob-password-9")  # bob 在别处的会话
    bob.post(f"{B}/api/auth/change-password",
             json={"old_password": "bob-password-9", "new_password": "bob-new-pw-99"})
    assert s1.get(f"{B}/api/auth/status").json()["user"] is None       # 其他会话已失效
    assert bob.get(f"{B}/api/auth/status").json()["user"] is not None  # 当前会话保留
    s2 = requests.Session()
    assert s2.post(f"{B}/api/auth/login", json={"username": "bob", "password": "bob-password-9"}).status_code == 401
    login(s2, B, "bob", "bob-new-pw-99")
    print("⑦ 改密：旧密码拒、新密码登、其他会话踢、当前保留 ✓")

    # ⑧ 账号管理保护：不能删自己 / 有数据的用户不能删 / 停用立即踢下线
    r = admin.delete(f"{B}/api/admin/users/{me['id']}")
    assert r.status_code == 409
    bob_id = [u for u in admin.get(f"{B}/api/admin/users").json() if u["username"] == "bob"][0]["id"]
    assert admin.delete(f"{B}/api/admin/users/{bob_id}").status_code == 409  # bob 有公司
    admin.patch(f"{B}/api/admin/users/{bob_id}", json={"disabled": True})
    assert s2.get(f"{B}/api/invoices").status_code == 401  # 停用即踢
    print("⑧ 账号管理保护（自删/有数据删/停用踢线）✓")

    # ⑨ 登出
    admin.post(f"{B}/api/auth/logout")
    assert admin.get(f"{B}/api/invoices").status_code == 401
    print("⑨ 登出后会话失效 ✓")

    # ⑫ 自助注册：普通用户拿到会话、数据独立、不能进管理端点
    dave = requests.Session()
    r = dave.post(f"{B}/api/auth/register", json={"username": "dave", "password": "short"})
    assert r.status_code == 422
    r = dave.post(f"{B}/api/auth/register", json={"username": "dave", "password": "dave-pw-12345"})
    assert r.status_code == 201, r.text
    assert r.json()["user"]["role"] == "user"
    assert dave.get(f"{B}/api/invoices").status_code == 200
    assert dave.get(f"{B}/api/invoices").json()["total"] == 0
    assert dave.get(f"{B}/api/admin/users").status_code == 403
    r = requests.post(f"{B}/api/auth/register", json={"username": "dave", "password": "another-pw-1"})
    assert r.status_code == 409
    login(admin, B, "admin", ADMIN_PW)
    assert any(u["username"] == "dave" and u["role"] == "user"
               for u in admin.get(f"{B}/api/admin/users").json())
    print("⑫ 自助注册（弱密码拒 / role=user / 隔离 / 不能进管理端点 / 重名 409）✓")

# ⑩ v1 → v2 迁移 + 存量认领：预置一个 v1 形态的库，启动即迁移，bootstrap 认领
tmp = tempfile.mkdtemp(prefix="fapiao-mig-")
conn = sqlite3.connect(os.path.join(tmp, "invoice.db"))
conn.executescript("""
PRAGMA user_version = 1;
CREATE TABLE company (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, tax_id TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
CREATE TABLE invoice (id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES company(id),
  invoice_number TEXT, invoice_code TEXT, type TEXT NOT NULL DEFAULT '普票',
  seller_name TEXT, buyer_name TEXT, amount_excl_tax REAL, tax_amount REAL,
  total_amount REAL NOT NULL, issue_date TEXT, billing_period TEXT,
  is_substitute INTEGER NOT NULL DEFAULT 0, reimbursement_status TEXT NOT NULL DEFAULT '未报销',
  needs_review INTEGER NOT NULL DEFAULT 0, notes TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime')), deleted_at TEXT);
CREATE TABLE invoice_file (id INTEGER PRIMARY KEY,
  invoice_id INTEGER REFERENCES invoice(id) ON DELETE SET NULL,
  sha256 TEXT NOT NULL, storage_path TEXT NOT NULL, original_name TEXT NOT NULL,
  mime TEXT, size INTEGER NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
INSERT INTO company (id, name) VALUES (1, '老数据公司');
INSERT INTO invoice (id, company_id, invoice_number, total_amount, issue_date)
  VALUES (1, 1, '25312000000000000001', 100.0, '2026-01-01');
""")
conn.commit()
conn.close()

with TempServer(port=8001, data_dir=tmp) as srv:
    B = srv.base
    s = requests.Session()
    st = s.get(f"{B}/api/auth/status").json()
    assert st["needs_bootstrap"] is True
    bootstrap(s, B, password=ADMIN_PW)
    d = s.get(f"{B}/api/invoices").json()
    assert d["total"] == 1 and d["items"][0]["invoice_number"] == "25312000000000000001", d
    assert s.get(f"{B}/api/companies").json()[0]["name"] == "老数据公司"
    print("⑩ v1→v2 迁移 + 存量认领给首个管理员 ✓")

    # ⑪ 回收站 30 天到期清扫：软删除 → 回填 31 天前 → 登录触发扫描 → 消失
    inv_id = d["items"][0]["id"]
    s.delete(f"{B}/api/invoices/{inv_id}")
    assert s.get(f"{B}/api/invoices", params={"trashed": "true"}).json()["total"] == 1
    srv.proc.terminate(); srv.proc.wait()  # 停服直接改库回填时间
    c2 = sqlite3.connect(os.path.join(tmp, "invoice.db"))
    c2.execute("UPDATE invoice SET deleted_at = datetime('now', 'localtime', '-31 days')")
    c2.commit(); c2.close()
    srv2 = TempServer(port=8001, data_dir=tmp)
    with srv2:
        s2 = requests.Session()
        login(s2, srv2.base, "admin", ADMIN_PW)  # 登录触发清扫
        assert s2.get(f"{srv2.base}/api/invoices", params={"trashed": "true"}).json()["total"] == 0
    print("⑪ 回收站 31 天到期，登录时自动清扫 ✓")

# ⑬ 注册与登录限速都按真实客户端 IP：XFF 分桶、最左伪造无效、互不拖累
with TempServer(port=8002, env={"REGISTER_LIMIT_PER_HOUR": "2"}) as srv2:
    B2 = srv2.base

    def reg(ip, name, pw="reg-pw-12345"):
        return requests.post(f"{B2}/api/auth/register",
                             headers={"X-Forwarded-For": ip},
                             json={"username": name, "password": pw})

    h1 = "198.51.100.7"
    assert reg(h1, "reg-a1").status_code == 201
    assert reg(h1, "reg-a2").status_code == 201
    assert reg(h1, "reg-a3").status_code == 429                    # 同一真实 IP 超限
    assert reg(f"203.0.113.99, {h1}", "reg-a4").status_code == 429  # 最左伪造无效
    assert reg("198.51.100.8", "reg-b1").status_code == 201         # 另一 IP 不受拖累

    # 登录锁定同样按真实 IP：A 连错 5 次，B 仍可正常登录（旧实现会全站锁死该用户名）
    for _ in range(5):
        r = requests.post(f"{B2}/api/auth/login",
                          headers={"X-Forwarded-For": "198.51.100.8"},
                          json={"username": "reg-b1", "password": "wrong-password"})
        assert r.status_code == 401
    r = requests.post(f"{B2}/api/auth/login",
                      headers={"X-Forwarded-For": "198.51.100.9"},
                      json={"username": "reg-b1", "password": "reg-pw-12345"})
    assert r.status_code == 200, r.text
    r = requests.post(f"{B2}/api/auth/login",
                      headers={"X-Forwarded-For": "198.51.100.8"},
                      json={"username": "reg-b1", "password": "reg-pw-12345"})
    assert r.status_code == 429, r.text
    print("⑬ 注册/登录限速按真实 IP（XFF 分桶 / 伪造左端无效 / 不互相拖累）✓")

# ⑭ 对端不受信时忽略 XFF：TRUSTED_PROXIES 置空，所有请求共用一个桶
with TempServer(port=8003, env={"REGISTER_LIMIT_PER_HOUR": "2",
                                "TRUSTED_PROXIES": ""}) as srv3:
    B3 = srv3.base
    for i, ip in enumerate(["198.51.100.7", "198.51.100.8"]):
        r = requests.post(f"{B3}/api/auth/register", headers={"X-Forwarded-For": ip},
                          json={"username": f"untrusted-{i}", "password": "reg-pw-12345"})
        assert r.status_code == 201, r.text
    r = requests.post(f"{B3}/api/auth/register", headers={"X-Forwarded-For": "198.51.100.9"},
                      json={"username": "untrusted-x", "password": "reg-pw-12345"})
    assert r.status_code == 429, r.text
    print("⑭ 不受信对端：XFF 一律忽略，无法伪造成多来源 ✓")

print("\n认证与隔离全部通过 ✓")
