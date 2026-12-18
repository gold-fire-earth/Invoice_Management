# 发票盒（Invoice Ledger）重构规划书 · SPEC

> 文档定位：本次重构的唯一事实源（Single Source of Truth）。所有参与施工的 Agent（`[大肥鱼]` / `[Codex]`）动手前必须先通读本文档与 `AGENTS.md`、`obsidian-notes/07-踩坑记录.md`、`obsidian-notes/09-职责分工与上线流程.md`。
> 生效日期：2026-12-17 ｜ 项目状态：已上线运行（云服务器 + 统一身份 SSO），**生产数据只增不毁**。

---

## 1. 当前项目核心痛点诊断（基于源码通读）

### 1.1 结构与代码痛点
1. **巨石 CSS 与样式死代码**：`web/src/app.css` 单文件 34.7KB（约 620 行），将 Token、Reset、报头、表格、弹窗、下拉、概览、设置、登录与移动端断点全部混写；已改用 `AppSelect` 但仍残留废弃的 `.select` / `.orgselect` 死样式。
2. **数据请求重复与状态不同步**：
   - `App.vue` 监听路由变化拉取 `/stats`，`OverviewPage.vue` 挂载时再次拉取 `/stats`；`LedgerPage` / `OverviewPage` / `SettingsPage` 各自重复调用 `loadCompanies()`。
   - 在台账页录入、编辑、删除发票后，顶部报头统计数字不会同步更新，必须切换路由才刷新。
3. **前端循环请求代替批量 API**：`LedgerPage.vue` 的 `batchStatusApply` 与 `batchRemove` 用 `for` 循环逐条串行调用单条 `PATCH`/`DELETE`，无事务保护、中途报错无汇总。
4. **表单与枚举多处复制且字段不一致**：
   - `TYPES` / `STATUSES` / `typeChar` 散落在 5 个文件中重复定义。
   - `EntryModal.vue` 与 `EditModal.vue` 各写一套表单，且 `EditModal` 缺失 `invoice_code`、`buyer_name`、`tax_amount`、`amount_excl_tax` 编辑能力，也无法查看/追加附件。
5. **测试与护栏待补齐**：
   - 后端虽有 5 个封闭式 `e2e_*_check.py`，但尚未正式化为 `pytest`；前端缺少构建外的基础校验。
   - 线上开放注册但 `files.py` 缺少单文件体积上限与单用户存储配额校验（`09` 文档已列为现网风险）。
6. **明显文案串台 Bug**：`LoginPage.vue` 第 130 行残留误植文案「首次进入会自动分配公寓」。

### 1.2 交互与功能痛点
1. **原生 `alert` / `confirm` / `prompt` 泛滥**：删除确认、报错提示、跨公司同号提醒、**加密 zip 密码输入、修改/重置账号密码**全部使用浏览器原生弹窗——既破坏沉浸感，又导致密码以**明文**显示在 `prompt` 输入框中。
2. **录入弹窗（`EntryModal.vue`）半成品体验**：
   - 拖放区写着「拖入或点击选择」，但**未绑定 `dragover`/`drop` 事件**，拖入文件会直接被浏览器打开。
   - 后端已有 `/api/files/{id}/preview`，前端左侧却用 4 根静态线条（`.docface`）假装预览，核对票面必须另行下载。
   - 底部「存入」和「存入并录下一张」传入的 `save(false)` / `save(true)` 参数未被使用，两个按钮行为完全一致。
   - 多文件批量上传时缺少可视化队列列表，无法在待录入队列间自由切换。
3. **「待核对」闭环断裂**：报头醒目提示「待核对 N 张」，但台账列表**既不展示单行的待核对标识，也没有「仅看待核对」筛选器**，用户找不到需要核对的票。
4. **筛选与搜索不便**：搜索框必须按回车才触发，无清空按钮，无「重置全部筛选」入口；概览页各项指标（未报销、待核对、各类型）无法点击钻取到对应台账列表。
5. **窄桌面断层**：台账表格写死 11 列固定 `<col>` 像素宽（约 1152px），在 721px–1180px 窗口下被裁切或挤压；手机端卡片隐藏了备注且无详情/原件预览入口。

### 1.3 视觉与审美痛点
1. **报头过重，挤压首屏工作区**：当前三层报头（双细线大标题 + 导航栏 + 日期/公司栏）占去近 190px 高度，违背工具型产品「首屏即工作区」的原则。
2. **背景条纹噪点显脏**：`body` 上的 `repeating-linear-gradient` 网格线在高分屏上产生干扰纹理，降低账目数字的扫描清晰度。
3. **行内操作发现成本高**：桌面端 `.rowact` 默认 `opacity: 0`，hover 才出现；空态与加载态粗糙（请求期间无骨架屏或柔和加载反馈，易闪现空白）。
4. **浏览器原生细节未主题化**：选中高亮（`::selection`）、滚动条、输入框聚焦过渡、状态反馈动画未纳入统一设计语言。

---

## 2. 重构目标与技术栈边界

### 2.1 重构目标
把「发票盒」从「能跑的复古报纸 MVP」升级为**高质感、高效率、可长期演进的「现代纸墨台账 2.0」**：
- **底座更稳**：补齐批量操作 API、上传配额护栏、前端模块化状态与公共组件（Toast / ConfirmDialog / PasswordDialog / FilePreviewer）、测试可一键回归。
- **核心流丝滑**：真拖拽上传 + 左侧实时原件预览（PDF/图片）+ 多文件队列核对 + 待核对闭环 + 概览点击钻取 + 零原生 `alert/confirm/prompt`。
- **审美克制高级**：保留并升华「纸墨台账」的独特灵魂（暖纸、暖墨、印章红、双细线签名），去掉过度做旧和首屏浪费，达到专业工具级（Operate Mode）的扫描效率与排版秩序。

### 2.2 技术栈边界（严格遵守）
| 层级 | 边界约束 | 明确禁止 |
|---|---|---|
| 后端 | Python 3.10+ · FastAPI · stdlib `sqlite3`（WAL 模式）· Pydantic · 现有解析与导出依赖 | 不引入 ORM（SQLAlchemy 等）、不引入 Redis/Celery 等外部中间件、不改动 `data/` 目录结构 |
| 前端 | Vue 3（`<script setup>`）· Vite · `vue-router`（保持 Hash 路由以兼容服务端入口）· `lucide-vue-next` · 模块化原生 CSS（Design Tokens） | **绝不引入 Element Plus / Naive UI / Ant Design / Tailwind 重写全站**（避免圆角药丸风破坏纸墨气质）；不使用原生 `<select>`（统一 `AppSelect`） |
| 平台形态 | 桌面优先 + 移动端（≤720px）响应式 Web | 明确不做 PWA / 原生 App / Capacitor |
| 部署边界 | 本仓库仅负责代码、迁移脚本、本地 E2E 与 `npm run build` | 不登录生产服务器操作，不碰生产 `data/` |

---

## 3. 绝不乱删的功能与架构红线

以下能力与现网契约已在线上服务真实用户，重构期间**100% 保留且回归必测**：

1. **统一身份 SSO + 本地 Break-Glass 双轨认证**：
   - 保留 `/auth/login`、`/auth/callback`、`/auth/logout`、PKCE S256、签名 state cookie、code 一次性校验、`safe_next` 站内跳转白名单、`sso_entry_gate` 302 拦截与 `/?local=1` 逃生门。
   - 保留本地 `/api/auth/bootstrap`、`/api/auth/register`、`/api/auth/login`、`/api/auth/logout`、`/api/auth/change-password`。**`ID_BASE` 为空时必须与本地模式完全一致**；SSO 开启且 `ALLOW_LOCAL_LOGIN=0` 时本地登录必须返回 403。
2. **多用户隔离与安全防线**：
   - 所有业务端点必须过 `Depends(current_user)` 并按 `owner_id` 过滤，越权一律返回 `404`（非 `403`）。
   - 自助注册仅创建 `role=user`（`ALLOW_REGISTRATION=0` 可关），保留真实 IP 限速（`TRUSTED_PROXIES` + `--no-proxy-headers`）与 admin 用户管理（开户/改密/停用/删除）。
   - 附件下载/预览的 MIME 必须由 `storage.mime_of` 从存储扩展名推导，绝不信任上传者声明的 `content_type`。
   - 保留 `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy` 安全响应头。
3. **数据库前向兼容与去重核心**：
   - Schema 只做前向兼容变更（加表/加列/加索引），`schema.sql` 不写 `PRAGMA user_version`（由 `db.py` 统一管理）。
   - 保留数电票去重命门唯一索引 `ux_invoice_dedup`（含 `COALESCE(invoice_code, '')`）与跨公司同号软提醒。
   - 新增布尔列必须同步登记 `invoices.py::BOOL_FIELDS`。
4. **发票业务核心设计**：
   - **三时间口径**（开票日期 / 账期 / 上传时间）保持独立，绝不合并。
   - **两步式录入与三级解析流水线**（内容寻址去重上传 → 二维码 / PDF 文本 / 12306 铁路票解析 + 交叉校验告警 → 人工确认带「自」标记 → 入库，解析失败永不阻塞）。
   - **报销状态机**（未报销 / 报销中 / 已报销）、**替代票标记**、**待核对标记**、**按月归档 / 全部列表双视图**、**回收站（软删/恢复/彻底删除/30 天自动清扫）**、**附件孤儿 GC（7 天）**。
   - **导出能力**：纸墨风 `xlsx` 清单（含合计行 SUM 公式）+ `zip` 原件包（人话命名 + 可选 AES 加密），支持按当前筛选或按选中项导出。
   - **多公司（报销抬头）隔离切换**、**明暗双主题（纸白/夜账）**、**页脚 ICP 备案号（`鄂ICP备2026071446号-1`）**、**热备份脚本（`backup.py`）与容器部署配置（`deploy/`）**。

---

## 4. 施工规范：本地 Skills 调用与 UI/审美标准

### 4.1 必须遵循的本地 Skill 清单（统一指向 `~/.agents/skills/` 总仓）
本机全部 21 个有效 Skill 已统合至唯一本体总仓 **`~/.agents/skills/`**（总索引见 `~/.agents/skills/INDEX.md`，Claude 与 Codex 均已软链至此）。施工时按阶段精准调用以下 Skill，严禁混用冲突规范：

| 阶段 / 职责 | 必调 Skill（本体路径） | 在本项目中的具体用途 |
|---|---|---|
| **工程纪律与小步重构** | `lean-superpowers`<br>`~/.agents/skills/lean-superpowers/SKILL.md` | 中高风险重构（后端批量接口/配额、前端状态改造）的小步推进与基于证据调试 |
| **底座瘦身与清死代码** | `tidy`<br>`~/.agents/skills/tidy/SKILL.md` | Phase 1 拆分巨石 `app.css`、清理死样式（`.select`/`.orgselect`）与重复常量 |
| **Token 体系沉淀** | `design-system` + `awesome-design-md`<br>`~/.agents/skills/design-system/SKILL.md`<br>`~/code/skills/design/awesome-design-md/README.md` | 制定 `docs/DESIGN.md`：原始/语义/组件三级 Token 分层与 9 节结构 |
| **主视觉与 Operate 规范** | `impeccable`<br>`~/.agents/skills/impeccable/SKILL.md` | 生产级 Web App 主规程：以 **Operate 模式**主导，改 UI 前必读 `craft-floor` 底线 |
| **存量优化与真机截图** | `oil-ui`<br>`~/.agents/skills/oil-ui/SKILL.md` | 压紧页头让首屏即工作区、空间优先于边框、批量改动后真机截图自查 |
| **动效与交互手感** | `emil-design-eng`<br>`~/.agents/skills/emil-design-eng/SKILL.md` | 打磨弹窗入场起点、拖拽上传反馈、抽屉折叠节奏、按压/悬停微交互 |
| **界面精致度精修** | `make-interfaces-feel-better`<br>`~/.agents/skills/make-interfaces-feel-better/SKILL.md` | 逐项精修排版对齐、图标比例、边框/圆角统一性、点击热区与视觉收边 |
| **Web 无障碍与最佳实践** | `web-design-guidelines`<br>`~/.agents/skills/web-design-guidelines/SKILL.md` | 审计对比度（≥4.5:1）、键盘导航（Tab/Esc/Enter）、中文 IME 兼容与表单可访问性 |
| **交差前去 AI 味** | `de-slop`<br>`~/.agents/skills/de-slop/SKILL.md` | Phase 3 截图逐条做减法、砍掉模板装饰，把用户偏好反写进 `docs/DESIGN.md` |
| **证据验收（防口头完工）** | `prove-it`<br>`~/.agents/skills/prove-it/SKILL.md` | 每条工单交差必须附实跑命令输出或真机截图证据，杜绝“应该没问题” |

**明确不调用的本地 Skill（避免打架）**：
- `ui-styling`（绑定 shadcn/ui + Tailwind，违背本项目“无组件库、纯纸墨 Token”技术红线）
- `huashu-design`（面向独立 HTML 原型/PPT/宣传图，明确不适用于带后端的 Vue 生产系统）
- `banner-design` / `brand` / `design`（偏营销物料与品牌宣传，非工具型台账场景）

### 4.2 UI 与审美风格要求（现代纸墨台账 2.0）
核心理念：**保留“纸墨台账”的东方文书骨相，用现代工具软件的精密排版与克制留白去执行。**

1. **配色系统（双主题语义 Token，全部走 CSS 变量，禁止硬编码色值）**：
   - **纸白（Light）**：画布 `--paper: #F5EFE0`（干净纯色，**移除 `repeating-linear-gradient` 网格噪点**）；主表面 `--surface: #FBF8F0`；次级浮层/表头底 `--surface-alt: #F0E8D5`；主墨 `--ink: #1F1B16`；次墨 `--ink-2: #685E4C`（确保与 `--paper`/`--surface` 对比度 ≥ 4.5:1）；发丝线 `--line: #DCD2BC`；悬停 `--hover: #EDE4CE`。
   - **夜账（Dark）**：画布 `--paper: #171511`；主表面 `--surface: #201D17`；次级表面 `--surface-alt: #27231B`；主墨 `--ink: #ECE4D2`；次墨 `--ink-2: #A0947E`；发丝线 `--line: #393226`；悬停 `--hover: #2A251C`。
   - **强调色纪律（印章红 `--seal: #A5382E` / 暗色 `#D15B53`）**：**只用于 7 处约定位置**——主 CTA 按钮、危险操作悬停/告警、替代票「替」标、待核对标识/提示、当前激活导航/视图下划线、当前分页码、选中行/下拉当前项左侧印记。严禁泛滥。
   - **语义状态色**：未报销（淡墨空心圈）、报销中（靛青 `--doing`）、已报销（灰绿 `--ok`）。
2. **排版与字号规范**：
   - **字体三分工**：品牌/标题/账簿月头/表头 = 宋体衬线（`--serif`）；正文/表单/按钮 = 现代无衬线（`--sans`）；号码/金额/日期/税号/页码 = 等宽 + `font-variant-numeric: tabular-nums`（`--mono`）。
   - **可读性底线**：正文 ≥ 14px，辅助标签 ≥ 12px，移动端输入框 ≥ 16px（防 iOS 自动缩放）。
   - 标题上方留白大于下方留白；去掉无意义的英文副标题堆砌与冗余装饰线。
3. **布局、首屏与留白原则**：
   - **收紧顶部导航（Header）**：将现有 190px 三层报头压缩为**紧凑双行或单行高效顶栏（≤ 88px）**：左侧品牌印记 + 导航链接（概览 / 发票 / 回收站 / 设置），右侧公司切换器 + 精简状态摘要（待核对红点入口）+ 账号与明暗切换；确保 1440×900 笔记本首屏直接露出完整的筛选栏与至少 8–10 行台账数据。
   - **空间先于边框**：同组信息靠间距聚拢，减少盒子套盒子；保留**双细线 `3px double var(--ink)`** 作为唯一签名元素（用于表头底边、合计条顶边、弹窗顶底边、收起的月抽屉底边）。
   - **中屏自适应（721px–1180px）**：台账表格取消死板的绝对像素列宽，改用合理 `min-width` + 弹性列 + 必要时横向平滑滚动容器，禁止文字硬裁切或错位。
4. **组件与微交互风格**：
   - **圆角与层次**：全站统一克制圆角（控件/卡片 `4px`，小徽章 `2px`），**无渐变、无花哨阴影**；仅浮层（弹窗/下拉/Toast）使用极轻的暖墨自然投影（带偏移与柔和模糊，禁止无偏移发光光晕）。
   - **全自研轻量交互组件**：用纸墨风 `Toast`、`ConfirmDialog`（含危险态）、`PasswordDialog`（密文输入，用于改密与加密 zip）彻底替代所有原生 `alert/confirm/prompt`。
   - **浏览器表面统一**：定制 `::selection`（暖纸印章淡红或暖墨反色）、细滚动条、`focus-visible` 清晰焦点环、平滑的弹窗入场与抽屉折叠过渡（遵循 exponential ease-out，克制不拖沓）。
   - **完整状态机**：所有数据视图与按钮必须具备 `loading`（骨架/旋转态）、`empty`（带明确行动引导）、`error`（明确原因与重试）、`disabled` 四态。

---

## 5. 验收门禁（Definition of Done）

重构每个里程碑完成后必须满足：
1. **后端回归全绿**：现有 E2E 五件套（或迁移后的 `pytest` 套件）100% 通过，新增 API 有对应覆盖。
2. **前端构建与零告警**：`cd web && npm run build` 成功，控制台无运行时 Error/Warning。
3. **视觉与交互真机抽检**：参照 `oil-ui` / `impeccable` 要求，对桌面端（1440px）、中屏（1024px）、移动端（390px）及明/暗两套主题逐页截屏核查，确保无横向溢出、对比度达标、主流程闭环可用。
4. **现网红线复核**：验证 `ID_BASE` 留空本地模式正常、SSO 路径未破坏、页脚备案号保留、数据库迁移前向兼容。
