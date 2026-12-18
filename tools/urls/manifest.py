from __future__ import annotations

from core.plugin_manager import BaseManifest

class Manifest(BaseManifest):
    id: str = "urls"
    name: str = "网址批量管理器"
    category: str = "常用工具"
    icon: str = "bookmark"
    description: str = "支持多分类、评级色彩标注、一键批量打开、即时同步 SQLite 的高效网址批量导航与管理工具"
    tags: list[str] = ["网址", "书签", "批量打开", "签到", "导航", "分类管理"]
    url_prefix: str = "/tools/urls"
    version: str = "1.0.0"
    author: str = "WebTools"
    enabled: bool = True
