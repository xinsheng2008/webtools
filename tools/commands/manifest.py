from __future__ import annotations

from core.plugin_manager import BaseManifest


class Manifest(BaseManifest):
    id: str = "commands"
    name: str = "电脑命令记录"
    category: str = "常用工具"
    icon: str = "terminal"
    description: str = "按电脑分组管理应用与工具的多行启动命令、环境变量配置及操作纪要，支持超行自动折叠与一键复制"
    tags: list[str] = ["命令", "启动脚本", "多行命令", "环境变量", "电脑分组", "纪要", "终端"]
    url_prefix: str = "/tools/commands"
    version: str = "1.0.0"
    author: str = "WebTools"
    enabled: bool = True
