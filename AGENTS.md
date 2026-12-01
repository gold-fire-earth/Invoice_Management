# AGENTS.md

给下一个接手本项目的 agent（或未来的我）。**先读 [obsidian-notes/00-项目概览.md](obsidian-notes/00-项目概览.md)，再按需要读 01-08**；踩过的坑都记在 07，改代码前先翻一遍。

## 一句话

发票盒：发票归档与报销追踪，FastAPI + SQLite + Vue 3（报纸风台账，无组件库）。**多用户已就绪**（会话认证 + owner 隔离 + 登录页自助注册），**移动端响应式已做**（≤720px），**容器化与云部署已完成**（`deploy/`，2026-11-18）。

## 跑起来

```bash
cd server && .venv/bin/uvicorn main:app --app-dir . --host 127.0.0.1 --port 8000
cd web && npm run dev          # :5173，/api 自动代理
```

首次打开 http://localhost:5173 会引导「初始化管理员」，本地存量数据自动归入其名下。改后端代码需手动重启（没开 --reload）。数据在 `data/`（可用 `INVOICE_DATA_DIR` 覆盖），整目录=备份单元。

## 硬约束（别踩）

1. **前端不引组件库**——设计靠 `web/src/app.css` 的 token；印章红只用于约定位置（06 有清单），别滥用强调色；**别用原生 `<select>`**（option 弹层是系统控件管不到），一律用 `AppSelect` 组件
2. **唯一索引 `COALESCE(invoice_code,'')`** 是数电票去重的命门，动 schema 前读 02
3. **schema.sql 里不写 `PRAGMA user_version`**——版本由 `db.py` 管理，写了会跳过增量迁移（02 有完整说明）
4. **新业务端点必须过 `Depends(current_user)` 并按 owner 过滤**；越权返回 404 不返回 403
5. 新布尔字段必须登记 `invoices.py::BOOL_FIELDS`，否则前端拿到 1/0
6. 解析结果一律 `needs_review=true`；票种旗标映射未经真票验证——**上线前必须真票实测**（04 末尾）
7. E2E 用 `e2e_common.py::TempServer` 起临时服务跑（封闭式，不碰真实数据），别用长 shell 管道（07 #7）
8. **附件响应 MIME 只能从存储扩展名推导**（`storage.mime_of`），绝不使用上传者声明的 content_type——防存储型 XSS（05 安全表）
9. **自助注册只创建 `role=user`**，不碰存量数据；首个管理员仍只走 `/auth/bootstrap`。`ALLOW_REGISTRATION=0` 可关
10. **窄屏改动只在 `app.css` 末尾的 `@media (max-width:720px)` 里做**；新增表格/工具栏沿用 `.cell-*`/`.toolbar`/`.sheet.scroll` class，别让 11 列表格在手机上撑破页面

## 下一步（按优先级）

真票验证解析（上线前置）→ PWA（manifest/service worker/相机直传）→ 对账单 PDF → OFD/OCR。多用户+自助注册、移动端响应式、导出、容器化均已完成（2026-11-20），部署手册在 [deploy/README.md](deploy/README.md)。完整待办在 06 末尾。

**每装一个 pip 包，当场更新 requirements.txt**（踩过：argon2 漏写导致镜像启动即崩，07 #9）。
