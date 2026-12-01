# 发票盒 · 单镜像（前端 dist + 后端 + 数据卷）
# 构建：docker build -f deploy/Dockerfile -t fapiao .（上下文在仓库根）
# 运行（故事二·自托管）：docker run -d -p 8080:8000 -v ./data:/data fapiao

# ---- 阶段 1：前端构建 ----
FROM node:22-alpine AS web
WORKDIR /build
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY web/ ./
RUN npm run build

# ---- 阶段 2：运行时 ----
FROM python:3.14-slim
# tzdata：台账的时间口径都是本地时间；libglib2.0-0：cv2（headless）运行需要
RUN apt-get update && apt-get install -y --no-install-recommends \
        tzdata libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
ENV TZ=Asia/Shanghai
WORKDIR /app
COPY server/requirements.txt ./
ARG PIP_INDEX_URL
RUN pip install --no-cache-dir -r requirements.txt
COPY server/ ./server/
COPY --from=web /build/dist ./web/dist
ENV INVOICE_DATA_DIR=/data
EXPOSE 8000
WORKDIR /app/server
# 真实客户端 IP 统一由应用层解析（auth.client_ip 读受信代理的 X-Forwarded-For）；
# 关掉 uvicorn 自带的代理头改写，避免两套逻辑叠加。
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
