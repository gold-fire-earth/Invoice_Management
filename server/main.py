"""发票盒 · 后端入口。

本地开发绑 127.0.0.1；容器/反代场景由部署层决定监听面。
若存在 web/dist（生产构建），直接静态伺服前端——单容器即可跑通「故事二」。
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from urllib.parse import quote

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from auth import COOKIE_NAME, resolve_user
from db import SERVER_DIR, connect, init_db, sweep_orphan_files, sweep_trashed
from routers import admin, auth, companies, export, files, invoices, stats, sso
from sso import SSO_ENABLED


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    sweep_trashed()      # 回收站到期清扫：启动时顺带跑一次
    sweep_orphan_files()  # 附件 GC：孤儿行 + 无引用磁盘文件
    yield


app = FastAPI(title="发票盒 Invoice Ledger", version="0.1.0", lifespan=lifespan)

# 前端 Vite 开发服务器
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.middleware("http")
async def sso_entry_gate(request, call_next):
    """SSO 开启时，未登录的页面入口直接 302 到统一登录（免去 SPA 先渲染再跳）。

    只拦 GET "/"：静态资源与 /api 不受影响；?local=1 是 break-glass 的逃生门，
    让管理员能回到本地登录页（错误页里有这个链接）。
    """
    if (SSO_ENABLED and request.method == "GET"
            and request.url.path == "/"
            and request.query_params.get("local") != "1"):
        token = request.cookies.get(COOKIE_NAME)
        me = None
        if token:
            conn = connect()
            try:
                me = resolve_user(conn, token)
            finally:
                conn.close()
        if not me:
            return RedirectResponse(f"/auth/login?next={quote('/')}", status_code=302)
    return await call_next(request)


@app.middleware("http")
async def security_headers(request, call_next):
    """基础安全头。CSP 先不加（Swagger 内联脚本会被打断），nosniff 已挡住 MIME 嗅探。"""
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    return resp


app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(companies.router)
app.include_router(invoices.router)
app.include_router(files.router)
app.include_router(stats.router)
app.include_router(export.router)
app.include_router(sso.router)

# 生产形态：伺服前端构建产物（本地开发走 Vite :5173，此目录不存在则跳过）
WEB_DIST = Path(os.environ.get("WEB_DIST") or SERVER_DIR.parent / "web" / "dist")
if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
