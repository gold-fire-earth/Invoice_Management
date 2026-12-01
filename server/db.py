"""SQLite 连接、初始化与版本迁移。

单人/小团队：stdlib sqlite3 足矣，WAL 模式，每请求一个连接。
数据目录默认在项目根 data/（invoice.db + files/，整目录即备份单元），
可用环境变量 INVOICE_DATA_DIR 覆盖（容器部署与 E2E 测试用）。
"""
import os
import sqlite3
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent
ROOT = SERVER_DIR.parent
DATA_DIR = Path(os.environ.get("INVOICE_DATA_DIR") or ROOT / "data")
FILES_DIR = DATA_DIR / "files"
DB_PATH = DATA_DIR / "invoice.db"

SCHEMA_VERSION = 3

# v3：user 表新增的身份映射列（schema.sql 里的唯一索引依赖它们先存在）
SSO_USER_COLUMNS = (
    ("external_id", "TEXT"),
    ("display_name", "TEXT"),
    ("resident_no", "INTEGER"),
    ("tier", "INTEGER DEFAULT 1"),
)


def connect() -> sqlite3.Connection:
    # check_same_thread=False：async 端点（事件循环）与同步依赖（线程池）
    # 可能不在同一线程；每请求独占一条连接，不存在同一连接的并发使用。
    conn = sqlite3.connect(DB_PATH, timeout=5, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        # 老库的 user 表缺列时先补，否则下面 schema.sql 里的 idx_user_external 会建不出来
        _ensure_columns(conn)
        with conn:
            conn.executescript((SERVER_DIR / "schema.sql").read_text(encoding="utf-8"))
        _migrate(conn)
    finally:
        conn.close()


def _ensure_columns(conn: sqlite3.Connection) -> None:
    """幂等补列（v2 → v3）：user 身份映射字段。新库由 schema.sql 直接建好。"""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(user)")]
    if not cols:
        return
    with conn:
        for name, ddl in SSO_USER_COLUMNS:
            if name not in cols:
                conn.execute(f"ALTER TABLE user ADD COLUMN {name} {ddl}")


def _migrate(conn: sqlite3.Connection) -> None:
    """增量迁移。v1 → v2：company/invoice_file 加 owner_id，公司名唯一改按用户；
    v2 → v3：user 身份映射列（已在 _ensure_columns 补齐）+ 唯一索引 + 审计表。

    PRAGMA user_version 不能在事务内设置，因此放事务外；
    表重建期间关外键（DROP company 时 invoice 还引用着它）。
    """
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version >= SCHEMA_VERSION:
        return
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        with conn:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(company)")]
            if cols and "owner_id" not in cols:
                # v1 库：company 的 UNIQUE(name) 是全局的，多用户下两人不能同名公司——
                # 重建为 UNIQUE(owner_id, name)，行数据原样搬运
                conn.execute("""
                    CREATE TABLE company_v2 (
                        id         INTEGER PRIMARY KEY,
                        name       TEXT NOT NULL,
                        tax_id     TEXT,
                        owner_id   INTEGER REFERENCES user(id),
                        created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                        UNIQUE(owner_id, name)
                    )""")
                conn.execute("""
                    INSERT INTO company_v2 (id, name, tax_id, owner_id, created_at)
                    SELECT id, name, tax_id, NULL, created_at FROM company""")
                conn.execute("DROP TABLE company")
                conn.execute("ALTER TABLE company_v2 RENAME TO company")
            fcols = [r[1] for r in conn.execute("PRAGMA table_info(invoice_file)")]
            if fcols and "owner_id" not in fcols:
                conn.execute("ALTER TABLE invoice_file ADD COLUMN owner_id INTEGER REFERENCES user(id)")
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def get_db():
    """FastAPI 生成器依赖：请求开始拿连接，结束关闭。"""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


TRASH_RETENTION_DAYS = 30
ORPHAN_FILE_DAYS = 7  # 待归属附件（invoice_id IS NULL）超过这个天数就回收


def sweep_orphan_files() -> int:
    """附件 GC：清掉超期未挂靠的孤儿行；磁盘文件没有其他行引用时一并删除。

    内容寻址存储意味着同一 sha 可能被多行引用（同文件挂多票），
    删盘前必须确认没有幸存行指着它。
    """
    conn = connect()
    try:
        with conn:
            rows = conn.execute(
                "SELECT id, storage_path FROM invoice_file"
                " WHERE invoice_id IS NULL"
                " AND created_at < datetime('now', 'localtime', ?)",
                (f"-{ORPHAN_FILE_DAYS} days",)).fetchall()
            if not rows:
                return 0
            marks = ",".join("?" * len(rows))
            conn.execute(f"DELETE FROM invoice_file WHERE id IN ({marks})",
                         [r["id"] for r in rows])
        removed = 0
        for rel in {r["storage_path"] for r in rows}:
            still = conn.execute("SELECT 1 FROM invoice_file WHERE storage_path = ? LIMIT 1",
                                 (rel,)).fetchone()
            if not still:
                path = FILES_DIR / rel
                if path.exists():
                    path.unlink()
                    removed += 1
        return len(rows)
    finally:
        conn.close()


def sweep_trashed() -> int:
    """回收站到期清扫（UI 承诺的「30 天自动清除」）：启动与登录时顺带跑。

    deleted_at 是 localtime 记的，比较也要用 localtime，别拿 UTC 比。
    返回本次清除的张数。
    """
    conn = connect()
    try:
        with conn:
            rows = conn.execute(
                "SELECT id FROM invoice WHERE deleted_at IS NOT NULL"
                " AND deleted_at < datetime('now', 'localtime', ?)",
                (f"-{TRASH_RETENTION_DAYS} days",)).fetchall()
            ids = [r["id"] for r in rows]
            if ids:
                marks = ",".join("?" * len(ids))
                conn.execute(f"UPDATE invoice_file SET invoice_id = NULL"
                             f" WHERE invoice_id IN ({marks})", ids)
                conn.execute(f"DELETE FROM invoice WHERE id IN ({marks})", ids)
        return len(ids)
    finally:
        conn.close()
