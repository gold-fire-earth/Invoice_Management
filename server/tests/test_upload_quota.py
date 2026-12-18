import io
import os
import sqlite3

import pytest
import requests

from tests.conftest import bootstrap, login


MB = 1024 * 1024


def pytest_generate_tests(metafunc):
    # apply quota env to tests in this module that take temp_server
    if "temp_server" in metafunc.fixturenames and metafunc.module.__name__.endswith("test_upload_quota"):
        metafunc.parametrize("temp_server", [{"port": 18101, "env": {"MAX_UPLOAD_MB": "1", "USER_STORAGE_QUOTA_MB": "2"}}], indirect=True)


def _disk_file_count(root: str) -> int:
    files_dir = os.path.join(root, "files")
    return sum(len(files) for _, _, files in os.walk(files_dir))


def _db_scalar(tmp: str, sql: str, params=()):
    conn = sqlite3.connect(os.path.join(tmp, "invoice.db"))
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


def test_upload_size_and_quota_limits(temp_server):
    # uses default env from this module fixture via param in test call site
    B = temp_server.base
    admin = requests.Session()
    bootstrap(admin, B)

    st0 = admin.get(f"{B}/api/auth/status").json()
    assert st0["storage_used_bytes"] == 0
    assert st0["storage_quota_bytes"] == 2 * MB
    assert st0["max_upload_bytes"] == 1 * MB

    big = admin.post(f"{B}/api/files/upload", files={
        "files": ("big.bin", io.BytesIO(b"a" * (MB + 1)), "application/octet-stream")})
    assert big.status_code == 413 and "上限" in big.json()["detail"]
    assert _disk_file_count(temp_server.data_dir) == 0
    assert _db_scalar(temp_server.data_dir, "SELECT COUNT(*) FROM invoice_file") == 0

    ok1 = admin.post(f"{B}/api/files/upload", files={
        "files": ("a.bin", io.BytesIO(b"a" * MB), "application/octet-stream")})
    assert ok1.status_code == 200
    ok2 = admin.post(f"{B}/api/files/upload", files={
        "files": ("b.bin", io.BytesIO(b"b" * MB), "application/octet-stream")})
    assert ok2.status_code == 200

    files_before = _disk_file_count(temp_server.data_dir)
    over = admin.post(f"{B}/api/files/upload", files={
        "files": ("c.bin", io.BytesIO(b"c"), "application/octet-stream")})
    assert over.status_code == 413 and "配额" in over.json()["detail"]
    assert _db_scalar(temp_server.data_dir, "SELECT COUNT(*) FROM invoice_file") == 2
    assert _disk_file_count(temp_server.data_dir) == files_before

    st1 = admin.get(f"{B}/api/auth/status").json()
    stats = admin.get(f"{B}/api/stats").json()
    assert st1["storage_used_bytes"] == 2 * MB
    assert stats["storage_used_bytes"] == 2 * MB
    assert stats["storage_quota_bytes"] == 2 * MB


def test_multi_file_upload_is_atomic_and_early_stops(temp_server):
    B = temp_server.base
    admin = requests.Session()
    bootstrap(admin, B)
    admin.post(f"{B}/api/admin/users", json={"username": "bob", "password": "bob-password-9"})
    bob = requests.Session()
    login(bob, B, "bob", "bob-password-9")

    ok = bob.post(f"{B}/api/files/upload", files={
        "files": ("bob1.bin", io.BytesIO(b"x" * MB), "application/octet-stream")})
    assert ok.status_code == 200

    bob_used_before = bob.get(f"{B}/api/auth/status").json()["storage_used_bytes"]
    disk_before = _disk_file_count(temp_server.data_dir)
    rows_before = _db_scalar(temp_server.data_dir, "SELECT COUNT(*) FROM invoice_file")

    # second file would push over quota; request must be rejected and leave no trace
    over = bob.post(f"{B}/api/files/upload", files=[
        ("files", ("p1.bin", io.BytesIO(b"p" * (600 * 1024)), "application/octet-stream")),
        ("files", ("p2.bin", io.BytesIO(b"q" * (600 * 1024)), "application/octet-stream")),
    ])
    assert over.status_code == 413
    assert bob.get(f"{B}/api/auth/status").json()["storage_used_bytes"] == bob_used_before
    assert _db_scalar(temp_server.data_dir, "SELECT COUNT(*) FROM invoice_file") == rows_before
    assert _disk_file_count(temp_server.data_dir) == disk_before
