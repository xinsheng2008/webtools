from core.plugin_manager import BaseManifest

class Manifest(BaseManifest):
    id: str = "farm"
    name: str = "农场作物收益分析"
    category: str = "数据分析"
    icon: str = "sprout"
    description: str = "基于 XLSX 收益模型与 MHTML 实时行情，测算作物单次产值、每小时时薪效益与 7 级地块高产回报，支持多地块收益试算与 Excel 同步"
    tags: list[str] = ["收益分析", "时薪测算", "7级地块", "农场", "作物", "MHTML", "数据分析"]
    url_prefix: str = "/tools/farm"
    version: str = "1.1.0"
    author: str = "WebTools"
    enabled: bool = True
