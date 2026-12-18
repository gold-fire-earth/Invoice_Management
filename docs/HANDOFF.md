# 发票盒（Invoice Ledger）重构交接日志 · HANDOFF

> 用途：记录每次施工迭代的真实改动、验证结果、已知坑点与下一步交接对象，确保 `[大肥鱼]` 与 `[Codex]` 之间无缝接力、不丢上下文、不重复踩坑。
> 规则：每完成一批工单（或切换执行者前）必须追加一条新记录，**按时间倒序排列（最新在最上面）**。

---

## 交接记录模板（复制使用）

```markdown
## YYYY-MM-DD HH:MM · [执行者: 大肥鱼 / Codex] · 完成工单: T?.? / T?.?

### 1. 改了什么（代码与文件）
- `路径/文件`：简要说明改动内容与设计决策
- （如涉及 DB schema 变更，必须注明：是否前向兼容、user_version 是否变更）
- （如涉及新依赖，必须注明：是否已同步 `requirements.txt` / `package.json`）

### 2. 跑过什么验证
- [ ] 后端 E2E / pytest：（贴具体命令与通过结果，如 `5/5 PASS`）
- [ ] 前端构建：`cd web && npm run build`（通过/未涉及）
- [ ] 浏览器/截图实测：（视口尺寸、明暗主题、主流程核验结果；未测写明原因）

### 3. 遗留什么坑 / 风险提示
- 无 / 列出尚未解决的边界问题、临时妥协或下一棒必须注意的耦合点

### 4. 下一步谁接手
- **建议接手者**：`[Codex]` 或 `[大肥鱼]`
- **下一批工单**：`T?.?`、`T?.?`
- **接手前必看**：指出具体依赖的文件、接口契约或视觉要点
```

---

## 2026-12-18 11:26 · [执行者: 大肥鱼] · 完成工单: T3.3（全量回归与文档收尾）

### 1. 改了什么（代码与文件）
- **未修改业务代码**（回归未发现需修复的真 bug）；**未触碰真实 `data/` 目录**；无 schema 变更；无新增依赖。
- `obsidian-notes/08-变更日志.md`：顶部新增「现代纸墨台账 2.0 · 全量重构（Phase 1–3）」条目，覆盖 Phase 1 后端能力/测试与前端底座、Phase 2 全部页面/弹窗重构、Phase 3 交互打磨与 T3.3 全量回归证据。
- `docs/TASKS.md`：仅勾选 `T3.3`（未改动 `T3.1` / `T3.2`）。
- `docs/HANDOFF.md`：本最终回归交接记录。
- 生产形态冒烟使用临时目录 `INVOICE_DATA_DIR` + 独立随机端口，测试结束已终止临时进程并删除临时目录。

### 2. 跑过什么验证
- [x] **前端生产构建**
  - 命令：`cd web && PATH="/opt/homebrew/opt/node@22/bin:$PATH" npm run build`
  - 结果：**通过**，`✓ 1613 modules transformed`，`dist/index.html` 0.59 kB、`dist/assets/index-9KHO-a1b.css` 45.26 kB、`dist/assets/index-FrrFJinW.js` 201.63 kB，`✓ built in 840ms`。
- [x] **后端全量测试**
  - 命令：`cd server && .venv/bin/python -m pytest -q`
  - 结果：**`15 passed in 20.25s`**，[100%] 通过；含 `server/tests/` pytest 用例与 `test_e2e_scripts.py` 参数化执行的 6 个封闭式 E2E：`e2e_phase1_check.py`、`e2e_auth_check.py`、`e2e_export_check.py`、`e2e_misc_check.py`、`e2e_parse_check.py`、`e2e_sso_check.py`（覆盖 `ID_BASE` 留空本地模式与假身份服务 SSO 全流程）。
- [x] **生产形态静态伺服冒烟测试**
  - 方式：以临时目录作为 `INVOICE_DATA_DIR`、显式 `WEB_DIST=<repo>/web/dist`、随机本地端口启动 `uvicorn main:app --no-proxy-headers`。
  - 实际输出：
    - `GET /` → `200 text/html; charset=utf-8`（553 bytes），引用资源 `['/assets/index-FrrFJinW.js', '/assets/index-9KHO-a1b.css']`
    - `GET /assets/index-FrrFJinW.js` → `200 text/javascript; charset=utf-8`（201628 bytes）
    - `GET /assets/index-9KHO-a1b.css` → `200 text/css; charset=utf-8`（45263 bytes）
    - `GET /api/auth/status` → `200 application/json`，返回 `user: None`、`needs_bootstrap: True`、`allow_local_login: True`、`sso.enabled: False`、`storage_used_bytes: 0`、`storage_quota_bytes: 524288000`、`max_upload_bytes: 20971520`
  - 收尾：临时 uvicorn 进程已优雅关闭（`exit=-15`），临时目录 `fapiao-t33-smoke-*` 已清理；`ALL PASSED`。
- [ ] 浏览器/多端截图：属 `T3.2` 交付范围，本工单未重复执行，未改动 `T3.1` / `T3.2` 状态。

### 3. 遗留什么坑 / 风险提示
- 本批无发现阻塞性 bug；`data/` 全程未改动。
- 本机默认 `/opt/homebrew/bin/node`（26.x）缺 `libsimdjson.33.dylib`，前端构建统一使用 `/opt/homebrew/opt/node@22/bin`（环境问题，非项目问题）。
- 部署侧按 `obsidian-notes/09-职责分工与上线流程.md` 执行：部署前 `python backup.py` 备份 → `git pull --ff-only` → 重建容器 → `/api/health`、首页、登录页与 SSO 冒烟；本次无 schema 迁移。

### 4. 下一步谁接手
- **建议接手者**：总控验收 / 部署侧 agent
- **下一批工单**：无剩余 `[大肥鱼]` 工单；待总控统一验收并提交推送，部署侧按上线流程发布
- **接手前必看**：`obsidian-notes/08-变更日志.md`、`docs/TASKS.md`、`server/tests/test_e2e_scripts.py`、`obsidian-notes/09-职责分工与上线流程.md`

---

## 2026-12-18 11:55 · [执行者: 哈基米 + 大肥鱼] · 完成工单: T2.1–T2.8（Phase 2 全部完成）

### 1. 改了什么（代码与文件）
- **T2.1（哈基米）** `web/src/App.vue`、`web/src/styles/layout.css`、`web/src/styles/responsive.css`：按用户锚定的**方案 A（单行 56px 吸顶顶栏）**重构全局报头，集成品牌印记、主导航、公司切换、可点击「待核对 N」徽章（直达 `/invoices?needs_review=true`）、用户与主题切换；保留 ICP 备案号页脚；移动端保留公司切换并收紧为两行紧凑布局。
- **T2.2（大肥鱼）** `web/src/pages/LoginPage.vue`：清除现网误植文案「首次进入会自动分配公寓」，优化 SSO 主入口与管理员 break-glass `<details>` 折叠层次，保持本地模式完整可用。
- **T2.3（哈基米）** `web/src/pages/LedgerPage.vue`、`web/src/styles/pages.css`：补齐 URL query 双向联动（`needs_review`/`status`/`type`/`substitute`/`month`/`period`/`q`）、「仅看待核对」筛选芯片、「重置筛选」、带中文 IME 保护与清空按钮的防抖搜索、标准 46px 行高、移除固定 `<colgroup>` 并增加中屏 `.table-scroll`、行内「待核对」轻标识、加载骨架屏与空态 CTA；全部批量操作（改状态/标记已核对/删入回收站）接入 `POST /api/invoices/batch` 并刷新 `store.stats`。
- **T2.4（大肥鱼）** `web/src/components/FilePreviewer.vue`：基于 `/api/files/{id}/preview` 实现图片点击缩放、PDF 内嵌 `<iframe>` + 新窗口/下载兜底、OFD/不支持格式诚实提示卡与错误重试。
- **T2.5（哈基米）** `web/src/components/EntryModal.vue`、`web/src/styles/components.css`：绑定真实 `dragenter/dragover/dragleave/drop` 拖拽高亮，移除假线条 `.docface`，接入 `FilePreviewer` 实现左票面预览 + 右表单核对的 920px 双栏弹窗，新增多文件队列条；修复「存入」（保存并关闭）与「存入并下一张/继续录」（保存并保持打开）差异；跨公司同号提醒改用 `toast` warning，支持 `Esc` 关闭。
- **T2.6（大肥鱼）** `web/src/components/EditModal.vue`：升级为 920px 双栏弹窗，左侧集成 `FilePreviewer`、多附件切换与「补充上传附件」（上传后立即 `PATCH file_ids` 挂靠），右侧新增可折叠「更多票面字段」（`invoice_code`/`buyer_name`/`amount_excl_tax`/`tax_amount`），支持 `Esc` 与 `toast`。
- **T2.7（哈基米）** `web/src/pages/OverviewPage.vue`：顶部指标、报销构成、票种构成、开票日期/账期月明细均支持点击钻取至 `/invoices?...`，新增存储空间用量条与加载骨架屏。
- **T2.8（大肥鱼）** `web/src/pages/SettingsPage.vue`：全面替换原生 `alert/confirm/prompt` 为 `passwordDialog`/`confirmDialog`/`toast`，新增存储配额进度条，非 admin 隐藏用户管理。
- **无 DB schema 变更、无新增依赖**。

### 2. 跑过什么验证
- [x] 前端构建：`cd web && PATH="/opt/homebrew/opt/node@22/bin:$PATH" npm run build` → 通过（`1613 modules transformed`）。
- [x] 原生弹窗/原生 select 扫描：`grep -rnE "\b(alert|confirm|prompt)\s*\(|<select\b" web/src` → **0 业务命中**。
- [ ] 多端截图与全量回归：将在 Phase 3（T3.1–T3.3）统一执行。

### 3. 遗留什么坑 / 风险提示
- 无阻塞问题；接下来进入 Phase 3 做微交互/状态机细查、真机多端多主题视觉验收与全量回归。

### 4. 下一步谁接手
- **建议接手者**：`哈基米`（T3.1、T3.2）+ `[大肥鱼]`（T3.3）
- **下一批工单**：`T3.1`、`T3.2`、`T3.3`

---

## 2026-12-18 10:39 · [执行者: 大肥鱼] · 完成工单: T1.6 / T1.7 / T1.8

### 1. 改了什么（代码与文件）
- `web/src/styles/`（新增 6 个样式模块，删除巨石 `web/src/app.css`）：
  - `tokens.css`：按 `docs/DESIGN.md` 落齐纸白/夜账双主题全部 Token（含夜账解耦的 `--seal` 与 `--seal-bg`），以及 `::selection`、`caret-color`、`::-webkit-scrollbar`、`:focus-visible`、`prefers-reduced-motion` 等浏览器表面样式。
  - `base.css`：Reset、字体默认、`.mono`、按钮基础行为；`body` 改为纯色 `var(--paper)`，移除 `repeating-linear-gradient` 网格噪点与 `--grain*`。
  - `layout.css`：现有报头/页面容器/页头/页脚样式（紧凑 Header 改版留给 T2.1）；`components.css`：按钮/输入/表单/徽章/弹窗/AppSelect/空态/拖放区 + 新增 Toast/Confirm/Password 组件样式；`pages.css`：台账表格/月抽屉/合计分页/概览/设置/登录；`responsive.css`：721–1180px 中屏、`@media (hover:none)`、≤720px 与 ≤380px 规则。
  - 清除废弃 `.select` / `.orgselect` 死样式；硬编码颜色统一替换为 DESIGN Token（`--seal-bg`、`--seal-bg-hover`、`--seal-on`、`--backdrop` 等）。
- `web/src/main.js`：按 `tokens → base → layout → components → pages → responsive` 顺序引入全部样式模块，并在挂载前同步 `document.documentElement.dataset.theme = store.theme`。
- `web/src/constants.js`（新增）：统一维护 `INVOICE_TYPES`、`REIMBURSE_STATUSES`、`TYPE_CHAR_MAP`、`STATUS_CLASS_MAP` 及筛选/批量/表单选项数组；`util.js`、`LedgerPage.vue`、`EntryModal.vue`、`EditModal.vue`、`OverviewPage.vue` 全部改为引用常量，消除重复定义。
- `web/src/store.js`：全局托管 `stats`（含 `pendingAmount`）；新增 `refreshCompanies({force})` / `refreshStats({month, force})`，按 user/company/month 缓存 + 并发 Promise 去重；`LedgerPage` 增删改/恢复/批量操作/弹窗保存后统一刷新统计；`OverviewPage` 改为共用 `store.stats`；`App.vue` 移除路由切换重复拉取 `/stats`，改为使用 `store.stats` 全局状态。
- `web/src/ui.js`（新增）：响应式 `uiState` 与 `toast()` / `dismissToast()`、`confirmDialog()` / `resolveConfirm()`、`passwordDialog()` / `resolvePassword()` API。
- `web/src/components/ToastHost.vue`、`ConfirmDialog.vue`、`PasswordDialog.vue`（新增）并挂载到 `App.vue`：Esc 关闭、Enter 确认、危险态红框按钮、密码密文输入与眼睛显隐切换、Toast 自动消失/手动关闭。
- **未改动现有页面业务布局与 Header 结构**（顶部 Header 改版、台账页筛选/表格重构留 Phase 2）；无 DB/schema 变更；无前端依赖新增。

### 2. 跑过什么验证
- [x] 前端构建：`cd web && PATH="/opt/homebrew/opt/node@22/bin:$PATH" npm run build` → **通过**（`1606 modules transformed`，产生产物 `dist/assets/index-Bk1V8AeI.css` 30.75 kB / `index-DQilV9Kw.js` 175.51 kB）。
  - 本机默认 `node`（Homebrew node 26）缺 `libsimdjson.33.dylib` 无法启动，改用 node@22 执行；这是本机环境问题。
- [ ] 后端 E2E / pytest：本轮未涉及后端代码（仅前端底座）。
- [ ] 浏览器/截图实测：本轮按指示只做构建验证；组件按 DESIGN 规范落地响应式样式，T3.2 统一做 1440/1024/390 与明暗主题真机截图验收。

### 3. 遗留什么坑 / 风险提示
- 现有页面仍保留原生 `alert` / `confirm` / `prompt`（`LedgerPage.vue`、`SettingsPage.vue`、`EntryModal.vue`），按要求留给 T2.3 / T2.5 / T2.8 统一替换为 `toast` / `confirmDialog` / `passwordDialog`。
- `store.js` 的 `loadCompanies` 保留为 `refreshCompanies` 兼容别名；后续新代码请直接使用 `refreshCompanies()` / `refreshStats()`。
- 现有旧报头（`layout.css`）仍为 3 层结构，T2.1 再重构为 ≤88px 紧凑顶栏；`.docface` 占位样式仍保留至 T2.4/T2.5 替换。
- `LedgerPage` 仍保留旧单条循环批量调用与旧筛选 UI（T2.3 接入 T1.1 批量 API 与 `needs_review` 筛选）；`OverviewPage` 已共用 `store.stats`，注意 T2.7 钻取时保持 `refreshStats({ month })` 缓存键约定。

### 4. 下一步谁接手
- **建议接手者**：`[Codex]`
- **下一批工单**：`T2.1`（紧凑 Header 改版）与 `T2.3`（台账页重构，接入 T1.1 批量 API、T1.2 `needs_review`，替换原生弹窗）；`[大肥鱼]` 可并行接 `T2.2` / `T2.4` / `T2.6` / `T2.8`。
- **接手前必看**：`docs/DESIGN.md`、`web/src/styles/tokens.css`、`web/src/store.js`、`web/src/ui.js`、`web/src/constants.js`、`web/src/components/ToastHost.vue` / `ConfirmDialog.vue` / `PasswordDialog.vue`。

---

## 2026-12-18 11:20 · [执行者: 大肥鱼] · 完成工单: T1.4（+ T1.1/T1.3 复查细节补齐）

### 1. 改了什么（代码与文件）
- `server/routers/files.py`：`upload()` 改为逐个读取并校验；每个文件读入后先做单文件上限判断，再将本次累计字节数与 `storage_used_bytes(owner)` 对比，`used + running_total > USER_STORAGE_QUOTA_BYTES` 时立刻 413 早停（不再继续读后续文件进内存）；保持“校验失败不落盘、不写库”。
- `server/routers/invoices.py`：`BatchIn.ids` 增加 `Field(..., max_length=500)` 上限，超限由 Pydantic 直接 422；补充 `Field` import。
- `server/tests/`（新增）：`conftest.py` 提供封闭式 `TempServer` pytest fixture（临时 `INVOICE_DATA_DIR` + 独立端口，不碰真实 `data/`）；`test_batch_and_filters.py` 覆盖批量操作隔离/计数/上限与 `needs_review` 筛选+导出；`test_upload_quota.py` 覆盖单文件/总配额 413 早停与多文件原子拒绝；`test_parsing.py` 覆盖 `cross_check`、`parse_invoice_text`、`parse_railway_text`、`parse_file` 纯函数核心用例；`test_e2e_scripts.py` 将 6 个 `e2e_*_check.py` 纳入 pytest 一条命令回归（脚本本身仍可独立运行）。
- `server/requirements-dev.txt`（新增）：`-r requirements.txt` + `pytest>=8.0`，测试依赖与生产依赖分离（未改 `server/requirements.txt`）。
- `AGENTS.md`：补充后端测试命令（一条 pytest 跑全量 / 单跑 e2e / 安装 dev 依赖）。
- `docs/TASKS.md`：勾选 `T1.4`。
- **无 DB schema 变更**（未改 `schema.sql` / `user_version` / `data/`）；**无生产依赖变更**。

### 2. 跑过什么验证
- [x] 后端 pytest：`cd server && .venv/bin/python -m pytest -q` → **15 passed in 19.81s**（含 tests/ 用例 + 6 个 e2e 脚本回归）。
- [x] 原有 E2E 独立运行（全部 PASS，exit 0）：`e2e_phase1_check.py`（`Phase 1 后端工单（T1.1/T1.2/T1.3）全部通过 ✓`）、`e2e_auth_check.py`（`认证与隔离全部通过 ✓`）、`e2e_export_check.py`（`导出端点全部通过 ✓`）、`e2e_misc_check.py`（`安全与优化项全部通过 ✓`）、`e2e_parse_check.py`（`解析端点全部通过 ✓`）、`e2e_sso_check.py`（`统一身份 SSO 全部通过 ✓`）。
- [ ] 前端构建：未涉及（本批仅后端/测试/文档）。
- [ ] 浏览器/截图实测：未涉及。

### 3. 遗留什么坑 / 风险提示
- `upload()` 现在是逐文件读入后校验（不再把整批全部读完才算配额）；多文件请求里，若前面文件已通过校验但后面某个文件触发 413，已读入的前序字节会被丢弃且不会落盘/写库（仍保持原子性），这是预期行为。
- `BatchIn.ids` 上限为 500（Pydantic 422）；如前端后续做大批量操作需分批提交。
- pytest 依赖装在 venv（`requirements-dev.txt`），生产镜像不安装；本机安装时遇到 PyPI 证书问题，使用 `--trusted-host pypi.org --trusted-host files.pythonhosted.org` 才装上（环境问题，非项目依赖问题）。

### 4. 下一步谁接手
- **建议接手者**：`[大肥鱼]`
- **下一批工单**：`T1.6`（拆分 `app.css` 模块化样式体系）→ `T1.7`（前端常量/状态同步/轻量通知中心）→ `T1.8`（Toast/ConfirmDialog/PasswordDialog 组件）；`T2.3/T2.8` 可并行对接本批已落地的批量/筛选/用量 API。
- **接手前必看**：`docs/SPEC.md`、`docs/DESIGN.md`、`docs/TASKS.md`、`web/src/app.css`、`web/src/store.js`、`server/routers/invoices.py::batch_invoices` 与 `server/routers/files.py::upload`。


## 2026-12-18 10:05 · [执行者: 总参谋 哈基米] · 完成工单: T1.5（+ T1.1–T1.3 独立复检）

### 1. 改了什么（代码与文件）
- 新建 `docs/DESIGN.md`：按 `awesome-design-md` 9 节结构 + `impeccable/craft-floor.md` + `docs/SPEC.md` 第 4 节落地「现代纸墨台账 2.0」完整设计规范。
- 实测校正夜账模式印章红对比度：将夜账文本/图标强调色（`--seal: #E0756D`，在 `--hover` 上 5.03:1）与主 CTA 填充底色（`--seal-bg: #B54036`，配 `#FBF8F0` 字 5.27:1）解耦，确保明暗双主题全部文字组合严格 ≥4.5:1。
- 更新 `docs/TASKS.md`：勾选 `T1.5`。
- **未改动业务代码、无 DB schema 变更、无新增依赖**。

### 2. 跑过什么验证
- [x] 后端 E2E 独立复跑：在 `server/` 下使用 `.venv/bin/python` 依次实跑全部 6 个脚本（`e2e_phase1_check.py`、`e2e_auth_check.py`、`e2e_export_check.py`、`e2e_misc_check.py`、`e2e_parse_check.py`、`e2e_sso_check.py`），**6/6 ALL PASSED**（exit 0）。
- [x] WCAG 2.1 AA 对比度计算校验：明暗两套全部语义前景色/背景色组合实算 ≥4.5:1。
- [ ] 前端构建：未涉及。

### 3. 遗留什么坑 / 风险提示
- T1.1–T1.3 复查发现两个非阻塞优化点，建议 `[大肥鱼]` 做 `T1.4` 时顺手补齐：
  1. `server/routers/files.py`：`upload()` 循环内每读完一个文件即做 `used + running_total > USER_STORAGE_QUOTA_BYTES` 早停，避免多文件超配额时先把全部字节读入内存。
  2. `server/routers/invoices.py`：`BatchIn.ids` 补充单次条数上限（如 `max_length=500`）。

### 4. 下一步谁接手
- **建议接手者**：`[大肥鱼]`
- **下一批工单**：`T1.4`（后端测试正式化接入 `pytest` + 顺手补上述两条小优化），完成后继续 `T1.6–T1.8`（拆分 CSS + 前端状态/通知中心 + 全局纸墨组件）。
- **接手前必看**：`docs/DESIGN.md`、`docs/TASKS.md`、`server/routers/files.py`、`server/routers/invoices.py`。

---

## 2026-12-18 09:23 · [执行者: 大肥鱼] · 完成工单: T1.1 / T1.2 / T1.3

### 1. 改了什么（代码与文件）
- `server/routers/invoices.py`：新增 `POST /api/invoices/batch`（请求体 `{ids, action: "set_status"|"trash"|"mark_reviewed", reimbursement_status?}`），在单个 SQLite 事务内按 `owner_id` 隔离批量改报销状态 / 移入回收站 / 标记已核对（`needs_review=false`）；越权或不存在的 ID 静默忽略，返回 `{"updated": 实际更新数, "action": ...}`；仅处理 `deleted_at IS NULL` 的在册发票。
- `server/routers/invoices.py` / `server/routers/export.py`：`build_filters`、`GET /api/invoices`、`GET /api/export` 新增 `needs_review: bool | None` 查询参数，与原有筛选参数正交。
- `server/routers/files.py`：新增 `MAX_UPLOAD_MB`（默认 20，0 不限）与 `USER_STORAGE_QUOTA_MB`（默认 500，0 不限）；上传先整体预校验再落盘/写库，超单文件上限或总配额返回中文 `413`；新增 `storage_used_bytes()`（按 `invoice_file.size WHERE owner_id` 汇总）。
- `server/routers/auth.py` / `server/routers/stats.py`：`GET /api/auth/status` 与 `GET /api/stats` 前向兼容新增 `storage_used_bytes`、`storage_quota_bytes`、`max_upload_bytes`（未登录时 `storage_used_bytes=0`）。
- `server/e2e_phase1_check.py`：新增封闭式 E2E（临时数据目录 + 独立端口 8005），覆盖批量隔离计数、待核对筛选/导出、上传单文件与总配额 413 不落盘不写库、多文件整体原子拒绝。
- **无 DB schema 变更**（`user_version` 不变，未改 `data/`）；**无新增依赖**。

### 2. 跑过什么验证
- [x] 后端 E2E：新增 `server/e2e_phase1_check.py` 5 组全过；原有 `e2e_auth_check.py`、`e2e_parse_check.py`、`e2e_export_check.py`、`e2e_misc_check.py`、`e2e_sso_check.py` 全部通过（原 5/5 PASS，含 SSO 与本地 break-glass）。
- [ ] 前端构建：未涉及（本批仅后端）。
- [ ] 浏览器/截图实测：未涉及（本批仅后端 API）。

### 3. 遗留什么坑 / 风险提示
- 批量接口只处理在册发票；批量恢复/彻底删除仍走原有单条端点，未纳入本批范围。
- 配额按 `invoice_file` 行 `size` 累计（含待归属、已挂靠及回收站未 GC 的附件；内容寻址同 sha 多行分别计数）；彻底删除后仍需等 7 天孤儿 GC 才释放配额。
- `MAX_UPLOAD_MB` / `USER_STORAGE_QUOTA_MB` 在进程启动时读取，改环境变量后需重启服务；`0` 视为不限（`MAX_UPLOAD_MB` 为 0 时跳过单文件上限）。
- 接口契约已同步到 `obsidian-notes/03-API设计.md`，T2.3 前端接入批量 API / 待核对筛选时按此调用。

### 4. 下一步谁接手
- **建议接手者**：`[大肥鱼]`（继续 T1.4）或 `[Codex]`（并行 T1.5）
- **下一批工单**：`T1.4`（后端测试正式化），以及 `T2.3` / `T2.8` 对接本批接口与用量字段
- **接手前必看**：`server/routers/invoices.py::batch_invoices`、`build_filters`、`server/routers/files.py` 上传预校验与 `storage_used_bytes`、`docs/TASKS.md`

---

## 2026-12-17 08:30 · [执行者: 总参谋] · 完成工单: 规划初始化

### 1. 改了什么（代码与文件）
- 新建 `docs/SPEC.md`：完成全量代码体检（后端 FastAPI + SQLite + Vue 3 前端），明确现状痛点、技术栈边界、绝不乱删的功能红线，以及本地 `/Users/madao_sang/code/skills/design/` 下各 Skill 的调用分工与「现代纸墨台账 2.0」UI 规范。
- 新建 `docs/TASKS.md`：按「底座/后端 → 基础页面与核心流 → 交互打磨与验收」拆解为 15 条极小 Checkbox 工单（T1.1–T3.3），均标注建议执行者（`[Codex]` / `[大肥鱼]`）与验收标准。
- 新建 `docs/HANDOFF.md`：初始化交接日志模板与本条初始记录。
- **未改动任何业务代码**。

### 2. 跑过什么验证
- [x] 静态代码通读：已核验 `server/` 核心路由/数据库/认证/SSO/解析模块、`web/src/` 全部页面/组件/样式、`AGENTS.md` 与 `obsidian-notes/06,07,09`。
- [x] 本地 Skill 规范全盘核验：已彻查 `~/.agents/skills/`（8 个工程/验收本体）、`~/.cc-switch/skills/`（16 个设计/通用本体，13 个已启用）、`~/.claude/skills/`（21 个全软链）、`~/.codex/skills/`（8 软链 + 13 实体副本，发现 `make-interfaces-feel-better` 版本漂移）、`~/code/skills/design/`（5 个旧 git 源码仓）。
- [ ] 业务代码测试：本次仅输出规划文档，未触碰业务代码。

### 3. 遗留什么坑 / 风险提示
- `LoginPage.vue` 第 130 行存在现网误植文案「首次进入会自动分配公寓」，已排入 `T2.2` 修复。
- `EntryModal.vue` 的拖拽上传未绑事件、左侧预览为假线条占位、两个保存按钮参数未使用，已排入 `T2.4` / `T2.5` 彻底重写。
- 生产环境已上线并接入 `id.wayne-apps.online` SSO，所有后端改动必须严格遵守 `obsidian-notes/09-职责分工与上线流程.md`（只做前向兼容迁移、绝不破坏本地 break-glass 登录）。

### 4. 下一步谁接手
- **建议接手者**：由 `[大肥鱼]`（OpenCode Go / DeepSeek）启动 `T1.1–T1.4`（后端底座）及 `T1.6–T1.8`（前端基础模块化），同时由 `[Codex]`（GPT/Codex Plus）启动 `T1.5`（沉淀 `docs/DESIGN.md`）。
- **下一批工单**：`T1.1`、`T1.2`、`T1.3`、`T1.4`（大肥鱼）与 `T1.5`（Codex）。
- **接手前必看**：`docs/SPEC.md`、`AGENTS.md`、`obsidian-notes/07-踩坑记录.md`、`~/.agents/skills/INDEX.md`。
