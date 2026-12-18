# 发票盒 Invoice Ledger

本地优先的个人/小团队发票归档与报销追踪系统。「现代纸墨台账 2.0」设计（明暗双主题，零第三方 UI 组件库），FastAPI + SQLite + Vue 3，单机可跑，零外部服务依赖。

## 项目概览

**它解决什么**：把散落在微信/邮箱/相册里的发票收据收进一个统一台账——原件永久存档（SHA-256 内容寻址去重）、字段结构化（机器解析预填 + 左图右表人工核对）、随取随用（URL 联动多维筛选/搜索/导出），并跟踪每张票的报销状态。

**当前状态**：**已上线运行**（云服务器，开放自助注册，数据按账号隔离）；**认证已接入统一身份 [id.wayne-apps.online](https://id.wayne-apps.online)**（授权码 + PKCE，本地密码登录保留为 break-glass）。开发与部署分工见 [obsidian-notes/开发指南.md](obsidian-notes/开发指南.md) 与 [deploy/README.md](deploy/README.md)。

**核心工作流**：拖入或选择 PDF/OFD/图片 → 解析流水线自动预填（二维码 → PDF 文本 → 铁路票模板三级兜底）→ 双栏弹窗内边看原件边核对（机器带出的字段带「自」标记）→ 入库（同公司同号唯一索引拦截，跨公司同号软提醒）。

**三个时间口径**：开票日期 / 账期（人工指定，服务报销周期）/ 上传时间——报销提交月 ≠ 开票月，刻意不合并。

## 文档导航

技术归档在 `obsidian-notes/`，设计规范在 `docs/DESIGN.md`：

| 文档 | 内容 |
|---|---|
| [项目概览](obsidian-notes/项目概览.md) | 定位、快速入口、技术栈与功能边界 |
| [技术架构](obsidian-notes/技术架构.md) | 前后端分层、两步录入、SSO 双轨、数据铁律与 API 速查 |
| [开发指南](obsidian-notes/开发指南.md) | 5 分钟启动、pytest 全量测试、开发/部署分工与待办 |
| [踩坑记录](obsidian-notes/踩坑记录.md) | 真实踩过的硬教训（改代码前先翻） |
| [设计规范](docs/DESIGN.md) | 现代纸墨台账 2.0 双主题色板（WCAG AA）、单行 56px 顶栏、46px 行高与印章红白名单 |
| [部署手册](deploy/README.md) | Docker 单镜像、docker-compose、环境变量、热备份与安全模型 |

## 核心功能

- **两步式录入与真实原件预览**：支持拖拽与多文件队列上传；内置 `FilePreviewer`（图片点击缩放、PDF 内嵌预览 + 新窗口/下载兜底、OFD 诚实提示卡），实现左图右表双栏核对；编辑弹窗支持多附件切换、补充上传挂靠及可折叠「更多票面字段」
- **同号去重与防呆**：同公司同号 409 硬拦、跨公司同号 Toast 软提醒、解析交叉校验警示
- **三时间口径与待核对闭环**：开票日期 / 账期 / 上传时间独立统计；顶栏直达「待核对」，台账支持 URL 双向联动筛选、防抖中文 IME 搜索与一键重置
- **批量操作与报销状态机**：未报销 → 报销中 → 已报销；支持单事务按用户隔离的批量改状态、批量标记已核对、批量移入回收站
- **概览对账单钻取**：顶部指标、报销构成、票种构成与月度三口径均支持点击直达台账对应筛选视图，并展示当前用户附件存储用量
- **导出**：清单 `.xlsx`（纸墨风排版，合计行公式）+ 原件包 `.zip`（人话命名附件，可选 AES 加密），支持按筛选或选中导出
- **配额与安全护栏**：`MAX_UPLOAD_MB` 单文件上限与 `USER_STORAGE_QUOTA_MB` 用户总配额预校验（超限 413 且不落盘不写库）；附件 MIME 仅按存储扩展名推导；全站零原生 `alert/confirm/prompt` 与 `<select>`

## 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | Python 3.10+ · FastAPI · stdlib sqlite3 | WAL 模式，无 ORM，`schema.sql` 统一建表 |
| 解析 | pypdfium2 · OpenCV · numpy · pillow | PDF 渲染/文本抽取、二维码解码（小图自动放大） |
| 前端 | Vue 3 · Vite 6 · vue-router(hash) · lucide-vue-next | 无组件库，模块化 CSS Token（`web/src/styles/`） |
| 存储 | SQLite 单文件 + SHA-256 内容寻址附件目录 | `data/` 整目录即备份单元 |

## 快速开始

### 1. 后端（127.0.0.1:8000）

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn main:app --app-dir . --host 127.0.0.1 --port 8000
```

交互式 API 文档：http://127.0.0.1:8000/docs

### 2. 前端（127.0.0.1:5173，`/api` 自动代理到后端）

```bash
cd web
npm install
npm run dev
```

打开 http://localhost:5173 ，首次会引导「初始化管理员」（本地存量数据自动归入名下），再进「设置」添加公司（报销抬头）即可开始录入。

生产构建：`cd web && npm run build`（产物在 `web/dist/`，生产环境由后端容器一并伺服）。

### 3. 测试（封闭式，不碰 `data/`）

```bash
cd server
.venv/bin/pip install -r requirements-dev.txt   # 仅首次
.venv/bin/python -m pytest -q                   # 单元测试 + 6 组封闭式 E2E
```

## 目录结构

```
├── server/
│   ├── main.py            # FastAPI 入口（会话认证、安全响应头、生产静态伺服）
│   ├── auth.py            # argon2、服务端 session、真实 IP 限速、current_user 依赖
│   ├── sso.py             # 统一身份客户端：state/PKCE、换令牌、/api/me、登出
│   ├── db.py              # sqlite3 连接（WAL）与增量版本迁移
│   ├── schema.sql         # 全部表结构（user_version 由 db.py 管理）
│   ├── storage.py         # 附件内容寻址落盘 files/ab/cd/<sha256>.<ext>
│   ├── backup.py          # 热备份（VACUUM INTO + 附件归档 + 轮转）
│   ├── routers/           # auth / sso / admin / companies / invoices / files / stats / export
│   ├── parsing/           # pipeline / qr / pdf / invoice_text / railway
│   └── tests/             # pytest 套件 + 6 组 e2e_*_check.py 回归入口
├── web/src/
│   ├── styles/            # tokens / base / layout / components / pages / responsive
│   ├── constants.js       # 统一枚举与筛选选项
│   ├── store.js           # 全局响应式状态与去重统计刷新
│   ├── ui.js              # 纸墨风 toast / confirmDialog / passwordDialog
│   ├── pages/             # LedgerPage / OverviewPage / SettingsPage / LoginPage
│   └── components/        # AppSelect / FilePreviewer / EntryModal / EditModal / 全局反馈弹窗
├── deploy/                # Dockerfile / docker-compose / Caddyfile / 部署手册
├── docs/                  # DESIGN.md（现行设计规范）及重构过程文档
├── obsidian-notes/        # 精简 4 篇技术归档
└── data/                  # 运行时数据：invoice.db + files/（gitignore）
```

## API 一览

除认证端点与 `/api/health` 外，所有业务端点均需会话 cookie；数据按 `owner_id` 隔离，越权返回 404。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/auth/status` | 启动探测：当前用户、SSO/本地开关、附件已用空间与配额字节数 |
| GET | `/auth/login` · `/auth/callback` · `/auth/logout` | 统一身份授权码 + PKCE 往返、登出 |
| POST | `/api/auth/bootstrap` · `register` · `login` · `logout` | 本地管理员初始化、自助注册、break-glass 登录与登出 |
| GET/POST | `/api/admin/users` | 用户管理（仅 admin；PATCH/DELETE 同前缀） |
| GET/POST | `/api/companies` | 公司列表（带发票数）/ 建公司（报销抬头） |
| GET | `/api/invoices` | 列表筛选分页（`company_id`/`month`/`period`/`type`/`status`/`substitute`/`needs_review`/`q`/`trashed`/`page`） |
| POST | `/api/invoices` · `PATCH/DELETE /api/invoices/{id}` · `POST /api/invoices/{id}/restore` | 录入（同号 409）、编辑/追加附件、软删/彻底删、恢复 |
| POST | `/api/invoices/batch` | 单事务按 owner 隔离批量操作（`set_status` / `mark_reviewed` / `trash`，上限 500 条） |
| POST | `/api/invoices/parse` | `{file_ids:[...]}` → 逐文件解析返回预填字段（不写库） |
| POST | `/api/files/upload` | multipart 上传（单文件上限 + 用户总配额预校验，超限 413） |
| GET | `/api/files/{id}/download` · `preview` | 下载 / 内联预览（扩展名白名单 MIME） |
| GET | `/api/stats?company_id&month` | 概览聚合：总额/替代票/待核对/状态/类型/三口径/存储用量 |
| GET | `/api/export?format=xlsx\|zip&...` | 导出清单或原件包（支持 `needs_review`、`ids=` 与 `password=` 加密） |

## 路线图

- [x] 核心台账 CRUD、三时间口径、回收站、内容寻址附件存储与三级解析流水线
- [x] 导出纸墨风 `.xlsx` 与可选 AES 加密 `.zip` 原件包
- [x] 多用户会话认证、owner 隔离、真实 IP 限速、统一身份 SSO（授权码 + PKCE）
- [x] 容器化单镜像部署、Caddy 自动 HTTPS、热备份脚本与回收站自动清理
- [x] 现代纸墨台账 2.0 重构：批量操作 API、待核对闭环、上传配额护栏、双栏原件预览、全站无原生弹窗、`pytest` 正式化回归套件
- [ ] 真票实测校验解析管线与 `TYPE_FLAGS`（含 12306 新版铁路电子发票）
- [ ] 注册防滥用（可选邀请码 / 邮箱验证）与隐私说明页
- [ ] 纸墨风对账单 PDF 导出、OFD 结构化解析 / 本地 OCR
- [ ] ~~PWA / 移动 App~~（明确不做：网页三端响应式已满足）

## 安全模型（给部署者的诚实声明）

- **已覆盖**：HTTPS 传输加密、argon2 密码哈希、httpOnly 会话、真实 IP 限速、owner 数据隔离、扩展名白名单 MIME、安全响应头与上传配额护栏。
- **诚实边界**：服务端解析（二维码/文本抽取）必须读取发票明文，因此技术上无法对部署者做到零知识；需要真私密请使用 `deploy/Dockerfile` 自托管独立实例。
