"""E2E 公用：临时数据目录 + 独立端口的 uvicorn 子进程 + 开号登录助手。

每个测试脚本各自起一个干净服务（INVOICE_DATA_DIR 指向临时目录），
不碰 data/ 里的真实数据。教训来源：obsidian-notes/踩坑记录.md #7（别用长 shell 管道做验证）。
"""
import os
import subprocess
import tempfile
import time

import requests

SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
VENV_PY = os.path.join(SERVER_DIR, ".venv", "bin", "python")


class TempServer:
    def __init__(self, port=8001, data_dir=None, env=None):
        self.port = port
        self.base = f"http://127.0.0.1:{port}"
        self._data_dir = data_dir  # 不传则自动建临时目录（v1 迁移测试要预置内容）
        self._extra_env = env or {}  # 覆盖注册限速/受信代理等配置

    def __enter__(self):
        self.tmp = self._data_dir or tempfile.mkdtemp(prefix="fapiao-e2e-")
        env = {**os.environ, "INVOICE_DATA_DIR": self.tmp, **self._extra_env}
        self.proc = subprocess.Popen(
            [VENV_PY, "-m", "uvicorn", "main:app", "--app-dir", SERVER_DIR,
             "--host", "127.0.0.1", "--port", str(self.port), "--no-proxy-headers"],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                requests.get(self.base + "/api/health", timeout=1)
                return self
            except Exception:
                time.sleep(0.5)
        self.__exit__(None, None, None)
        raise RuntimeError("E2E 服务未能在 30 秒内就绪")

    def __exit__(self, *exc):
        proc = getattr(self, "proc", None)
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()


def bootstrap(s, base, username="admin", password="e2e-admin-pw"):
    r = s.post(f"{base}/api/auth/bootstrap", json={"username": username, "password": password})
    assert r.status_code == 201, r.text
    return r.json()["user"]


def login(s, base, username, password):
    r = s.post(f"{base}/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["user"]
