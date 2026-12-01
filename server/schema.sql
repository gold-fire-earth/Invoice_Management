-- 发票盒 · 数据库结构 v3（统一身份 SSO）
-- 版本号由 db.py 统一管理（PRAGMA user_version 不能在事务内设置）；
-- 建表全部 IF NOT EXISTS 幂等；老库新增列由 db.py::_ensure_columns 先补齐
-- （本文件的索引依赖这些列），其余增量迁移在 db.py::_migrate 里做。

CREATE TABLE IF NOT EXISTS user (
  id            INTEGER PRIMARY KEY,
  username      TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL DEFAULT '',  -- SSO 用户为空串，本地 break-glass 用户用 argon2
  role          TEXT NOT NULL DEFAULT 'user',     -- admin / user
  disabled      INTEGER NOT NULL DEFAULT 0,
  -- v3：统一身份映射与缓存字段（resident_no/tier 每次登录刷新，不用于判权）
  external_id   TEXT,
  display_name  TEXT,
  resident_no   INTEGER,
  tier          INTEGER DEFAULT 1,
  created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_user_external ON user(external_id);

CREATE TABLE IF NOT EXISTS session (
  token      TEXT PRIMARY KEY,
  user_id    INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_session_user ON session(user_id);
CREATE INDEX IF NOT EXISTS ix_session_expires ON session(expires_at);

-- 认证审计：登录/登出/SSO 回调都留痕。sub 记在 external_id，IP/UA/结果必填。
CREATE TABLE IF NOT EXISTS auth_event (
  id          INTEGER PRIMARY KEY,
  user_id     INTEGER REFERENCES user(id) ON DELETE SET NULL,
  external_id TEXT,
  event       TEXT NOT NULL,
  ip          TEXT,
  user_agent  TEXT,
  success     INTEGER NOT NULL DEFAULT 1,
  detail      TEXT,
  created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS ix_auth_event_created ON auth_event(created_at);

CREATE TABLE IF NOT EXISTS company (
  id         INTEGER PRIMARY KEY,
  name       TEXT NOT NULL,
  tax_id     TEXT,                              -- 纳税人识别号（报销抬头要用）
  owner_id   INTEGER REFERENCES user(id),       -- v2：归属用户
  created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
  UNIQUE(owner_id, name)                       -- v2：公司名按用户隔离唯一
);

CREATE TABLE IF NOT EXISTS invoice (
  id             INTEGER PRIMARY KEY,
  company_id     INTEGER NOT NULL REFERENCES company(id),
  invoice_number TEXT,                          -- 数电票 20 位；老式发票另有代码
  invoice_code   TEXT,                          -- 发票代码（数电票为空）
  type           TEXT NOT NULL DEFAULT '普票',   -- 普票/专票/铁路电子客票/航空行程单/其他
  seller_name    TEXT,
  buyer_name     TEXT,
  amount_excl_tax REAL,                         -- 不含税金额
  tax_amount       REAL,                        -- 税额（专票报销用）
  total_amount     REAL NOT NULL,               -- 价税合计（主展示口径）
  issue_date     TEXT,                         -- 开票日期 YYYY-MM-DD
  billing_period TEXT,                         -- 账期 YYYY-MM，人工指定，可与开票月不同
  is_substitute  INTEGER NOT NULL DEFAULT 0,    -- 替代票
  reimbursement_status TEXT NOT NULL DEFAULT '未报销',  -- 未报销/报销中/已报销
  needs_review   INTEGER NOT NULL DEFAULT 0,    -- 待核对（票面是否人工核对过）
  notes          TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),  -- 上传时间（第三口径）
  updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
  deleted_at TEXT                              -- 软删除 → 回收站
);

-- 同公司下同号发票不允许重复在册。
-- 注意：SQLite 唯一索引里 NULL 互不相等，数电票没有发票代码（NULL），
-- 所以用 COALESCE 把缺失代码归一成空串，否则查不出重复。
CREATE UNIQUE INDEX IF NOT EXISTS ux_invoice_dedup
  ON invoice(company_id, COALESCE(invoice_code, ''), invoice_number)
  WHERE deleted_at IS NULL AND invoice_number IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_invoice_period
  ON invoice(company_id, billing_period) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS ix_invoice_issue_date
  ON invoice(issue_date) WHERE deleted_at IS NULL;

-- 附件：先上传（invoice_id 为空，处于"待归属"状态），录入发票时再挂靠。
-- storage_path 是相对 data/files/ 的内容寻址路径；同内容只落一份盘。
-- owner_id（v2）：待归属附件的属主，挂靠与访问都按它校验。
CREATE TABLE IF NOT EXISTS invoice_file (
  id          INTEGER PRIMARY KEY,
  invoice_id  INTEGER REFERENCES invoice(id) ON DELETE SET NULL,
  sha256      TEXT NOT NULL,
  storage_path TEXT NOT NULL,
  original_name TEXT NOT NULL,
  mime        TEXT,
  size        INTEGER NOT NULL,
  owner_id    INTEGER REFERENCES user(id),
  created_at  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS ix_file_sha ON invoice_file(sha256);
CREATE INDEX IF NOT EXISTS ix_file_invoice ON invoice_file(invoice_id);

-- 更新时自动刷新 updated_at
CREATE TRIGGER IF NOT EXISTS trg_invoice_updated
AFTER UPDATE ON invoice
BEGIN
  UPDATE invoice SET updated_at = datetime('now', 'localtime') WHERE id = NEW.id;
END;
