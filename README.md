# 发票盒 Invoice Ledger

本地优先的个人/小团队发票归档与报销追踪系统。纸墨台账设计（老报纸风），FastAPI + SQLite + Vue 3，单机可跑，无外部依赖服务。

## 项目概览

**它解决什么**：把散落在微信/邮箱/相册里的发票收据收进一个本地台账——原件永久存档（内容寻址去重）、字段结构化（机器解析预填 + 人工确认）、随取随用（多维筛选/搜索/导出），并跟踪每张票的报销状态。

**当前状态**：**已上线运行**——部署在云服务器，**开放自助注册**（登录页随时注册，数据按账号隔离）；多用户、容器化、热备份均已实测。**认证已接入统一身份 [id.wayne-apps.online](https://id.wayne-apps.online)**（2026-12-01，门户通行证；本地密码登录降级为 break-glass）。**开发与部署分工见 [obsidian-notes/09-职责分工与上线流程.md](obsidian-notes/09-职责分工与上线流程.md)**：本仓库只负责代码与设计，线上 `git pull` 与 Caddy 配置由部署侧执行。安全模型与「不做零知识加密」的诚实声明见 [obsidian-notes/05-部署运维.md](obsidian-notes/05-部署运维.md)。

**核心工作流**：拖入 PDF/OFD/图片 → 解析流水线自动预填（二维码 → PDF 文本 → 铁路票模板三级兜底）→ 确认表单过目（机器带出的字段带「自」标记）→ 入库（同号发票被唯一索引拦下，防重复报销）。

**三个时间口径**是本系统的灵魂设计：开票日期 / 账期（人工指定，服务报销周期）/ 上传时间——报销提交月 ≠ 开票月，刻意不合并。

**上手**：`cd server && .venv/bin/uvicorn main:app --port 8000` + `cd web && npm run dev` → http://localhost:5173 ，先到「设置」建公司，再录入发票。线上站点直接在登录页注册即可使用（`ALLOW_REGISTRATION=0` 可关闭注册，改用 admin 开户）。

## 文档导航

深度文档在 `obsidian-notes/`（Obsidian 约定，接手者从这里读起）：

| 文档 | 内容 |
|---|---|
| [00-项目概览](obsidian-notes/00-项目概览.md) | 定位、快速入口、设计理念、部署两故事 |
| [01-技术架构](obsidian-notes/01-技术架构.md) | 组件图、两步式录入、连接管理、内容寻址 |
| [02-数据设计](obsidian-notes/02-数据设计.md) | 表结构、**唯一索引 NULL 陷阱**、迁移策略 |
| [03-API设计](obsidian-notes/03-API设计.md) | 端点、查询参数、错误约定、stats 形状 |
| [04-核心算法](obsidian-notes/04-核心算法.md) | 解析流水线：二维码/正则/铁路票，验证状态 |
| [05-部署运维](obsidian-notes/05-部署运维.md) | 运行/备份/云部署/安全模型 |
| [06-开发指南](obsidian-notes/06-开发指南.md) | 环境测试、代码约定、**设计纪律**、改动配方、待办 |
| [07-踩坑记录](obsidian-notes/07-踩坑记录.md) | 现象→原因→解法→教训（改代码前先翻） |
| [08-变更日志](obsidian-notes/08-变更日志.md) | 按时间倒序的全部变更 |
| [09-职责分工与上线流程](obsidian-notes/09-职责分工与上线流程.md) | **开发侧 / 部署侧职责边界、交接模板、现网红线** |

## 功能

- **两步式录入**：拖入 PDF/OFD/图片 → 自动解析预填（二维码优先、PDF 文本层兜底、12306 客票模板）→ 人工过目确认 → 入库。解析失败的文件退化成手动填表，绝不阻塞
- **同号去重**：同公司下同号发票不允许重复在册（数据库唯一索引兜底，防重复报销）
- **三时间口径**：开票日期 / 账期（人工指定）/ 上传时间——报销周期与开票月份经常错位，刻意不合并
- **报销状态机**：未报销 → 报销中 → 已报销，支持批量改状态
- **替代票与待核对**：收据/行程单等替代票单独标记；机器解析结果一律 `待核对`，人工核对后取消
- **按月归档 / 全部列表**两种台账视图，月抽屉可折叠
- **回收站**：软删除，可恢复、可彻底删除
- **导出**：清单 xlsx（纸墨风排版，合计行公式）+ 原件包 zip（清单 + `日期_销售方_金额_号码` 人话命名的附件，**可选 AES 加密**），按当前筛选或按选中导出——报销提交一包走
- **防呆**：同公司同号硬拦（409）、跨公司同号软提醒、解析交叉校验（金额勾稽/号码位数/二维码与票面矛盾时红字警示）
- **概览对账单**：月度三口径统计、报销进度、类型构成
- **多公司**：报销抬头（公司）维度隔离，顶栏切换
- 明暗双主题（纸白/夜账）

## 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | Python 3.10+ · FastAPI · stdlib sqlite3 | WAL 模式，无 ORM，schema 一张文件 |
| 解析 | pypdfium2 · OpenCV · numpy | PDF 渲染+文本、二维码解码（小图自动放大） |
| 前端 | Vue 3 · Vite · vue-router · lucide-vue-next | 无组件库，设计 token 手写 |
| 存储 | SQLite 单文件 + 内容寻址附件目录 | `data/` 整个目录即备份单元 |

## 快速开始

### 1. 后端（127.0.0.1:8000）

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
```

交互式 API 文档：http://127.0.0.1:8000/docs

### 2. 前端（127.0.0.1:5173，/api 代理到后端）

```bash
cd web
npm install
npm run dev
```

打开 http://localhost:5173 ，首次会引导「初始化管理员」（本地已有数据自动归入名下），再进「设置」添加公司（报销抬头），回「发票」录入。要给朋友开账号：设置页（admin）→ 用户管理。

生产构建：`npm run build`，产物在 `web/dist/`，由反向代理同时伺服静态文件与 `/api`。

## 目录结构

```
├── server/
│   ├── main.py            # FastAPI 入口（会话认证、安全响应头、生产静态伺服）
│   ├── auth.py            # argon2、服务端 session、登录限速、current_user 依赖
│   ├── sso.py             # 统一身份客户端：state/PKCE、换令牌、/api/me、登出
│   ├── db.py              # sqlite3 连接（WAL）与版本迁移
│   ├── schema.sql         # 全部表结构（user_version 由 db.py 管理）
│   ├── storage.py         # 附件内容寻址落盘 files/ab/cd/<sha256>.<ext>
│   ├── backup.py          # 热备份（VACUUM INTO + 附件归档 + 轮转）
│   ├── e2e_*_check.py     # 认证/解析/导出/杂项端到端自检
│   ├── routers/
│   │   ├── auth.py        # 初始化管理员 / 登录 / 登出 / 改密（break-glass）
│   │   ├── sso.py         # /auth/login、/auth/callback、/auth/logout + 错误页
│   │   ├── admin.py       # 用户管理（仅 admin）
│   │   ├── companies.py   # 公司 CRUD
│   │   ├── invoices.py    # 录入/筛选分页/搜索/PATCH/回收站/parse
│   │   ├── files.py       # 上传/下载/预览
│   │   ├── stats.py       # 概览聚合
│   │   └── export.py      # xlsx 清单 / zip 原件包（可选 AES）
│   └── parsing/
│       ├── pipeline.py    # 嗅探分发：二维码 → 文本 → 铁路票
│       ├── qr.py          # 二维码解码 + 数电票逗号串字段提取
│       ├── pdf.py         # pypdfium2 文本层 + 首页渲染
│       ├── invoice_text.py# 数电票/增值税票正则
│       └── railway.py     # 12306 客票（含自动行程备注）
├── web/                   # Vue 3 前端（报纸风台账）
├── deploy/                # Dockerfile / docker-compose / Caddyfile / 部署手册
├── data/                  # 运行时数据：invoice.db + files/（gitignore）
└── mockups/               # 设计静态稿（纸墨台账）
```

## API 一览

除认证端点与 `/api/health` 外，所有业务端点都要携带会话 cookie；数据按 owner 隔离，越权返回 404。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/auth/status` | 启动探测：当前用户 / 是否需要初始化管理员 / SSO 与本地登录开关 |
| GET | `/auth/login` · `/auth/callback` · `/auth/logout` | 统一身份授权码 + PKCE 往返、登出（根路径，非 /api） |
| POST | `/api/auth/bootstrap` | 初始化首个管理员（仅当无用户时，认领存量数据） |
| POST | `/api/auth/register` | 自助注册（默认开放；只建普通用户；`ALLOW_REGISTRATION=0` 可关） |
| POST | `/api/auth/login` | 登录（httpOnly cookie；5 错锁 5 分钟） |
| POST | `/api/auth/logout` | 登出并清会话 |
| GET/POST | `/api/admin/users` | 用户管理（仅 admin；PATCH/DELETE 同前缀） |
| GET/POST | `/api/companies` | 公司列表（带发票数）/ 建公司（报销抬头） |
| GET | `/api/invoices?month&period&type&status&substitute&q&trashed&page` | 列表：筛选+搜索+分页；`q` 支持金额精确命中 |
| POST | `/api/invoices` | 录入（可带 `file_ids` 挂附件）；同号 409 并返回已存在 id |
| PATCH | `/api/invoices/{id}` | 行内编辑 / 追加附件 / 改状态 |
| DELETE | `/api/invoices/{id}?purge` | 软删除进回收站；`purge=true` 彻底删除 |
| POST | `/api/invoices/{id}/restore` | 从回收站恢复 |
| POST | `/api/invoices/parse` | `{file_ids:[...]}` → 逐文件解析返回预填字段（不写库） |
| POST | `/api/files/upload` | multipart 多文件上传，内容寻址去重 |
| GET | `/api/files/{id}/download·preview` | 下载 / 内联预览 |
| GET | `/api/stats?company_id&month` | 概览：总额/替代票/待核对/状态/类型/本月三口径 |
| GET | `/api/export?format=xlsx\|zip&…筛选` | 导出清单/原件包；`ids=` 按选中导出，`password=` 加密 zip |

## 数据与备份

- **备份单元就是 `data/` 目录**：`invoice.db` + `files/`
- 热备份（不停服）：

  ```bash
  sqlite3 data/invoice.db "VACUUM INTO 'backup/db-$(date +%F).sqlite'"
  rsync -a data/files/ backup/files/
  ```

- 附件按内容哈希存储：同一文件无论传多少次磁盘只占一份
- 发票含个人信息与税号，**备份上云前先加密**（restic / 加密 zip）

## 设计说明

- **解析的诚实边界**：票种旗标映射与 PDF 渲染找码基于常见样本实现，未见真实票据验证前一律 `待核对`，字段矛盾时红字警示（勾稽/号码位数/二维码与票面冲突）；不做发票联网验真（无面向个人的官方 API）；附件响应 MIME 从存储扩展名推导，不信任上传声明（防伪造内联渲染）
- **账期独立于开票月**是刻意的：报销提交月 ≠ 开票月
- 前端无组件库：设计 token（`web/src/app.css`）驱动明暗两套主题

## 路线图

- [x] 里程碑 1–2：schema、CRUD、筛选、回收站、附件哈希存储
- [x] 里程碑 3：解析流水线（二维码/文本/铁路票）
- [x] 前端：报纸风台账 + 录入弹窗 + 概览 + 设置
- [x] 里程碑 4：导出 xlsx + 原件 zip
- [x] 里程碑 5：多用户——argon2 会话认证、owner 数据隔离、登录限速、初始化管理员（认领存量数据）、admin 用户管理
- [x] 里程碑 6：容器化与部署——单镜像（含前端静态伺服）、docker-compose + Caddy 自动 HTTPS、热备份脚本（快照+轮转）、回收站 30 天自动清除；**容器冒烟实测通过**，部署手册见 [deploy/README.md](deploy/README.md)
- [x] 统一身份 SSO（id.wayne-apps.online，授权码 + PKCE + 审计，2026-12-01）
- [x] 真实 IP 限速（注册与登录锁定，2026-12-01）
- [ ] 注册防滥用（邀请码/邮箱验证）与附件配额
- [ ] ~~PWA / 移动 App~~（2026-12-01 决定不做：门户内小功能，网页访问即可）
- [ ] 真票验证解析管线（上线前置条件）
- [ ] 报纸风对账单 PDF 导出
- [ ] 解析增强：OFD 结构化、macOS Vision 本地 OCR（拍照件）
- [ ] pytest 正式化（当前为封闭式 E2E 脚本）

## 部署与安全模型（上线给他人用之前必读）

**威胁模型分层**：

| 要防什么 | 手段 | 状态 |
|---|---|---|
| 传输窃听 | Caddy 自动 HTTPS | ✅ 已实现（`deploy/`） |
| 磁盘被偷 | 静态加密（LUKS/SQLCipher） | 可选 |
| 部署者偷看 | 技术上无法完全防止（解析流水线需读明文） | 见下 |

**诚实声明**：服务端解析（二维码/文本抽取）必须读取发票明文，因此无法对部署者做到零知识。需要真私密的用户应自行部署独立实例（Docker 镜像，数据物理隔离）。产品层面将做到：admin 无任何查看他人数据的入口，所有查询强制按会话用户过滤。
