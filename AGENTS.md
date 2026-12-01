# AGENTS.md

给下一个接手本项目的 agent（或未来的我）。**先读 [obsidian-notes/00-项目概览.md](obsidian-notes/00-项目概览.md)，再按需要读 01-09**；踩过的坑都记在 07，改代码前先翻一遍。

## 一句话

发票盒：发票归档与报销追踪，FastAPI + SQLite + Vue 3（报纸风台账，无组件库）。**已上线运行**（云服务器，2026-12-01），**认证已切统一身份 `id.wayne-apps.online`**（授权码 + PKCE，本地登录仅作 break-glass），多用户（会话认证 + owner 隔离）、移动端响应式（≤720px）、容器化与云部署均已完成。

## 跑起来

```bash
cd server && .venv/bin/uvicorn main:app --app-dir . --host 127.0.0.1 --port 8000
cd web && npm run dev          # :5173，/api 自动代理
```

首次打开 http://localhost:5173 会引导「初始化管理员」，本地存量数据自动归入其名下。改后端代码需手动重启（没开 --reload）。数据在 `data/`（可用 `INVOICE_DATA_DIR` 覆盖），整目录=备份单元。

## 环境与职责（2026-12-01，先读 09）

- **本仓库 = 开发侧**：改功能/设计/文档、跑 E2E、push。**不登录生产服务器做运维**。
- **云服务器 agent = 部署侧**：只做 `git pull` + Caddy/网关配置 + 重建重启 + 健康检查；不改源码、不改库。
- 线上已有真实用户数据 → **schema 只做前向兼容迁移**；部署前备份；禁止 `git clean` / `rm data`。
- 完整职责、交接模板、现网红线见 [obsidian-notes/09-职责分工与上线流程.md](obsidian-notes/09-职责分工与上线流程.md)。

## 硬约束（别踩）

1. **前端不引组件库**——设计靠 `web/src/app.css` 的 token；印章红只用于约定位置（06 有清单），别滥用强调色；**别用原生 `<select>`**（option 弹层是系统控件管不到），一律用 `AppSelect` 组件
2. **唯一索引 `COALESCE(invoice_code,'')`** 是数电票去重的命门，动 schema 前读 02
3. **schema.sql 里不写 `PRAGMA user_version`**——版本由 `db.py` 管理，写了会跳过增量迁移（02 有完整说明）
4. **新业务端点必须过 `Depends(current_user)` 并按 owner 过滤**；越权返回 404 不返回 403
5. 新布尔字段必须登记 `invoices.py::BOOL_FIELDS`，否则前端拿到 1/0
6. 解析结果一律 `needs_review=true`；票种旗标映射未经真票验证——**上线前必须真票实测**（04 末尾）
7. E2E 用 `e2e_common.py::TempServer` 起临时服务跑（封闭式，不碰真实数据），别用长 shell 管道（07 #7）
8. **附件响应 MIME 只能从存储扩展名推导**（`storage.mime_of`），绝不使用上传者声明的 content_type——防存储型 XSS（05 安全表）
9. **自助注册默认开放（线上也是），但只创建 `role=user`**，绝不可注册出 admin、不碰存量数据；首个管理员仍只走 `/auth/bootstrap`。`ALLOW_REGISTRATION=0` 可关
10. **窄屏改动只在 `app.css` 末尾的 `@media (max-width:720px)` 里做**；新增表格/工具栏沿用 `.cell-*`/`.toolbar`/`.sheet.scroll` class，别让 11 列表格在手机上撑破页面
11. **`ID_CLIENT_SECRET` 只进服务端**（不进前端 bundle、不进日志）；SSO 契约不许放宽：state 校验、PKCE S256、code 一次性、`redirect_uri` 精确匹配，缺一不可
12. **本地登录是 break-glass，不能删**：SSO 开启且 `ALLOW_LOCAL_LOGIN=0` 时本地 login/register/bootstrap 一律 403；**`ID_BASE` 为空时行为必须与本地模式完全一致**

## 下一步（按优先级）

注册防滥用（邀请码/邮箱验证）与附件配额 → 真票验证解析 → 对账单 PDF → OFD/OCR。多用户+自助注册、统一身份 SSO（2026-12-01）、真实 IP 限速、移动端响应式、导出、容器化均已完成，部署手册在 [deploy/README.md](deploy/README.md)。完整待办在 06 末尾。**PWA / App 明确不做**（2026-12-01：门户内小功能，网页访问即可）。

**每装一个 pip 包，当场更新 requirements.txt**（踩过：argon2 漏写导致镜像启动即崩，07 #9）。
