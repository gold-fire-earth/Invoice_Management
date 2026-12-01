---
tags: [技术归档, API]
---

# API 设计

全部 JSON over HTTP，挂在 `/api` 前缀下。**v2 起全部业务端点需会话**（`fapiao_session` httpOnly cookie）；未登录一律 `401`，前端收到非 auth 端点的 401 自动跳 `#/login`。数据按 owner 隔离，越权资源返回 404（不泄露存在性）。

通用安全约定（2026-11-20 加固）：
- 响应带 `X-Content-Type-Options: nosniff` / `X-Frame-Options: DENY` / `Referrer-Policy: same-origin`
- **附件 MIME 一律从存储扩展名白名单推导**（`storage.mime_of`），不信任上传者声明的 content_type——防 SVG 谎报内联渲染的存储型 XSS
- `POST /api/invoices` 响应可带 `warnings: []`：跨公司同号提醒（已入库，仅提示不阻断）
- parse 结果带 `warnings: []`：勾稽不平 / 号码位数异常 / 二维码与票面文本冲突

## 认证端点（免会话）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/auth/status` | `{user, needs_bootstrap, allow_registration, allow_local_login, sso:{enabled,login_url,logout_url}}`——前端启动问一次 |
| POST | `/api/auth/*` | login / register / bootstrap 在 SSO 开启且 `ALLOW_LOCAL_LOGIN=0` 时一律 `403 {"detail":"请使用统一通行证登录"}`（break-glass 保留） |
| POST | `/api/auth/bootstrap` | 首个管理员（仅当无用户时），**认领存量无主数据** |
| POST | `/api/auth/register` | 自助注册 `{username,password}` → 201 + 建会话；只建 `role=user`；关闭时 403，重名 409，限速 429 |
| POST | `/api/auth/login` | 限速：同 (IP,用户名) 5 错锁 5 分钟（429） |
| POST | `/api/auth/logout` | 销会话 + 清 cookie |
| POST | `/api/auth/change-password` | 验旧密；其他会话全踢、当前保留 |

## 统一身份路由（根路径，非 /api）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/auth/login?next=/` | 生成 state + PKCE，种 120 秒 HttpOnly 临时 cookie，302 到身份服务 `/authorize`；`next` 只接受站内相对路径 |
| GET | `/auth/callback?code=&state=` | 校验 state（不符 400 且不建会话）→ 换令牌 → `/api/me` → 按 `sub` upsert → 建本地会话 → 302 回 `next`；失败渲染中文错误页（可重试），不 500 白屏 |
| GET | `/auth/logout` | 服务端销毁本地会话 → 302 到 `{ID_BASE}/logout?post_logout_redirect_uri=…`；SSO 关闭时回 `/#/login` |

SSO 关闭（`ID_BASE` 为空）时以上路由返回 404，应用行为与本地登录模式完全一致。

## 用户管理（仅 admin，`/api/admin/users`）

GET 列表（带 company_count）/ POST 开户（role: admin|user）/ PATCH（重置密码、停用=立即踢下线、改角色；最后一个启用中的 admin 不能降级/停用/删除）/ DELETE（不能删自己；名下有公司不能删）。

## 业务端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 存活检查 |
| GET/POST | `/api/companies` | 列表（带 invoice_count）/ 新建（**同用户内**同名 409） |
| PATCH/DELETE | `/api/companies/{id}` | 改 / 删（有名下发票 409） |
| GET | `/api/invoices` | 列表：筛选+搜索+分页 |
| POST | `/api/invoices` | 录入（可带 file_ids） |
| POST | `/api/invoices/parse` | 解析（不写库） |
| GET/PATCH | `/api/invoices/{id}` | 详情（含 files）/ 局部更新 |
| DELETE | `/api/invoices/{id}` | 软删除；`?purge=true` 彻底删除 |
| POST | `/api/invoices/{id}/restore` | 回收站恢复 |
| POST | `/api/files/upload` | multipart 多文件上传 |
| GET | `/api/files/{id}/download` | 下载（attachment，带原始文件名） |
| GET | `/api/files/{id}/preview` | 内联预览 |
| GET | `/api/stats` | 概览聚合 |
| GET | `/api/export` | 导出：清单 xlsx / 原件包 zip |

## GET /api/invoices 查询参数

`company_id` · `month`（开票月 YYYY-MM，按 `substr(issue_date,1,7)`）· `period`（账期 YYYY-MM）· `type` · `status`（报销状态）· `substitute`（true/false）· `q`（号码/销售方/备注 LIKE + **金额精确**：能 parse 成 float 时 `ABS(total_amount-?)<0.005`）· `trashed`（true 只看回收站）· `page`/`page_size`（默认 20，上限 200）

响应：`{items:[{...invoice字段, files:[{id,sha256,original_name,mime,size}]}], total, page, page_size}`
排序：`COALESCE(issue_date, created_at) DESC, id DESC`

## POST /api/invoices/parse 契约

请求 `{file_ids:[int]}`；响应 `{results:[{file_id, parsed:{...}}]}`。parsed 字段与 InvoiceIn 对齐 + `ok`（是否带出核心字段）+ `source`（qr/text/railway/qr+text/null）。**解析失败= 全空字段 + needs_review，不是错误**。逐文件独立降级，一个失败不影响其他。

## 错误约定

- 同号重复（POST/PATCH）：`409 {"detail":{"message":"同号发票已存在","existing_id":N}}`——前端用 existing_id 可跳转
- 附件挂靠失败：`404 "附件 N 不存在或已归属其他发票"`（已归属的附件不能再挂第二张）
- 注册：`403` 未开放注册（`ALLOW_REGISTRATION=0`）；`409` 用户名已被占用；`429` 同一真实 IP 一小时内超过 20 次（`REGISTER_LIMIT_PER_HOUR` 可调）
- 枚举校验：`422`，type/status 白名单见 `INVOICE_TYPES`/`REIMBURSE_STATUSES`

## GET /api/export

参数 = 列表筛选全集（company_id/month/period/type/status/substitute/q）+ `format=xlsx|zip`；或 `ids=1,2,3`（「导出选中」，此时忽略筛选）；zip 专用 `password`（AES 加密，财务收包常要求）。上限 5000 行护栏。

- **xlsx**：纸墨风清单——宋体表头压双细线、发丝线行、合计行双线上边 + `=SUM()` 公式、无网格线、冻结表头；标题带公司名
- **zip**：`发票清单.xlsx` + `原件/日期_销售方_金额_号码.ext`（人话命名，重名自动加 (2)；附件缺失时跳过不报错）；`password` 时 pyzipper AES（WinZip 9 兼容）
- 响应 `Content-Disposition: attachment; filename*=UTF-8''…`（RFC 5987 中文文件名）
- 空结果不报错：xlsx 空表、zip 仅清单

## /api/stats 响应形状

```json
{
  "month": "2026-11",
  "total": {"count": 75, "amount": 10815.9},
  "substitute": {"count": 4, "amount": 230.2},
  "needs_review": 1,
  "reimbursement": [{"status": "未报销", "count": 14, "amount": 2102.0}, ...],
  "types": [{"type": "普票", "count": 39, "amount": 6812.0}, ...],
  "month_breakdown": {
    "by_issue_date": {"count": 7, "amount": 917.77},
    "by_billing_period": {...}, "by_upload": {...}
  }
}
```

金额一律 `ROUND(x,2)`。month 缺省取当月。
