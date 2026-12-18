# AGENTS.md

给下一个接手本项目的 agent（或未来的我）。**先读 `obsidian-notes/项目概览.md` 与 `技术架构.md`、`开发指南.md`，改代码前翻一遍 `踩坑记录.md`**；前端视觉与组件规范见 `docs/DESIGN.md`。

## 一句话

发票盒：发票归档与报销追踪，FastAPI + SQLite + Vue 3（现代纸墨台账 2.0，无组件库）。**已上线运行**，认证已切统一身份 `id.wayne-apps.online`（授权码 + PKCE，本地登录仅作 break-glass），多用户隔离、配额护栏、三端响应式与容器化均已完成。

## 跑起来与测试

```bash
cd server && .venv/bin/uvicorn main:app --app-dir . --host 127.0.0.1 --port 8000
cd web && npm run dev          # :5173，/api 自动代理
# 前端构建（本机默认 node 异常时用 node@22）
cd web && PATH="/opt/homebrew/opt/node@22/bin:$PATH" npm run build
```

后端测试（封闭式，不碰 `data/`）：

```bash
cd server && .venv/bin/python -m pytest -q
```

## 环境与职责

- **本仓库 = 开发侧**：改功能/设计/文档、跑 `pytest -q` 与 `npm run build`、push。**不登录生产服务器运维**。
- **云服务器 agent = 部署侧**：只做备份 + `git pull --ff-only` + 重建重启 + 健康检查；不改源码、不改库。
- 线上已有真实用户数据 → **schema 只做前向兼容迁移**；禁止 `git clean` / `rm -rf data`。

## 硬约束（别踩）

1. **前端零组件库、零原生 `<select>`、零原生 `alert/confirm/prompt`**——样式模块化在 `web/src/styles/`，下拉一律用 `AppSelect`，通知/确认/改密一律用 `web/src/ui.js`；印章红严格遵守 `docs/DESIGN.md` 白名单。
2. **唯一索引 `COALESCE(invoice_code,'')`** 是数电票去重的命门，动 schema 前先看 `技术架构.md`。
3. **`schema.sql` 里不写 `PRAGMA user_version`**——版本由 `db.py` 管理，写了会跳过增量迁移。
4. **新业务端点必须过 `Depends(current_user)` 并按 owner 过滤**；越权返回 404 不返回 403。
5. 新布尔字段必须登记 `invoices.py::BOOL_FIELDS`，否则前端拿到 `1/0`。
6. 解析结果一律 `needs_review=true`；票种旗标映射待真票验证。
7. E2E 用 `e2e_common.py::TempServer` 起临时服务跑（不碰真实 `data/`）。
8. **附件响应 MIME 只能从存储扩展名推导**（`storage.mime_of`），绝不使用上传者声明的 content_type。
9. **自助注册只创建 `role=user`**，不碰存量数据；首个管理员只走 `/auth/bootstrap`。
10. **移动端样式统一维护在 `web/src/styles/responsive.css`**，确保 1440 / 1024 / 390 三端不溢出。
11. **`ID_CLIENT_SECRET` 只进服务端**；SSO 契约（state、PKCE S256、code 一次性、`redirect_uri` 精确匹配）不可放宽。
12. **本地登录是 break-glass，不能删**：SSO 开启且 `ALLOW_LOCAL_LOGIN=0` 时本地接口一律 403；`ID_BASE` 留空时行为与本地模式完全一致。
13. **每装一个生产 pip 包，当场更新 `server/requirements.txt`**（测试依赖放 `requirements-dev.txt`）。
