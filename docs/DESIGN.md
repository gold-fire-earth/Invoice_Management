# 发票盒（Invoice Ledger）设计规范 · DESIGN.md

> 版本：现代纸墨台账 2.0（Modern Paper-Ink Ledger 2.0）｜生效日期：2026-12-17
> 定位：所有前端重构与视觉精修的唯一设计事实源（配合 `docs/SPEC.md` 与 `AGENTS.md` 使用）。
> 遵循标准：9 节 `awesome-design-md` 结构 + `impeccable/craft-floor.md`（Operate 模式主导）。

---

## 1. Visual Theme & Atmosphere（视觉气质与空间定位）

- **核心隐喻**：**现代纸墨台账（Operate Mode）**——保留东方文书账簿的克制骨相（暖纸、暖墨、印章红、双细线签名），用当代专业金融/财务工具的精密排版、高信噪比与明确留白去执行。
- **气质关键词**：干净（Clean Paper）、秩序（Tabular Precision）、克制（Restrained Accent）、诚实（Material Honesty）。
- **彻底摒弃**：
  - 去掉 1.0 版 `body` 上的 `repeating-linear-gradient` 网格噪点（减少高分屏数字扫描干扰）。
  - 去掉 190px 复古三层大报头，收紧为 ≤88px 的高效工具顶栏，让 **1440×900 首屏直接露出完整筛选栏 + 8–10 行台账数据**。
  - 绝不引入 Element Plus / Naive UI / Ant Design / Tailwind，不出现圆角药丸大卡片、渐变色文字、装饰性毛玻璃、无偏移发光阴影或假线条占位图（`.docface`）。
- **唯一签名装饰元素**：**双细线 `3px double var(--ink)`**，仅用于 4 处结构边界：台账表头底边、合计条顶边、弹窗/下拉框顶沿（弹窗含底沿）、收起的月抽屉底边。

---

## 2. Color Palette & Roles（双主题色板与对比度校验）

全部颜色必须通过 `web/src/styles/tokens.css` 中的 CSS 自定义属性引用，**严禁在业务样式或组件内硬编码色值**。所有正文、辅助字、语义色在对应背景上均已通过 WCAG 2.1 AA（≥4.5:1）计算校验。

### 2.1 纸白主题（Light · 默认 `:root`）

| Token | Hex / Value | 角色与用途 | 对比度校验 |
|---|---|---|---|
| `--paper` | `#F5EFE0` | 主画布（页面底色，纯色无噪点） | 基准画布 |
| `--surface` | `#FBF8F0` | 主表面（台账表、弹窗、卡片、输入框底） | 基准表面 |
| `--surface-alt` | `#F0E8D5` | 次级表面（表头辅底、分组头、提示条） | 基准辅面 |
| `--hover` | `#EDE4CE` | 交互悬停态（表格行、按钮、菜单项） | 基准悬停 |
| `--ink` | `#1F1B16` | 主墨（主标题、正文、金额、核心边框） | on `--paper` 14.92:1 / on `--surface` 16.13:1 |
| `--ink-2` | `#685E4C` | 次墨（标签、次要信息、占位符、图标） | on `--paper` 5.56:1 / on `--surface` 6.01:1 / on `--hover` 5.04:1 |
| `--line` | `#DCD2BC` | 发丝线（行分隔、输入框默认边框） | 非文本分隔线 |
| `--line-strong` | `#B8AC94` | 悬停/聚焦前过渡边框 | 非文本边界 |
| `--seal` | `#A5382E` | 印章红（文本、图标、边框、下划线强调） | on `--paper` 5.71:1 / on `--surface` 6.17:1 / on `--hover` 5.18:1 |
| `--seal-bg` | `#A5382E` | 主 CTA 填充底色 | `#FBF8F0` on `--seal-bg` = **6.17:1** |
| `--seal-bg-hover` | `#8C2E26` | 主 CTA 悬停填充底色 | `#FBF8F0` on `--seal-bg-hover` = **7.64:1** |
| `--seal-on` | `#FBF8F0` | 印章红按钮上的文字色 | 见上 |
| `--seal-soft` | `rgba(165, 56, 46, 0.09)` | 报错条、选中提示、`::selection` 淡红底 | 轻染色表面 |
| `--doing` | `#2F4E6E` | 语义色：报销中（靛青） | on `--surface` 8.12:1 / on `--hover` 6.81:1 |
| `--ok` | `#4A6B4F` | 语义色：已报销（灰绿） | on `--surface` 5.64:1 / on `--hover` 4.73:1 |
| `--backdrop` | `rgba(31, 27, 22, 0.36)` | 弹窗遮罩层 | 暖墨半透 |
| `--shadow-pop` | `0 8px 24px rgba(31, 27, 22, 0.14)` | 浮层投影（弹窗/下拉/Toast 专用） | 带垂直偏移柔和模糊 |

### 2.2 夜账主题（Dark · `html[data-theme="dark"]`）

> 关键校验修正：夜账模式下将**印章红文本色**（`--seal: #E0756D`）与**主按钮填充色**（`--seal-bg: #B54036`）解耦，保证无论文字落在暗色表面还是浅字落在按钮上，均严格 ≥4.5:1。

| Token | Hex / Value | 角色与用途 | 对比度校验 |
|---|---|---|---|
| `--paper` | `#171511` | 主画布 | 基准画布 |
| `--surface` | `#201D17` | 主表面 | 基准表面 |
| `--surface-alt` | `#27231B` | 次级表面 | 基准辅面 |
| `--hover` | `#2A251C` | 交互悬停态 | 基准悬停 |
| `--ink` | `#ECE4D2` | 主墨 | on `--paper` 14.41:1 / on `--surface` 13.28:1 |
| `--ink-2` | `#A0947E` | 次墨 | on `--paper` 6.11:1 / on `--surface` 5.63:1 / on `--hover` 5.10:1 |
| `--line` | `#393226` | 发丝线 | 非文本分隔线 |
| `--line-strong` | `#52493A` | 悬停过渡边框 | 非文本边界 |
| `--seal` | `#E0756D` | 印章红（文本、图标、边框、下划线强调） | on `--paper` 6.02:1 / on `--surface` 5.55:1 / on `--hover` 5.03:1 |
| `--seal-bg` | `#B54036` | 主 CTA 填充底色 | `#FBF8F0` on `--seal-bg` = **5.27:1** |
| `--seal-bg-hover` | `#C74B40` | 主 CTA 悬停填充底色 | `#FBF8F0` on `--seal-bg-hover` = **4.56:1** |
| `--seal-on` | `#FBF8F0` | 印章红按钮上的文字色 | 见上 |
| `--seal-soft` | `rgba(224, 117, 109, 0.14)` | 报错条、`::selection` 淡红底 | 轻染色表面 |
| `--doing` | `#8FB0DE` | 语义色：报销中（亮靛青） | on `--surface` 7.55:1 / on `--hover` 6.84:1 |
| `--ok` | `#8FBF9A` | 语义色：已报销（亮灰绿） | on `--surface` 8.07:1 / on `--hover` 7.31:1 |
| `--backdrop` | `rgba(10, 9, 7, 0.62)` | 弹窗遮罩层 | 暗墨半透 |
| `--shadow-pop` | `0 10px 28px rgba(0, 0, 0, 0.45)` | 浮层投影 | 带垂直偏移柔和模糊 |

### 2.3 印章红 7 处白名单（严禁超范围使用）

印章红（`--seal` / `--seal-bg`）是全站唯一高视觉权重强调色，**仅允许出现在以下 7 处**：
1. **主 CTA 按钮**（如「录入发票」「确认存入」「保存」）。
2. **危险操作悬停与告警提示**（删除按钮危险态、错误横幅、跨公司同号警示、危险确认弹窗主按钮）。
3. **替代票「替」方标**（`.tag.sub`）。
4. **「待核对」标识与顶栏待核对红点/数字入口**。
5. **当前激活导航与视图切换底边线**（顶栏导航 `router-link-active`、按月/全部切换 `.vt.active`）。
6. **当前分页码**（`.pager button.cur`）。
7. **选中行 / 下拉当前项左侧印记**（`2px` 印章红左缘标记）。

---

## 3. Typography Rules（字体分工与字号层级）

### 3.1 字体族 Token
```css
--serif: "Songti SC", "Noto Serif SC", "STSong", "SimSun", serif;
--sans:  -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
--mono:  "SF Mono", ui-monospace, "Menlo", "Consolas", monospace;
```
- **严格三分工**：
  - `--serif`（宋体衬线）：品牌名、页面标题、弹窗标题、月账簿分组头、表头、表单标签。
  - `--sans`（现代无衬线）：正文字段、销售方名称、备注、按钮文案、Toast/弹窗说明、下拉选项。
  - `--mono`（等宽 + `font-variant-numeric: tabular-nums`）：**仅用于真实数据与测量值**——发票号码/代码、金额、日期/账期、税号、页码、文件大小、配额进度。严禁把等宽字体当作装饰标签滥用。

### 3.2 字号与字重标尺

| 层级 | 字体族 | 字号 / 行高 | 字重 | 字距 | 适用场景 |
|---|---|---|---|---|---|
| 品牌印记（顶栏） | `--serif` | `18px / 1.2` | `900` | `0.2em` | 顶栏左侧「发票盒」 |
| 页面主标题 `h1` | `--serif` | `22px / 1.25` | `900` | `0.08em` | 各页顶行标题（禁止加无意义英文副标或 kicker） |
| 弹窗/分区标题 `h2`/`h3` | `--serif` | `16px–18px / 1.3` | `700–900` | `0.1em` | 弹窗头、月分组头、概览卡片标题 |
| 核心统计大数 | `--mono` | `28px–32px / 1.1` | `600` | `-0.02em` | 概览总金额（`tabular-nums`） |
| 正文与表格单元格 | `--sans` | `14px / 1.5` | `400` | `0` | 桌面端正文底线 **≥14px** |
| 控件与表单输入 | `--sans` / `--mono` | `13.5px–14px / 1.4` | `400` | `0` | 移动端输入框强制 **16px**（防 iOS 自动缩放） |
| 表头与辅助标签 | `--serif` / `--sans` | `12px–13px / 1.4` | `600–700` | `0.06em` | 辅助文字底线 **≥12px**（仅页脚备案号可用 `11.5px`） |

---

## 4. Component Stylings（核心组件与完整状态机）

所有交互控件必须显式实现五态：`default` / `hover` / `focus-visible` / `disabled` / `loading`（数据视图额外提供 `empty` 与 `error`）。

### 4.1 按钮（`.btn` & `.iconbtn`）
- **尺寸**：标准高度 `34px`（水平内边距 `14px`，圆角 `4px`）；小号 `.btn.sm` 高度 `28px`；图标按钮 `.iconbtn` `32×32px`（移动端触控目标扩至 `38–44px`）。
- **变体**：
  - `primary`：`--seal-bg` 底 + `--seal-on` 字 + `--seal-bg` 边框；hover 切换 `--seal-bg-hover`；提交中显示行内 spinner 并 `disabled` 防连点。
  - `default`：`--surface` 底 + `--ink` 字 + `1px solid var(--ink)` 边框；hover 切 `--hover`。
  - `danger`：`--surface` 底 + `--seal` 字 + `1px solid var(--seal)` 边框；hover 切 `--seal-soft`。
  - `plain`：透明底无边框 + `--ink-2` 字；hover 切 `--hover` + `--ink` 字。

### 4.2 输入框与自绘下拉（`AppSelect`）
- 高度统一 `34px`，圆角 `4px`，默认 `1px solid var(--line)`，底色 `--surface`；hover 边框切 `--line-strong`；focus 边框切 `var(--ink)`（无外发光）。
- **严禁原生 `<select>`**，所有下拉统一使用 `AppSelect`：弹层遵循 `1px solid var(--ink)` + `border-top: 3px double var(--ink)` + `--shadow-pop`；当前项用左侧 `2px solid var(--seal)` 标记。
- 搜索框内置前置放大镜图标与有值时的**一键清空按钮**，支持防抖与中文 IME 组合输入保护（`compositionstart`/`compositionend` 期间不触发回车提交）。

### 4.3 纸墨风全局反馈组件（零原生 `alert` / `confirm` / `prompt`）
- **`ToastHost`**：右上角（移动端顶部居中）堆叠，白底/暗表面 + `1px solid var(--ink)` + `--shadow-pop` + 图标区分 `info` / `success(--ok)` / `warning(--seal)` / `error(--seal)`，3–4 秒自动消隐且支持手动关闭。
- **`ConfirmDialog`**：轻量模态框（宽 `420px`），顶底双细线；危险操作（删除/彻底删除）确认按钮切 `danger`/`primary` 印章红态；支持 `Esc` 取消、`Enter` 确认。
- **`PasswordDialog`**：用于加密 zip 密码与账号改密/重置，强制 `type="password"` 密文输入并带眼睛图标显隐切换，绝不明文暴露密码。

### 4.4 台账表格与徽章
- 桌面行高 `46px`，悬停行底色 `--hover`；选中行底色 `--hover` + 首列左缘 `2px` 印章红印记。
- **行内操作按钮（`.rowact`）**：桌面端默认低存在感常驻（`opacity: 0.45`）而非彻底隐藏（`opacity: 0`），行 hover / focus-within 时升至 `opacity: 1`，降低发现成本；触屏端始终 `opacity: 1`。
- **徽章规范**：圆角 `2px`；类型方标 `22×22px` 细墨框；替代票「替」标印章红框；「待核对」轻标签使用 `--seal-soft` 底 + `--seal` 文字 + `1px solid var(--seal)` 细边；报销状态采用 `7px` 圆点 + 文字（未报销空心圈 / 报销中 `--doing` / 已报销 `--ok`）。

### 4.5 浏览器表面样式（Browser Surfaces · `tokens.css` 全局必配）
- **`::selection`**：`background: var(--seal-soft); color: var(--ink);`
- **光标 `caret-color`**：`var(--seal)`（表单输入框中一眼可辨）
- **焦点环 `:focus-visible`**：`outline: 2px solid var(--ink); outline-offset: 2px;`（键盘可达，鼠标点击不乱闪）
- **下划线**：`text-underline-offset: 3px; text-decoration-thickness: 1px;`
- **自定义细滚动条**：宽 `8px`，轨道透明，滑块 `var(--line)`（hover 切 `var(--line-strong)`），兼顾 `scrollbar-width: thin` 与 `::-webkit-scrollbar`。
- **表格数字**：全局 `.mono` 与所有金额/日期/统计数字强制 `font-variant-numeric: tabular-nums`。

---

## 5. Layout Principles（布局、顶栏与留白标尺）

- **版心容器**：`max-width: 1240px; margin: 0 auto; padding: 20px 28px 56px;`（移动端 `14px` 左右边距）。
- **间距标尺（4px 基准）**：`4px`（微元素内距）、`8px`（紧凑控件组）、`12px`（表单行/筛选控件间距）、`16px`（卡片内边距/区块内距）、`24px`（独立功能区块分隔）、`32px`（页面顶部/大模块留白）。
- **标题留白法则**：**标题上方留白始终大于下方留白**（例如分节标题 `margin-top: 24px; margin-bottom: 10px`），靠间距而非多余边框表达分组。
- **紧凑顶栏（已由用户视觉锚定为方案 A：单行 56px）**：
  - 单行主栏（高度 `56px`，桌面端不再保留次级日期/公司双行），底边 `1px solid var(--line)`，将最大垂直空间留给首屏筛选栏与台账数据。
  - 左侧：品牌印记（「票」字印章方框 +「发票盒」）+ 主导航（概览 / 发票 / 回收站 / 设置）。
  - 右侧：公司切换器（`AppSelect` 紧凑态）+ 待核对红点入口（有待核对时印章红轻胶囊高亮，点击直达 `/invoices?needs_review=true`）+ 明暗切换 + 用户菜单。
- **台账行密度（已由用户视觉锚定为标准 46px）**：桌面端保持 `46px` 标准行高，兼顾扫描效率与纸墨呼吸感。
- **空间先于边框**：避免“盒子套盒子”（例如卡片内部再套带边框的子卡片）；概览页与设置页用分隔线与对齐节奏组织内容。

---

## 6. Depth, Elevation & Motion（层级与微动效）

- **扁平为主，投影只给真浮层**：
  - Level 0（画布）：`--paper`，无边框无投影。
  - Level 1（工作表面）：`--surface` + `1px solid var(--line)`，**零投影**（避免 1px 边框 + 宽模糊阴影的“幽灵卡片”）。
  - Level 2（交互浮层：弹窗 / `AppSelect` 下拉 / `Toast`）：`--surface` + `1px solid var(--ink)` + `--shadow-pop`（带明确 Y 轴偏移与柔和模糊）。
- **动效纪律（克制且跟手）**：
  - 统一缓动曲线：`--ease-out: cubic-bezier(0.16, 1, 0.3, 1)`（exponential ease-out）。
  - 时长：微交互（hover/border/color）`120ms`；下拉/Toast 入场 `150ms`；弹窗入场 `180ms`（轻位移 `6px` + 透明度过渡，从可见态起跳不拖沓）；月抽屉图标旋转 `140ms`。
  - 尊重系统无障碍偏好：`@media (prefers-reduced-motion: reduce)` 下关闭所有位移与过渡动画。

---

## 7. Do's and Don'ts（设计护栏）

### Do（必须做到）
- 保持所有页面（概览 / 台账 / 回收站 / 设置 / 登录）与弹窗 100% 共享同一套 Token。
- 所有空态（无发票、筛选无结果、回收站为空）给出**人话说明 + 明确行动按钮**（如「重置筛选」「录入第一张发票」）。
- 所有异步请求有柔和加载态（骨架行或按钮 spinner），禁止白屏闪烁。
- 保留页脚 ICP 备案号（`鄂ICP备2026071446号-1`），低对比克制呈现但不得删除。

### Don't（明确禁止）
- **禁止**在 `body` 或卡片上添加背景网格纹、噪点渐变、装饰性斜线。
- **禁止**使用浏览器原生 `alert()` / `confirm()` / `prompt()` / `<select>`。
- **禁止**在非白名单的 7 处之外滥用印章红（例如不要把普通统计卡片标题、普通徽章全涂红）。
- **禁止**在标题上方添加无意义的英文 kicker / eyebrow 或序号装饰（如 `01 / LEDGER`）。
- **禁止**用硬编码 `<col width="xxxpx">` 锁死表格总宽导致 721px–1180px 窗口裁切。
- **禁止**用假线条 `.docface` 充当附件预览；无法预览的格式（如 OFD）必须诚实提示并提供下载按钮。

---

## 8. Responsive Behavior（三档响应式规则）

| 断档 | 视口宽度 | 布局与交互策略 |
|---|---|---|
| **宽桌面** | `≥ 1181px` | 完整顶栏单行展示；台账表格弹性列宽无需横向滚动；录入弹窗双栏（左原件预览 `380px–420px` + 右表单核对）。 |
| **中屏 / 窄桌面** | `721px – 1180px` | 顶栏适当收紧间距；台账表格包裹横向平滑滚动容器（`.table-scroll`），关键列设合理 `min-width`，**绝不裁切或挤压文字**；录入弹窗按空间自动保持双栏或切紧凑双栏。 |
| **移动端** | `≤ 720px` | 顶栏折为两行紧凑布局（品牌+工具 / 导航+公司）；台账表格折为**票据卡片**（保留备注预览/点击展开详情入口）；筛选区两列网格 + 搜索独占一行；输入框字号强制 `16px`；主要点击热区 `≥ 44px`；弹窗转为全屏 sheet（含 `env(safe-area-inset-bottom)` 适配）。 |

---

## 9. Agent Prompt Guide（给施工 Agent 的速查指南）

### 9.1 CSS 模块化目录（供 `T1.6` 执行）
将原有 `web/src/app.css` 拆分为 `web/src/styles/` 下 6 个文件，在 `web/src/main.js` 按此顺序引入：
1. `tokens.css`：`:root` 与 `html[data-theme="dark"]` 全部变量 + 浏览器表面样式（`::selection`、`caret-color`、滚动条、`:focus-visible`、`prefers-reduced-motion`）。
2. `base.css`：Reset、字体默认、`.mono`、`button` 基础行为。
3. `layout.css`：紧凑顶栏（≤88px）、`.page` 容器、`.page-head`、页脚 `.site-foot`。
4. `components.css`：按钮、输入框、搜索框、`AppSelect`、复选框、徽章、弹窗、`ToastHost`、`ConfirmDialog`、`PasswordDialog`、`FilePreviewer`、骨架屏/空态。
5. `pages.css`：台账表格、月抽屉、合计条/分页、概览对账单、设置页、登录页。
6. `responsive.css`：`721px–1180px` 中屏规则与 `≤720px` / `≤380px` 移动端规则。

### 9.2 施工自检 5 问（每次改完 UI 必查）
1. 有没有硬编码色值或背景网格噪点？（全部走 `tokens.css`）
2. 印章红是否严格控制在 7 处白名单内？夜账模式下按钮和文字对比度是否清晰？
3. 是否消除了原生 `alert/confirm/prompt/<select>`？
4. 1440px / 1024px / 390px 三个宽度下有没有文字裁切、横向溢出或按钮换行错位？
5. 加载态、空态、报错态、禁用态是否都已覆盖？
