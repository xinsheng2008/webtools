from __future__ import annotations

import importlib
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, FastAPI
from pydantic import BaseModel, Field

from core.config import BASE_DIR

logger = logging.getLogger("webtools.plugins")

class BaseManifest(BaseModel):
    id: str = Field(..., description="唯一插件ID")
    name: str = Field(..., description="插件显示名称")
    category: str = Field("默认分类", description="分类（数据分析、网络运维、开发辅助等）")
    icon: str = Field("wrench", description="Lucide 图标名")
    description: str = Field("", description="插件功能简述")
    tags: List[str] = Field(default_factory=list, description="搜索关键字")
    url_prefix: str = Field(..., description="Web路由前缀，如 /tools/farm")
    version: str = Field("1.0.0", description="版本号")
    author: str = Field("WebTools", description="作者")
    enabled: bool = Field(True, description="是否启用")

@dataclass
class LoadedPlugin:
    manifest: BaseManifest
    router: Optional[APIRouter] = None
    module_path: str = ""

class PluginManager:
    def __init__(self):
        self.plugins: Dict[str, LoadedPlugin] = {}

    def discover_and_register(self, app: FastAPI, tools_dir: Optional[Path] = None) -> List[BaseManifest]:
        """扫描 tools 目录并自动注册所有启用的插件"""
        if tools_dir is None:
            tools_dir = BASE_DIR / "tools"

        if not tools_dir.exists():
            tools_dir.mkdir(parents=True, exist_ok=True)
            return []

        loaded_manifests: List[BaseManifest] = []

        # 遍历 tools/ 下的每一个子目录
        for item in sorted(tools_dir.iterdir()):
            if not item.is_dir() or item.name.startswith(("_", ".")):
                continue

            manifest_file = item / "manifest.py"
            if not manifest_file.exists():
                continue

            plugin_id = item.name
            module_base = f"tools.{plugin_id}"

            try:
                # 动态加载 manifest
                manifest_mod = importlib.import_module(f"{module_base}.manifest")
                manifest_cls = getattr(manifest_mod, "Manifest", None)
                if not manifest_cls:
                    logger.warning(f"Plugin {plugin_id} has no Manifest class in manifest.py")
                    continue

                manifest: BaseManifest = manifest_cls()
                if not manifest.enabled:
                    logger.info(f"Plugin {plugin_id} is disabled, skipping")
                    continue

                # 动态加载并执行插件的数据库/环境初始化（如有）
                try:
                    models_mod = importlib.import_module(f"{module_base}.models")
                    if hasattr(models_mod, "init_db"):
                        models_mod.init_db()
                except ModuleNotFoundError:
                    pass

                # 动态加载路由
                router: Optional[APIRouter] = None
                try:
                    router_mod = importlib.import_module(f"{module_base}.router")
                    router = getattr(router_mod, "router", None)
                    if router and isinstance(router, APIRouter):
                        app.include_router(
                            router,
                            prefix=manifest.url_prefix,
                            tags=[manifest.name],
                        )
                except ModuleNotFoundError as e:
                    logger.warning(f"Plugin {plugin_id} has no router.py or failed to import: {e}")

                self.plugins[manifest.id] = LoadedPlugin(
                    manifest=manifest,
                    router=router,
                    module_path=module_base,
                )
                loaded_manifests.append(manifest)
                logger.info(f"Loaded plugin: [{manifest.name}] -> {manifest.url_prefix}")

            except Exception as e:
                logger.error(f"Failed to load plugin {plugin_id}: {e}", exc_info=True)

        return loaded_manifests

    def get_all_manifests(self) -> List[BaseManifest]:
        """获取所有已加载插件的元信息列表"""
        return [p.manifest for p in self.plugins.values()]

    def get_categories(self) -> Dict[str, List[BaseManifest]]:
        """按分类归集所有插件"""
        cats: Dict[str, List[BaseManifest]] = {}
        for p in self.plugins.values():
            cat = p.manifest.category or "其他工具"
            cats.setdefault(cat, []).append(p.manifest)
        return cats

plugin_manager = PluginManager()
