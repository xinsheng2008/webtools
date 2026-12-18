from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from core.config import APP_DESC, APP_NAME, DEBUG, HOST, PORT, STATIC_DIR, VERSION
from core.database import init_core_tables
from core.plugin_manager import plugin_manager
from core.templates import templates

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("webtools")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理：初始化核心数据库并自动发现/装载所有插件"""
    logger.info("Initializing WebTools Core Database...")
    init_core_tables()

    logger.info("Discovering and registering plugins...")
    loaded = plugin_manager.discover_and_register(app)
    logger.info(f"Successfully loaded {len(loaded)} plugins: {[m.id for m in loaded]}")

    yield

    logger.info("WebTools shutting down.")

app = FastAPI(
    title=APP_NAME,
    description=APP_DESC,
    version=VERSION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# 挂载静态文件目录
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/", response_class=HTMLResponse)
async def dashboard_home(request: Request):
    """平台控制台大厅首页"""
    manifests = plugin_manager.get_all_manifests()
    categories = plugin_manager.get_categories()

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "tools": manifests,
            "tools_json": json.dumps([m.model_dump() for m in manifests], ensure_ascii=False),
            "categories": categories,
            "current_path": "/",
        }
    )

@app.get("/health")
async def health_check():
    """容器与 VPS 健康检查端点"""
    return {
        "status": "healthy",
        "app": APP_NAME,
        "version": VERSION,
        "plugins_count": len(plugin_manager.plugins),
    }

@app.get("/api/tools")
async def api_list_tools():
    """获取所有已加载插件的元信息列表"""
    return [m.model_dump() for m in plugin_manager.get_all_manifests()]

if __name__ == "__main__":
    logger.info(f"Starting {APP_NAME} on http://{HOST}:{PORT}")
    uvicorn.run("main:app", host=HOST, port=PORT, reload=DEBUG)
