import os
import subprocess
import sys
import time

import pytest
import requests

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)


SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV_PY = os.path.join(SERVER_DIR, ".venv", "bin", "python")


class TempServer:
    def __init__(self, port: int, data_dir: str, env: dict | None = None):
        self.port = port
        self.base = f"http://127.0.0.1:{port}"
        self.data_dir = data_dir
        self._extra_env = env or {}
        self.proc: subprocess.Popen | None = None

    def start(self):
        env = {**os.environ, "INVOICE_DATA_DIR": self.data_dir, **self._extra_env}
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
        self.stop()
        raise RuntimeError("pytest 临时服务未能在 30 秒内就绪")

    def stop(self):
        if not self.proc:
            return
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def bootstrap(s: requests.Session, base: str, username="admin", password="e2e-admin-pw"):
    r = s.post(f"{base}/api/auth/bootstrap", json={"username": username, "password": password})
    assert r.status_code == 201, r.text
    return r.json()["user"]


def login(s: requests.Session, base: str, username: str, password: str):
    r = s.post(f"{base}/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["user"]


@pytest.fixture()
def temp_server(tmp_path, request):
    cfg = getattr(request, "param", {}) or {}
    port = int(cfg.get("port", 18100))
    env = cfg.get("env", {})
    srv = TempServer(port=port, data_dir=str(tmp_path), env=env)
    srv.start()
    try:
        yield srv
    finally:
        srv.stop()
