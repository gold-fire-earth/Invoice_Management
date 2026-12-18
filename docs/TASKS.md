# 发票盒（Invoice Ledger）重构工单清单 · TASKS

> 施工顺序：**Phase 1 底座与后端 → Phase 2 基础页面与核心流重构 → Phase 3 交互打磨与全量验收**。
> 执行者与骑手约定：
> - **`[大肥鱼]`**：特指 **OpenCode Go 套餐内的 DeepSeek 模型**，默认优先通过 **OpenCode（OpenCode Go 原生）** 驱动（用量充裕，适合高频、耗 Token 的逻辑实现、批量修改、测试与基础页面搬砖）。
> - **`[Codex]`**：GPT/Codex Plus 额度，重点承接核心前端交互、高审美界面打磨、疑难卡点攻坚与视觉精修。
> 规则：每完成一条工单，勾选 `[x]` 并在 `docs/HANDOFF.md` 追加一条简明交接记录；**严禁跳过验收标准**。

---

## Phase 1：底座与后端（先稳地基，不破现网契约）

### 1.1 后端能力补齐与护栏
- [x] **T1.1 新增发票批量操作 API** `[大肥鱼]`
  - 内容：在 `server/routers/invoices.py` 新增 `POST /api/invoices/batch`（或 `PATCH /api/invoices/batch-status` + `POST /api/invoices/batch-delete`），在单个 SQLite 事务内完成按 `owner_id` 隔离的批量改报销状态、批量移入回收站、批量标记已核对（`needs_review=false`）。
  - 验收：传入含越权 ID 或不存在 ID 时不影响他人数据并返回准确更新计数；新增对应 E2E/单测用例通过。
- [x] **T1.2 列表与统计接口补齐「待核对」筛选支持** `[大肥鱼]`
  - 内容：`invoices.py::build_filters` 与 `GET /api/invoices`、`GET /api/export` 增加 `needs_review: bool | None = None` 查询参数。
  - 验收：`GET /api/invoices?needs_review=true` 仅返回当前用户待核对发票，且导出接口同样生效；原有参数行为 100% 不变。
- [x] **T1.3 附件上传体积与用户存储配额护栏** `[大肥鱼]`
  - 内容：在 `server/routers/files.py` 增加可配置环境变量 `MAX_UPLOAD_MB`（默认 20MB）与 `USER_STORAGE_QUOTA_MB`（默认 500MB，0 表示不限）；超限时返回清晰中文 `413` 错误；在 `GET /api/stats` 或 `GET /api/auth/status` 附带当前用户已用空间字节数（前向兼容新增字段）。
  - 验收：超单文件上限与超总配额均返回 413 且不落盘不写库；正常上传不受影响。
- [x] **T1.4 后端测试正式化接入 `pytest`** `[大肥鱼]`
  - 内容：保留现有 5 个 `e2e_*_check.py` 可直接运行的同时，补充 `server/tests/`（或 `pytest` 入口）覆盖批量操作、待核对筛选、上传配额、解析纯函数核心用例；若新增 `pytest` 依赖，明确区分 `requirements-dev.txt`（避免污染生产镜像，或按 `AGENTS.md` 同步记录）。
  - 验收：一条命令可跑完后端全部测试，且原有 5 个 `e2e_*_check.py` 全部 PASS。

### 1.2 前端架构与设计体系底座
- [x] **T1.5 沉淀纸墨台账 2.0 设计规范 `docs/DESIGN.md`** `[Codex]`（已由总参谋哈基米提前代拟落地）
  - 内容：参照 `awesome-design-md` 结构与 `~/.agents/skills/impeccable`（含 `craft-floor`），固化现代纸墨台账 2.0 的双主题色板（校验对比度 ≥4.5:1）、字体层级、间距标尺、圆角/线框规则、印章红 7 处白名单与浏览器表面样式规范。
  - 验收：`docs/DESIGN.md` 落地且与 `docs/SPEC.md` 第 4 节完全一致，作为后续所有页面施工依据。
- [x] **T1.6 拆分巨石 `app.css` 为模块化样式体系** `[大肥鱼]`
  - 内容：将 `web/src/app.css` 拆分为 `web/src/styles/tokens.css`（双主题变量 + 浏览器表面 `::selection`/滚动条/focus）、`base.css`、`components.css`、`layout.css`、`pages.css`、`responsive.css`，在 `main.js` 按序引入；**清除背景网格噪点与 `.select`/`.orgselect` 死样式**。
  - 验收：`npm run build` 通过；样式职责清晰无循环依赖；明暗双主题切换无闪烁。
- [x] **T1.7 统一前端常量、状态同步与轻量通知中心** `[大肥鱼]`
  - 内容：
    1. 新建 `web/src/constants.js`，统一维护 `INVOICE_TYPES`、`REIMBURSE_STATUSES`、`TYPE_CHAR_MAP`、筛选选项数组，消除 5 处重复定义。
    2. 升级 `web/src/store.js`：托管 `stats`（全局摘要状态）与 `refreshStats()`/`refreshCompanies()` 去重机制，增删改发票后自动同步刷新顶栏数字；避免页面重复拉取。
    3. 新建轻量 `web/src/ui.js`（响应式状态驱动的 `toast()`、`confirmDialog()`、`passwordDialog()` API）。
  - 验收：路由切换不再重复发 `/companies` 和 `/stats`；业务代码可直接调用 `toast` / `confirmDialog` / `passwordDialog`。
- [x] **T1.8 构建纸墨风全局基础组件（Toast / ConfirmDialog / PasswordDialog）** `[大肥鱼]`
  - 内容：在 `web/src/components/` 新建 `ToastHost.vue`、`ConfirmDialog.vue`、`PasswordDialog.vue` 并挂载到 `App.vue`。支持键盘 `Escape` 关闭、`Enter` 确认、危险操作红框态、密码密文输入（带显示/隐藏切换）。
  - 验收：组件样式严格符合 `docs/DESIGN.md`；桌面与移动端（390px）均不溢出、可正常关闭。

---

## Phase 2：基础页面与核心工作流重构

### 2.1 全局框架与登录页
- [x] **T2.1 重构紧凑型纸墨顶栏（Header）与页面骨架** `[Codex]`（本轮由哈基米代接）
  - 内容：改造 `web/src/App.vue` 与 `layout.css`，将 190px 三层报头收紧为 ≤88px 的现代纸墨顶栏（品牌印记 + 导航 + 公司切换 + 待核对快捷入口 + 用户/主题切换），保留页脚 ICP 备案号（`鄂ICP备2026071446号-1`）。
  - 验收：1440×900 视口下顶栏高度 ≤88px；点击待核对摘要可直接跳转 `/invoices?needs_review=true`；移动端（≤720px）导航不换行不溢出。
- [x] **T2.2 精修登录页 `LoginPage.vue` 并修复文案串台** `[大肥鱼]`
  - 内容：删除「首次进入会自动分配公寓」错误文案；优化 SSO 主入口与「管理员登录（break-glass）」折叠区视觉层次；确保本地模式（bootstrap / register / login）交互与错误提示清晰。
  - 验收：SSO 开启与关闭两种模式下登录/注册/初始化管理员流程正常，无残留错别字。

### 2.2 发票台账与回收站
- [x] **T2.3 重构台账页 `LedgerPage.vue` 筛选栏、表格响应式与待核对闭环** `[Codex]`（本轮由哈基米代接）
  - 内容：
    1. 筛选栏新增「待核对」筛选（支持 URL query 参数如 `?status=未报销`、`?needs_review=true`、`?type=专票` 联动），搜索框支持防抖/一键清空，提供「重置筛选」按钮。
    2. 表格行内展示「待核对」轻标识（遵循印章红纪律），移除死板 `<col>` 固定宽，适配 721px–1180px 中屏不断裂。
    3. 替换页内所有 `alert` / `confirm` / `prompt` 为 `toast` / `confirmDialog` / `passwordDialog`。
    4. 批量改状态、批量删除、新增「批量标记已核对」全部接入 T1.1 批量 API，操作后同步刷新全局 `store.stats`。
  - 验收：零原生浏览器弹窗；URL 带筛选参数进入能自动高亮并加载对应数据；桌面/中屏/手机三端展示正常。
- [x] **T2.4 封装通用附件预览器 `FilePreviewer.vue`** `[大肥鱼]`
  - 内容：基于 `/api/files/{id}/preview` 实现真实原件预览组件——图片支持缩放查看，PDF 使用内嵌 `<iframe/object>` 预览并提供「新窗口打开 / 下载」兜底，OFD/不支持类型给出诚实提示卡片（替换原有假线条 `.docface`）。
  - 验收：上传真实 PNG/JPG/PDF 后在组件内清晰可见；无权限或文件丢失时展示友好错误态。

### 2.3 录入与编辑弹窗（核心工作流）
- [x] **T2.5 重构两步式录入弹窗 `EntryModal.vue`** `[Codex]`（本轮由哈基米代接）
  - 内容：
    1. 拖放区绑定真实 `dragenter` / `dragover` / `dragleave` / `drop` 事件（带拖入高亮态）。
    2. 左侧接入 `FilePreviewer.vue` 实现**左票面预览 + 右表单核对**的真实双栏工作流，并提供多文件待录入队列条（可点击切换、查看解析成功/警告状态、移除单张）。
    3. 修复「存入」（保存当前项并关闭）与「存入并录下一张」（保存当前项并自动切到队列下一张或清空继续上传）的真实差异。
    4. 跨公司同号提醒改用 `toast`（warning 态）展示，不再用 `alert` 阻断。
  - 验收：拖入多张发票可直接触发上传解析；边看左侧原件边核对右侧字段；两个保存按钮行为准确无误。
- [x] **T2.6 重构编辑弹窗 `EditModal.vue`（补齐完整字段与原件管理）** `[大肥鱼]`
  - 内容：与 `EntryModal` 共享字段定义，补齐 `invoice_code`、`buyer_name`、`tax_amount`、`amount_excl_tax` 的可折叠「更多票面字段」区；支持在编辑弹窗内直接预览已挂靠附件、下载原件或追加上传新附件；支持一键勾选/取消「已核对」。
  - 验收：修改任意字段并追加附件后保存成功，刷新列表与详情数据一致；同号冲突 409 给出明确内联提示。

### 2.4 概览对账单与设置页
- [x] **T2.7 重构概览页 `OverviewPage.vue` 支持点击钻取与空间信息展示** `[Codex]`（本轮由哈基米代接）
  - 内容：优化顶部核心指标与三口径（开票日期 / 账期 / 上传时间）排版节奏；报销进度条、类型构成、待核对数、替代票数均支持**点击直接跳转台账页并带入对应筛选参数**；完善空态与加载骨架屏。
  - 验收：点击「未报销」「待核对」「专票」等条目能精准跳到 `/invoices` 并过滤出对应发票。
- [x] **T2.8 重构设置页 `SettingsPage.vue`（消除原生弹窗 + 展示存储用量）** `[大肥鱼]`
  - 内容：将改密、重置密码、删公司、删用户全部替换为 `passwordDialog` / `confirmDialog` / `toast`；在账号信息区域展示当前用户附件已用空间与配额进度（接入 T1.3）；优化公司管理与 admin 用户管理表格在中屏/手机端的排版。
  - 验收：全程零原生 `alert/confirm/prompt`；密码输入全部为密文框；非 admin 用户不暴露用户管理模块。

---

## Phase 3：交互打磨、视觉验收与回归

- [x] **T3.1 完整状态机与微交互打磨** `[Codex]`（本轮由哈基米代接）
  - 内容：对照 `~/.agents/skills/` 下的 `impeccable`、`emil-design-eng`、`make-interfaces-feel-better` 与 `web-design-guidelines`，补齐台账/概览/设置页的加载骨架态、按钮提交 loading 防连点、弹窗打开/关闭与月抽屉折叠的自然动效、点击热区与视觉对齐、键盘可达性（`Tab` / `Esc` / 中文 IME 回车不误触）。
  - 验收：快速点击无重复提交；弱网模拟下无白屏闪烁；键盘可顺畅操作下拉与弹窗。
- [x] **T3.2 多端多主题真实截图视觉验收与去 AI 味修补** `[Codex]`（本轮由哈基米代接）
  - 内容：启动本地前后端，按 `~/.agents/skills/oil-ui`（真机实截）与 `~/.agents/skills/de-slop`（去 AI 味减法清单）检查桌面（1440px）、中屏（1024px）、手机（390px）及纸白/夜账双主题下的全部页面与弹窗；按「最伤三处」原则做至少 1 轮精修，并将确定的审美取舍回写进 `docs/DESIGN.md`。
  - 验收：无横向溢出、对比度 ≥4.5:1、移动端触控目标 ≥44px、印章红使用严格符合 7 处白名单。
- [x] **T3.3 证据驱动的全量回归测试与文档收尾** `[大肥鱼]`
  - 内容：遵循 `~/.agents/skills/prove-it`（拿证据交差）与 `tidy`：
    1. 跑通后端全部测试（原 5 个 `e2e_*_check.py` + 新增 `pytest` 用例），确认 `ID_BASE` 留空与 SSO 模拟均通过。
    2. 跑通 `cd web && npm run build` 并在后端伺服 `web/dist` 做一次生产形态冒烟。
    3. 同步更新 `obsidian-notes/08-变更日志.md`、`AGENTS.md`（如有新增约定）与 `docs/HANDOFF.md` 最终上线交接单。
  - 验收：全部测试绿灯、构建零报错、交接文档附真实命令输出证据，可直接提交推送。
