"""热备份（不停服）：SQLite VACUUM INTO 快照 + 附件目录 → 单个 tar.gz，自动轮转。

用法：
    .venv/bin/python backup.py                 # 备到 data/backups/，保留最近 14 份
    .venv/bin/python backup.py --keep 30
    .venv/bin/python backup.py --out /mnt/nas/fapiao

产物形如 backup-20261118-030000.tar.gz，内含 invoice.db 与 files/ 全量。
要上云：先加密再传（示例见 obsidian-notes/05-部署运维.md）：
    restic backup data/backups/    # 或
    openssl enc -aes-256-cbc -pbkdf2 -in backup-xxx.tar.gz -out backup-xxx.tar.gz.enc
"""
import argparse
import sqlite3
import tarfile
from datetime import datetime
from pathlib import Path

from db import DATA_DIR, DB_PATH, FILES_DIR


def make_backup(out_dir: Path, keep: int = 14) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tmp_sqlite = out_dir / f".snapshot-{stamp}.sqlite"

    # VACUUM INTO 产出独立一致的快照，WAL 下也不需要停写
    conn = sqlite3.connect(DB_PATH)
    try:
        target = str(tmp_sqlite).replace("'", "''")
        conn.execute(f"VACUUM INTO '{target}'")
    finally:
        conn.close()

    archive = out_dir / f"backup-{stamp}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(tmp_sqlite, arcname="invoice.db")
        if FILES_DIR.exists():
            tar.add(FILES_DIR, arcname="files")
    tmp_sqlite.unlink()

    _rotate(out_dir, keep)
    return archive


def _rotate(out_dir: Path, keep: int) -> None:
    backups = sorted(out_dir.glob("backup-*.tar.gz"))
    for old in backups[:-keep] if keep > 0 else []:
        old.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="发票盒热备份")
    parser.add_argument("--out", type=Path, default=DATA_DIR / "backups", help="备份输出目录")
    parser.add_argument("--keep", type=int, default=14, help="保留最近 N 份（0 = 不轮转）")
    args = parser.parse_args()
    path = make_backup(args.out, args.keep)
    size = path.stat().st_size
    print(f"备份完成：{path}（{size / 1024:.1f} KB）")
