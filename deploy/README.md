# 部署指南

两种故事，同一个镜像。**共同点：数据全在挂载的 `/data` 卷里（invoice.db + files/），备份单元就是它。**

> **职责边界**：本文是**部署侧**操作手册。服务器上的 agent 只做 `git pull` + Caddy/网关配置 + 重建重启 + 健康检查；功能与代码改动只在开发侧（本仓库）进行。完整分工与红线见 [../obsidian-notes/开发指南.md](../obsidian-notes/开发指南.md)。
>
> **现网（2026-12-01）**：线上入口由 `/srv/edge` 统一网关接管，本目录 `Caddyfile` 仅为单项目自托管模板；改线上路由请改网关配置，不要直接套用本文件。

## 故事二 · 自托管（最简，先试这个）

单容器，HTTP 直出，适合自己跑在家里/NAS/内网，或套你自己的反代：

```bash
cd 发票管理
docker build -f deploy/Dockerfile -t fapiao .
docker run -d --name fapiao -p 8080:8000 -v ./data:/data --restart unless-stopped fapiao
```

打开 http://服务器IP:8080 → 初始化管理员 → 之后任何人可在登录页**自助注册**（默认开放；`ALLOW_REGISTRATION=0` 关闭后改由设置页开账号）。
数据在宿主机 `./data/`，`docker rm` 不会丢。

## 故事一 · 一台云服务器多账号（自动 HTTPS）

需要：一台有公网 IP 的服务器、一个域名的 A 记录指向它、装好 Docker。

```bash
git clone <你的仓库> 发票管理 && cd 发票管理/deploy
vim Caddyfile          # 把 fapiao.example.com 改成你的域名
docker compose up -d --build
```

Caddy 会自动签发 Let's Encrypt 证书并续期。80/443 防火墙记得放行。

## 环境变量（应用容器）

| 变量 | 默认 | 说明 |
|---|---|---|
| `INVOICE_DATA_DIR` | `/data`（compose 已设） | 数据目录，卷挂载点 |
| `ALLOW_REGISTRATION` | `1` | `0` 关闭自助注册，只能 admin 开户 |
| `REGISTER_LIMIT_PER_HOUR` | `20` | 同一真实 IP 每小时注册上限 |
| `TRUSTED_PROXIES` | 本机 + RFC1918 网段 | 哪些直连对端可采信 `X-Forwarded-For`；反代不在这些网段时按实际配置；空串 = 完全不信任 |
| `ID_BASE` | 空 | 统一身份地址；**空 = SSO 关闭，行为与本地登录模式一致** |
| `ID_CLIENT_ID` | `fapiaohe` | 身份服务注册的客户端 id |
| `ID_CLIENT_SECRET` | 空 | **只进服务端**；不要写进任何前端文件或日志 |
| `ID_REDIRECT_URI` | 空 | 必须与身份服务注册值逐字一致（含协议/域名/路径） |
| `ALLOW_LOCAL_LOGIN` | `1` | SSO 开启时保留本地密码登录（break-glass）；`0` = 本地登录 403 |
| `MAX_UPLOAD_MB` | `20` | 单个附件上传上限（MB），`0` 表示不限；超限返回 413 且不落盘 |
| `USER_STORAGE_QUOTA_MB` | `500` | 单用户附件总配额（MB），`0` 表示不限；超限返回 413 且不落盘 |
| `TZ` | `Asia/Shanghai` | 台账时间口径 |

> 镜像 CMD 带 `--no-proxy-headers`：真实客户端 IP 由应用层统一解析，**不要**再用 uvicorn 的 `--forwarded-allow-ips` 双管，否则两层逻辑会打架（见 `obsidian-notes/踩坑记录.md` #10）。

## 统一身份（SSO）

```bash
cp deploy/.env.example deploy/.env   # 填 ID_CLIENT_SECRET 等；.env 已被 gitignore
docker compose up -d --build
```

- `ID_BASE` 留空 = **SSO 关闭**，应用行为与原来完全一致（本地账号照常）
- `ID_REDIRECT_URI` 必须和身份服务注册值**逐字一致**，否则回调会被拒
- 本地登录是 break-glass：`ALLOW_LOCAL_LOGIN=1`（默认）时仍可用，入口是 `/?local=1#/login`；**不要删这条退路**
- 网关必须原样转发 `/auth/*` 与 `/api/*`（不重写路径），回调才能落到应用
- 登出会销毁本地会话并 302 到 `{ID_BASE}/logout`
- 认证审计在 `auth_event` 表（sub / IP / UA / 结果）

## 备份（夜备建议）

容器内热备（产物落在 data/backups/，跟着卷走）：

```bash
docker exec fapiao python backup.py            # 故事二
docker compose exec app python backup.py       # 故事一
```

cron 每天 3 点（宿主机 crontab -e）：

```
0 3 * * * cd /opt/发票管理/deploy && docker compose exec -T app python backup.py
```

**上云/异地前先加密**（发票含个人信息与税号）：

```bash
# 方案 A：restic（推荐，增量 + 加密 + 支持对象存储）
restic -r s3:https://<endpoint>/<bucket> backup data/backups/

# 方案 B：openssl 单文件加密
openssl enc -aes-256-cbc -pbkdf2 -in backup-xxx.tar.gz -out backup-xxx.tar.gz.enc
```

## 升级

```bash
git pull
docker compose up -d --build     # 或 docker build + docker rm/run
```

SQLite 结构变更由启动时的增量迁移自动完成（v1→v2 已验证）；升级前建议先跑一次备份。

## 安全须知（给部署者的诚实声明）

- 传输与账号安全已覆盖：HTTPS、argon2、会话、登录限速、owner 数据隔离
- **部署者技术上可以读取服务器上的全部数据**——解析流水线需要明文。产品层面 admin 没有任何查看他人数据的入口，但请不要向用户承诺「连你都看不到」
- 需要真私密的用户请走故事二自己跑实例（数据物理隔离）
