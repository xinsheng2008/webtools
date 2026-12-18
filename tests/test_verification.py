from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# 将项目根目录添加至 sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

# 使用独立临时数据库，避免测试污染线上 data/webtools.db
_TMP_DIR = tempfile.TemporaryDirectory()
_TEST_DB_PATH = Path(_TMP_DIR.name) / "test_webtools.db"

import core.config as core_config
import core.database as core_database

core_config.DB_PATH = _TEST_DB_PATH
core_database.DB_PATH = _TEST_DB_PATH

from fastapi.testclient import TestClient

from core.database import get_db, init_core_tables
from core.plugin_manager import plugin_manager
from main import app
from tools.farm.models import init_db as init_farm_db
from tools.farm.parser import parse_mhtml_content
from tools.farm.service import (
    export_crops_csv,
    get_all_crops,
    get_crop_history,
    get_farm_stats,
    save_crops_data,
)

def run_tests():
    print("========================================")
    print("  🚀 开始执行 WebTools 自动化验证测试")
    print("========================================")

    # 1. 验证核心与插件数据库表初始化
    print("\n[1/7] 初始化核心表与 Farm / URLs / Commands 插件数据库表...")
    init_core_tables()
    init_farm_db()
    from tools.urls.models import init_db as init_urls_db
    init_urls_db()
    from tools.commands.models import init_db as init_commands_db
    init_commands_db()
    with get_db() as db:
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        table_names = [t["name"] for t in tables]
        print(f"  当前数据库表: {table_names}")
        assert "farm_crops" in table_names, "farm_crops 表未成功创建"
        assert "farm_price_history" in table_names, "farm_price_history 表未成功创建"
        assert "farm_uploads" in table_names, "farm_uploads 表未成功创建"
        assert "url_categories" in table_names, "url_categories 表未成功创建"
        assert "url_sites" in table_names, "url_sites 表未成功创建"
        assert "cmd_machines" in table_names, "cmd_machines 表未成功创建"
        assert "cmd_entries" in table_names, "cmd_entries 表未成功创建"
    print("  ✅ 数据库表初始化测试通过")

    # 2. 验证 MHTML 样本数据解析
    mhtml_path = BASE_DIR / "1farm" / "黑与白福利站NEXT.mhtml"
    if not mhtml_path.exists():
        mhtml_path = BASE_DIR / "farm" / "黑与白福利站NEXT.mhtml"
    print(f"\n[2/6] 测试解析现有 MHTML 文件: {mhtml_path}...")
    assert mhtml_path.exists(), f"未找到样例文件 {mhtml_path}"
    crops = parse_mhtml_content(mhtml_path)
    print(f"  解析出的作物总数: {len(crops)}")
    assert len(crops) > 0, "未能解析到任何作物"
    sample_crop = next(iter(crops.values()))
    print(f"  样例作物数据: 名称={sample_crop.name}, 价格=${sample_crop.price}, 涨跌={sample_crop.change}, 持有={sample_crop.hold}")
    print("  ✅ MHTML 解析测试通过")

    # 3. 验证 SQLite 持久化与业务逻辑
    print("\n[3/6] 测试 SQLite 数据入库与历史价格追踪...")
    result = save_crops_data(crops, "黑与白福利站NEXT.mhtml")
    print(f"  入库结果: 批次ID={result['upload_id']}, 解析数={result['total_parsed']}, 变动数={result['changed_count']}")
    assert result["total_parsed"] == len(crops), "解析作物数与入库总数不一致"

    all_crops = get_all_crops()
    assert len(all_crops) == len(crops), "数据库查询作物数不匹配"

    # 搜索过滤测试
    search_crop = all_crops[0]["name"]
    filtered = get_all_crops(search_crop)
    print(f"  关键字搜索测试 [{search_crop}]: 命中 {len(filtered)} 条")
    assert len(filtered) >= 1, "搜索过滤功能异常"

    # 统计指标测试
    stats = get_farm_stats()
    print(f"  看板核心统计: 总数={stats['total_crops']}, 上涨={stats['up_count']}, 下跌={stats['down_count']}, 最近上传={stats['last_filename']}")
    assert stats["total_crops"] == len(crops), "统计总数不匹配"

    # 历史记录测试
    history = get_crop_history(search_crop)
    print(f"  作物 [{search_crop}] 历史记录条数: {len(history)}")
    assert len(history) >= 1, "历史记录未写入"

    # CSV 导出测试
    csv_content = export_crops_csv()
    assert "作物名称" in csv_content and search_crop in csv_content, "CSV 导出内容不正确"
    print("  ✅ 数据服务与 SQLite 业务层测试通过")

    # 4. 验证 FastAPI 应用生命周期与插件装载
    print("\n[4/5] 测试 WebTools FastAPI 接口与插件挂载...")
    with TestClient(app) as client:
        # 健康检查
        resp = client.get("/health")
        assert resp.status_code == 200, f"/health 响应异常: {resp.status_code}"
        print(f"  /health: {resp.json()}")

        # 首页大厅与主题检查（仅保留亮白和暗黑）
        resp = client.get("/")
        assert resp.status_code == 200, f"首页大厅响应异常: {resp.status_code}"
        assert "WebTools" in resp.text, "首页大厅未渲染正确标题"
        assert 'data-set-theme="light"' in resp.text, "缺少亮白主题选项"
        assert 'data-set-theme="dark"' in resp.text, "缺少暗黑主题选项"
        for removed in ("dracula", "cyberpunk", "emerald"):
            assert f'data-set-theme="{removed}"' not in resp.text, f"已移除主题仍存在: {removed}"

        # 插件 API
        resp = client.get("/api/tools")
        assert resp.status_code == 200
        tools = resp.json()
        print(f"  /api/tools 已挂载插件: {[t['name'] for t in tools]}")
        assert any(t["id"] == "farm" for t in tools), "farm 插件未在 /api/tools 中注册"

        # 农场主看板页面
        resp = client.get("/tools/farm/")
        assert resp.status_code == 200
        assert "农场作物收益分析" in resp.text

        # 局部表格刷新（带地块与分类过滤）
        resp = client.get(f"/tools/farm/table?search={search_crop}&plot_mode=base")
        assert resp.status_code == 200
        assert search_crop in resp.text

        # 收益与历史轨迹弹窗接口
        resp = client.get(f"/tools/farm/api/history-modal?crop={search_crop}")
        assert resp.status_code == 200
        assert "收益模型" in resp.text

        # CSV 导出接口
        resp = client.get("/tools/farm/export/csv")
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]

        # XLSX 导出接口 (带公式的 Excel 文件)
        resp = client.get("/tools/farm/export/xlsx")
        assert resp.status_code == 200
        assert "spreadsheetml" in resp.headers["content-type"]
        assert len(resp.content) > 1000

        # 智能种植收益试算器 API (基础常规模式)
        resp = client.get("/tools/farm/api/calculate?crop=翡翠卷心菜&lands=6&hours=24&is_upgraded=false")
        assert resp.status_code == 200
        calc_data = resp.json()
        assert calc_data["total_land_revenue"] == 486.0
        assert calc_data["batches"] == 1

        # 智能种植收益试算器 API (升级土地模式: 0.6x周期 + 3x+2产量)
        resp = client.get("/tools/farm/api/calculate?crop=翡翠卷心菜&lands=6&hours=24&is_upgraded=true")
        assert resp.status_code == 200
        calc_upg = resp.json()
        assert calc_upg["single_yield_count"] == 54 * 3 + 2  # 164
        assert calc_upg["total_land_revenue"] == 164 * 1.5 * 6  # 1476.0
        assert calc_upg["growth_time"] == 14.4

        # 验证赤阳莲基础周期为 108 小时（升级后 64.8 小时）
        resp = client.get("/tools/farm/api/calculate?crop=赤阳莲&lands=1&hours=108&is_upgraded=false")
        assert resp.status_code == 200
        chiyang_base = resp.json()
        assert chiyang_base["crop_name"] == "赤阳莲"
        assert chiyang_base["growth_time"] == 108.0
        assert chiyang_base["batches"] == 1

        resp = client.get("/tools/farm/api/calculate?crop=赤阳莲&lands=1&hours=130&is_upgraded=true")
        assert resp.status_code == 200
        chiyang_upg = resp.json()
        assert chiyang_upg["crop_name"] == "赤阳莲"
        assert chiyang_upg["growth_time"] == 64.8
        assert chiyang_upg["batches"] == 2

        # 测试 HTMX 文件上传接口
        with open(mhtml_path, "rb") as f:
            resp = client.post(
                "/tools/farm/upload",
                files={"file": ("test_upload.mhtml", f, "application/octet-stream")},
                headers={"HX-Request": "true"}
            )
        assert resp.status_code == 200
        assert "成功解析" in resp.text
        assert "crop-table-container" in resp.text
        print("  /tools/farm/upload HTMX 上传测试成功")

        # 5. 验证 URLs 网址批量管理器插件路由与 API
        print("\n[5/6] 测试 URLs 网址批量管理器插件路由与 API...")
        resp = client.get("/tools/urls/")
        assert resp.status_code == 200
        assert "网址批量管理器" in resp.text
        assert "一键打开全部启用" in resp.text
        print("  /tools/urls/ 页面渲染成功")

        # 验证 /api/data 原版兼容接口
        resp = client.get("/tools/urls/api/data")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["categories"]) >= 5
        assert len(data["sites"]) >= 74
        print(f"  /tools/urls/api/data 成功载入分类数: {len(data['categories'])}，站点数: {len(data['sites'])}")

        # 验证站点 CRUD 与即时 Toggle
        create_payload = {
            "name": "自动化测试站点",
            "url": "https://test.linux.do",
            "notes": "CI/CD Test",
            "category": "签到",
            "rating": "最好",
            "gameUrl": "https://game.test.com",
            "lUrl": "https://linux.do/test",
            "enabled": True
        }
        resp = client.post("/tools/urls/api/sites", json=create_payload)
        assert resp.status_code == 200
        created_site = resp.json()["site"]
        site_id = created_site["id"]
        assert created_site["name"] == "自动化测试站点"

        # Toggle 状态
        resp = client.patch(f"/tools/urls/api/sites/{site_id}/toggle")
        assert resp.status_code == 200
        assert resp.json()["enabled"] is False

        # 更新站点
        create_payload["notes"] = "Updated Notes"
        resp = client.put(f"/tools/urls/api/sites/{site_id}", json=create_payload)
        assert resp.status_code == 200
        assert resp.json()["site"]["notes"] == "Updated Notes"

        # 批量操作测试
        resp = client.post("/tools/urls/api/batch/toggle", json={"site_ids": [site_id], "enabled": True})
        assert resp.status_code == 200
        assert resp.json()["affected"] == 1

        # 删除单项
        resp = client.delete(f"/tools/urls/api/sites/{site_id}")
        assert resp.status_code == 200
        print("  站点 CRUD、Toggle 开关与批量操作验证通过")

        # 6. 验证 JSON 导出与导入
        print("\n[6/6] 测试 URLs 插件数据导出与导入...")
        resp = client.get("/tools/urls/export/json")
        assert resp.status_code == 200
        exported = resp.json()
        assert "categories" in exported and "sites" in exported
        assert len(exported["sites"]) >= 74

        # 测试覆盖式导入
        import io
        import json
        import_test_data = {
            "categories": ["测试分类A", "测试分类B"],
            "sites": [
                {"name": "测试A", "url": "https://a.com", "category": "测试分类A", "rating": "最好", "enabled": True},
                {"name": "测试B", "url": "https://b.com", "category": "测试分类B", "rating": "好", "enabled": False}
            ]
        }
        file_bytes = json.dumps(import_test_data, ensure_ascii=False).encode("utf-8")
        resp = client.post(
            "/tools/urls/import/json?mode=replace",
            files={"file": ("test_import.json", io.BytesIO(file_bytes), "application/json")}
        )
        assert resp.status_code == 200
        assert resp.json()["stats"]["sites_count"] == 2

        # 还原原始 2url/data.json 数据
        seed_path = BASE_DIR / "2url" / "data.json"
        with open(seed_path, "rb") as f:
            resp = client.post(
                "/tools/urls/import/json?mode=replace",
                files={"file": ("data.json", f, "application/json")}
            )
        assert resp.status_code == 200
        restored = client.get("/tools/urls/api/data").json()
        assert len(restored["sites"]) == 74
        print("  数据导出、导入恢复与回退测试通过")

        # 7. 验证 电脑命令记录 (commands) 插件路由与完整业务流
        print("\n[7/7] 测试 电脑命令记录 插件路由、多电脑分组与多行命令 CRUD...")
        assert any(t["id"] == "commands" for t in tools), "commands 插件未在 /api/tools 中注册"

        resp = client.get("/tools/commands/")
        assert resp.status_code == 200
        assert "电脑命令记录" in resp.text
        assert "commandRecorderApp" in resp.text

        # 默认分组应存在
        resp = client.get("/tools/commands/api/data")
        assert resp.status_code == 200
        init_cmd_data = resp.json()
        assert len(init_cmd_data["machines"]) >= 1

        # 新增电脑分组
        resp = client.post(
            "/tools/commands/api/machines",
            json={"name": "主力台式机", "os_type": "windows", "description": "RTX 4090 开发机"},
        )
        assert resp.status_code == 200
        desktop_id = resp.json()["machine"]["id"]

        resp = client.post(
            "/tools/commands/api/machines",
            json={"name": "ARM-VPS", "os_type": "linux", "description": "线上容器宿主机"},
        )
        assert resp.status_code == 200
        vps_id = resp.json()["machine"]["id"]

        # 重名校验
        resp = client.post("/tools/commands/api/machines", json={"name": "主力台式机", "os_type": "windows"})
        assert resp.status_code == 400

        # 新增 5 行多行命令（含环境变量与 </script> 边界测试）
        multiline_cmd = (
            "set HTTP_PROXY=http://127.0.0.1:7890\n"
            "set HTTPS_PROXY=http://127.0.0.1:7890\n"
            "conda activate agy313\n"
            "echo </script>safe\n"
            "python main.py --port 8188"
        )
        resp = client.post(
            "/tools/commands/api/entries",
            json={
                "machine_id": desktop_id,
                "title": "启动 ComfyUI 服务",
                "summary": "配置代理与环境后启动本地绘图服务",
                "folder_path": r"D:\AI\ComfyUI",
                "command": multiline_cmd,
                "notes": "启动前先打开代理软件",
                "pinned": False,
            },
        )
        assert resp.status_code == 200
        entry = resp.json()["entry"]
        entry_id = entry["id"]
        assert entry["command"] == multiline_cmd
        assert entry["machine_id"] == desktop_id

        # 验证主页面渲染时 </script> 已安全转义
        resp = client.get("/tools/commands/")
        assert resp.status_code == 200
        assert "<\\/script>safe" in resp.text

        # 置顶切换
        resp = client.patch(f"/tools/commands/api/entries/{entry_id}/pin")
        assert resp.status_code == 200
        assert resp.json()["pinned"] is True

        # 更新命令
        resp = client.put(
            f"/tools/commands/api/entries/{entry_id}",
            json={
                "machine_id": desktop_id,
                "title": "启动 ComfyUI (更新)",
                "summary": "更新简述",
                "folder_path": r"D:\AI\ComfyUI",
                "command": multiline_cmd,
                "notes": "已更新备注",
                "pinned": True,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["entry"]["title"] == "启动 ComfyUI (更新)"

        # 搜索接口验证（按环境变量正文检索）
        resp = client.get("/tools/commands/api/entries?search=HTTP_PROXY")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

        # 排序电脑分组
        resp = client.put("/tools/commands/api/machines/reorder", json={"machine_ids": [vps_id, desktop_id]})
        assert resp.status_code == 200

        # JSON 导出与导入验证
        resp = client.get("/tools/commands/export/json")
        assert resp.status_code == 200
        cmd_exported = resp.json()
        assert len(cmd_exported["entries"]) == 1
        assert cmd_exported["entries"][0]["machine_name"] == "主力台式机"

        # 删除电脑分组（默认保留命令并归入未分组）
        resp = client.delete(f"/tools/commands/api/machines/{desktop_id}?delete_entries=false")
        assert resp.status_code == 200
        ungrouped = client.get("/tools/commands/api/entries?ungrouped_only=true").json()
        assert any(e["id"] == entry_id and e["machine_id"] is None for e in ungrouped)

        # 用备份 JSON 覆盖恢复验证
        cmd_bytes = json.dumps(cmd_exported, ensure_ascii=False).encode("utf-8")
        resp = client.post(
            "/tools/commands/import/json?mode=replace",
            files={"file": ("commands_backup.json", io.BytesIO(cmd_bytes), "application/json")},
        )
        assert resp.status_code == 200
        restored_cmd = client.get("/tools/commands/api/data").json()
        assert len(restored_cmd["entries"]) == 1
        assert restored_cmd["entries"][0]["machine_id"] is not None
        print("  电脑命令记录多分组折叠、多行命令 CRUD、安全删除与 JSON 备份恢复验证通过")

    print("\n========================================")
    print("  🎉 全部 7 项自动化验证测试顺利通过！")
    print("========================================")

if __name__ == "__main__":
    run_tests()
