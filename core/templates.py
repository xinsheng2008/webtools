from __future__ import annotations

from pathlib import Path
from typing import List

from fastapi.templating import Jinja2Templates

from core.config import BASE_DIR, TEMPLATES_DIR

def _get_template_dirs() -> List[str]:
    """收集全局模板目录以及各插件专属的 templates 目录"""
    dirs = [str(TEMPLATES_DIR)]
    tools_dir = BASE_DIR / "tools"
    if tools_dir.exists():
        for tool_dir in tools_dir.iterdir():
            if tool_dir.is_dir():
                t_dir = tool_dir / "templates"
                if t_dir.exists():
                    dirs.append(str(t_dir))
    return dirs

templates = Jinja2Templates(directory=_get_template_dirs())

def get_tools_json() -> str:
    """全局获取已加载的插件元数据 JSON 字符串，供模板中脚本安全解析使用"""
    import json
    from core.plugin_manager import plugin_manager
    manifests = plugin_manager.get_all_manifests()
    data = [m.model_dump() for m in manifests]
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

templates.env.globals["get_tools_json"] = get_tools_json

# 注册模板全局过滤器
def format_money(val) -> str:
    if val is None or val == "":
        return "-"
    try:
        return f"${float(val):,.2f}"
    except (TypeError, ValueError):
        return str(val)

def format_change_badge(val) -> str:
    """返回涨跌胶囊徽章的 HTML (红涨绿跌，符合国内认知)"""
    if not val or val == "0" or val == "0.00%":
        return '<span class="badge badge-xs badge-ghost font-mono text-[9px] h-3.5 leading-none px-1 whitespace-nowrap">0.00%</span>'
    s = str(val).strip()
    if s.startswith(("+", "▲")) or (not s.startswith(("-", "▼")) and not s.startswith("0")):
        clean = s.lstrip("+▲")
        return f'<span class="badge badge-xs badge-error text-white font-mono font-medium text-[9px] h-3.5 leading-none px-1 whitespace-nowrap">▲ {clean}</span>'
    else:
        clean = s.lstrip("-▼")
        return f'<span class="badge badge-xs badge-success text-white font-mono font-medium text-[9px] h-3.5 leading-none px-1 whitespace-nowrap">▼ {clean}</span>'

templates.env.filters["format_money"] = format_money
templates.env.filters["change_badge"] = format_change_badge
