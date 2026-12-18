"""让 `pytest` 一条命令覆盖现有 6 个封闭式 E2E 脚本（它们仍可独立直接运行）。"""
import os
import subprocess
import sys

import pytest

SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = [
    "e2e_phase1_check.py",
    "e2e_auth_check.py",
    "e2e_export_check.py",
    "e2e_misc_check.py",
    "e2e_parse_check.py",
    "e2e_sso_check.py",
]


@pytest.mark.parametrize("script", SCRIPTS)
def test_e2e_script(script):
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    proc = subprocess.run(
        [sys.executable, os.path.join(SERVER_DIR, script)],
        cwd=SERVER_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, (
        f"{script} failed (exit {proc.returncode})\n"
        f"--- stdout ---\n{proc.stdout}\n"
        f"--- stderr ---\n{proc.stderr}"
    )
