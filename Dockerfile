# Multi-arch compatible Dockerfile (Optimized for ARM64 / x86_64 VPS)
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai

# 安装基础系统依赖及设置时区
RUN apt-get update && apt-get install -y --no-install-recommends \
    tzdata \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 复制并安装 Python 依赖（利用构建缓存，优先预编译 wheel 适配 ARM64）
COPY requirements.txt .
RUN pip install --no-cache-dir --prefer-binary -r requirements.txt

# 复制项目所有应用代码
COPY . .

# 持久化数据目录
VOLUME ["/app/data"]

EXPOSE 8000

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
