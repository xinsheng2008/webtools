#!/usr/bin/env bash
# ==============================================================================
# WebTools ARM64 VPS 一键部署脚本
# 适用系统: Debian 11/12, Ubuntu 22.04/24.04, Oracle Linux (aarch64 / ARM64)
# ==============================================================================

set -e

echo "=================================================="
echo "   🚀 正在部署 WebTools 容器化服务 (ARM64)        "
echo "=================================================="

# 1. 检查 Docker 与 Compose
if ! command -v docker &> /dev/null; then
    echo "❌ 错误: 未检测到 Docker，请先在 VPS 上安装 Docker："
    echo "curl -fsSL https://get.docker.com | bash"
    exit 1
fi

# 2. 准备持久化数据目录
echo "📁 准备数据持久化目录..."
mkdir -p data/uploads
chmod -R 777 data

# 3. 构建并启动容器
echo "📦 正在构建并启动 WebTools 容器..."
if docker compose version &> /dev/null; then
    docker compose down || true
    docker compose build
    docker compose up -d
else
    docker-compose down || true
    docker-compose build
    docker-compose up -d
fi

echo "=================================================="
echo "   ✅ WebTools 部署成功！"
echo "   🌐 访问地址: http://<你的VPS公网IP>:60019"
echo "   📊 容器状态: docker ps | grep webtools"
echo "   📜 查看日志: docker logs -f webtools"
echo "=================================================="
