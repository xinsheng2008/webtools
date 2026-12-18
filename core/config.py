from __future__ import annotations

import os
from pathlib import Path

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent.parent

# 数据与持久化目录
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

# 核心 SQLite 数据库路径
DB_PATH = DATA_DIR / "webtools.db"

# 静态资源与模板路径
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

# 基础应用配置
APP_NAME = os.getenv("WEBTOOLS_APP_NAME", "WebTools")
APP_DESC = os.getenv("WEBTOOLS_APP_DESC", "轻量可扩展的 VPS Web 端多工具集成平台")
VERSION = "1.0.0"
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
DEBUG = os.getenv("WEBTOOLS_ENV", "development") == "development"
