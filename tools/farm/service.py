from __future__ import annotations

import csv
import io
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import openpyxl

from core.config import BASE_DIR
from core.database import get_db
from tools.farm.parser import CropInfo

logger = logging.getLogger("webtools.farm")

XLSX_PATH = BASE_DIR / "farm" / "Farming_Crop_Yield_Analysis.xlsx"

def sync_prices_to_xlsx(crops: Dict[str, CropInfo]) -> int:
    """将最新价格回写至 Farming_Crop_Yield_Analysis.xlsx，保持 Excel 公式联动"""
    if not XLSX_PATH.exists():
        logger.warning(f"XLSX 文件不存在: {XLSX_PATH}，跳过回写")
        return 0

    try:
        from farm.update_crop_prices import update_xlsx
        changes = update_xlsx(XLSX_PATH, crops, dry_run=False)
        logger.info(f"已同步更新 {len(changes)} 处价格至 {XLSX_PATH.name}")
        return len(changes)
    except Exception as e:
        logger.error(f"同步更新 XLSX 失败: {e}", exc_info=True)
        return 0

def save_crops_data(crops: Dict[str, CropInfo], filename: str) -> dict:
    """持久化解析出的行情数据至 SQLite，并联动更新 XLSX 与价格轨迹"""
    changed_items: List[dict] = []

    with get_db() as db:
        # 1. 预先读取当前数据库中的现有数据，用于比对价格变动
        cur = db.execute("SELECT name, current_price FROM farm_crops")
        existing_prices = {row["name"]: float(row["current_price"]) for row in cur.fetchall()}

        # 2. 写入上传审计批次
        cur = db.execute(
            "INSERT INTO farm_uploads (filename, total_crops, changed_crops) VALUES (?, ?, ?)",
            (filename, len(crops), 0)
        )
        upload_id = cur.lastrowid

        # 3. 逐一比对并更新数据库
        for name, info in crops.items():
            old_price = existing_prices.get(name)
            is_new = old_price is None
            is_changed = is_new or abs(old_price - info.price) > 1e-6

            if is_changed:
                changed_items.append({
                    "name": name,
                    "slug": info.slug,
                    "old_price": old_price,
                    "new_price": info.price,
                    "change": info.change,
                    "update_time": info.update_time,
                })

            # 写入最新快照表 (UPSERT)
            db.execute("""
                INSERT INTO farm_crops (
                    name, slug, current_price, previous_price, 
                    change_rate, trend_points, yesterday_avg, hold, 
                    source_update_time, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(name) DO UPDATE SET
                    slug = excluded.slug,
                    current_price = excluded.current_price,
                    previous_price = CASE 
                        WHEN farm_crops.current_price != excluded.current_price 
                        THEN farm_crops.current_price 
                        ELSE farm_crops.previous_price 
                    END,
                    change_rate = excluded.change_rate,
                    trend_points = excluded.trend_points,
                    yesterday_avg = excluded.yesterday_avg,
                    hold = excluded.hold,
                    source_update_time = excluded.source_update_time,
                    updated_at = CURRENT_TIMESTAMP;
            """, (
                name, info.slug, info.price, old_price,
                info.change, info.trend_points, info.yest_avg,
                info.hold, info.update_time
            ))

            # 记录历史价格点（用于时间序列分析）
            db.execute("""
                INSERT INTO farm_price_history (
                    crop_name, price, upload_id, source_update_time
                ) VALUES (?, ?, ?, ?)
            """, (name, info.price, upload_id, info.update_time))

        # 4. 回写变动作物数量至上传批次
        db.execute(
            "UPDATE farm_uploads SET changed_crops = ? WHERE id = ?",
            (len(changed_items), upload_id)
        )

    # 5. 自动同步回写至本地 XLSX 文件，让 Excel 公式同步生效
    sync_prices_to_xlsx(crops)

    return {
        "upload_id": upload_id,
        "total_parsed": len(crops),
        "changed_count": len(changed_items),
        "changes": changed_items,
    }

def _fmt_time(t: float) -> str:
    """优雅格式化小时数，整数显示为整数，小数保留至多2位"""
    return str(int(t)) if t.is_integer() else f"{t:.2f}".rstrip("0").rstrip(".")

def get_crop_yield_analysis(
    search: Optional[str] = None,
    category: str = "all",
    plot_mode: str = "base",
    sort_by: str = "hourly_desc",
) -> List[dict]:
    """
    核心收益测算引擎：
    不计种子成本，计算：
    - 基础生产周期、基础净产量、基础单次收益、基础时薪 ($/h)
    - 升级后时间（周期变为 0.6 倍，即 T * 0.6）
    - 升级后产量（产出变化为：净产量 * 3 + 2）
    - 升级后单次收益（升级后产量 * 单位现价）
    - 升级后时薪 ($/h)（升级后单次收益 / 升级后时间）
    """
    query = """
        SELECT 
            name, slug, category, growth_time, net_yield, seed_cost, tier7_supported,
            current_price, previous_price, change_rate, trend_points, yesterday_avg, 
            hold, source_update_time, updated_at
        FROM farm_crops
        WHERE 1=1
    """
    params = []
    if search and search.strip():
        query += " AND (name LIKE ? OR slug LIKE ?)"
        kw = f"%{search.strip()}%"
        params.extend([kw, kw])

    if category in ("非VIP", "VIP专属"):
        query += " AND category = ?"
        params.append(category)

    with get_db() as db:
        rows = db.execute(query, params).fetchall()

    items = []
    for r in rows:
        item = dict(r)
        price = float(item["current_price"] or 0.0)
        time_h = float(item["growth_time"] or 1.0)
        yield_qty = int(item["net_yield"] or 0)
        is_vip = (item["category"] == "VIP专属")

        # 1. 基础土地数据测算
        # 基础单次收益 (产值) = 基础净产量 * 单位现价 (Excel: =C*E)
        single_revenue = round(yield_qty * price, 2)
        # 基础每小时时薪 = 基础单次收益 / 基础周期 (Excel: =F/B)
        hourly_revenue = round(single_revenue / time_h, 4) if time_h > 0 else 0.0

        # 2. 升级后土地数据测算：
        # - 生产周期变为原周期的 0.6 倍 (如 108h -> 64.8h)
        upgraded_time = round(time_h * 0.6, 2)
        # - 产出变化为：净产量 * 3 + 2 (如 84 -> 254)
        upgraded_yield = yield_qty * 3 + 2
        # - 升级后单次收益 = 升级后产量 * 单位现价
        upgraded_revenue = round(upgraded_yield * price, 2)
        # - 升级后每小时时薪 ($/h) = 升级后单次收益 / 升级后时间
        upgraded_hourly_revenue = round(upgraded_revenue / upgraded_time, 4) if upgraded_time > 0 else 0.0

        # 收益倍率放大比 (升级后时薪 / 基础时薪)
        hourly_multiplier = round(upgraded_hourly_revenue / hourly_revenue, 2) if hourly_revenue > 0 else 5.0

        # 视图当前激活值
        is_upgraded_mode = (plot_mode in ("upgraded", "tier7"))
        active_time = upgraded_time if is_upgraded_mode else time_h
        active_yield = upgraded_yield if is_upgraded_mode else yield_qty
        active_revenue = upgraded_revenue if is_upgraded_mode else single_revenue
        active_hourly = upgraded_hourly_revenue if is_upgraded_mode else hourly_revenue

        item.update({
            "price": price,
            "growth_time": time_h,
            "growth_time_str": _fmt_time(time_h),
            "upgraded_time": upgraded_time,
            "upgraded_time_str": _fmt_time(upgraded_time),
            "net_yield": yield_qty,
            "upgraded_yield": upgraded_yield,
            "is_vip": is_vip,
            # 基础测算
            "single_revenue": single_revenue,
            "hourly_revenue": hourly_revenue,
            # 升级后测算 (时间 0.6x，产量 3x+2)
            "upgraded_revenue": upgraded_revenue,
            "upgraded_hourly_revenue": upgraded_hourly_revenue,
            "hourly_multiplier": hourly_multiplier,
            # 当前模式激活值
            "active_time": active_time,
            "active_time_str": _fmt_time(active_time),
            "active_yield": active_yield,
            "active_revenue": active_revenue,
            "active_hourly": active_hourly,
        })
        items.append(item)

    # 排序逻辑
    if sort_by == "upgraded_hourly_desc":
        items.sort(key=lambda x: x["upgraded_hourly_revenue"], reverse=True)
    elif sort_by == "hourly_desc":
        items.sort(key=lambda x: x["hourly_revenue"], reverse=True)
    elif sort_by == "upgraded_revenue_desc":
        items.sort(key=lambda x: x["upgraded_revenue"], reverse=True)
    elif sort_by == "single_desc":
        items.sort(key=lambda x: x["single_revenue"], reverse=True)
    elif sort_by == "time_asc":
        items.sort(key=lambda x: x["growth_time"], reverse=False)
    elif sort_by == "upgraded_time_asc":
        items.sort(key=lambda x: x["upgraded_time"], reverse=False)
    elif sort_by == "price_desc":
        items.sort(key=lambda x: x["price"], reverse=True)
    else:
        items.sort(key=lambda x: x["upgraded_hourly_revenue"], reverse=True)

    return items

def get_all_crops(search: Optional[str] = None) -> List[dict]:
    """兼容旧接口，获取所有作物并附带收益测算"""
    return get_crop_yield_analysis(search=search, category="all", plot_mode="base", sort_by="upgraded_hourly_desc")

def get_crop_history(crop_name: str) -> List[dict]:
    """获取指定作物的历史价格轨迹"""
    with get_db() as db:
        rows = db.execute("""
            SELECT id, crop_name, price, source_update_time, created_at
            FROM farm_price_history
            WHERE crop_name = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 50
        """, (crop_name,)).fetchall()
        return [dict(row) for row in rows]

def get_farm_stats() -> dict:
    """计算农场行情与收益看板核心全局统计指标"""
    crops_base = get_crop_yield_analysis(category="all", plot_mode="base", sort_by="hourly_desc")
    crops_upgraded = get_crop_yield_analysis(category="all", plot_mode="base", sort_by="upgraded_hourly_desc")

    # 1. 基础常规时薪最高作物
    top_base = crops_base[0] if crops_base else None

    # 2. 升级后时薪最高作物 (周期变为 0.6x，产量 3x+2)
    top_upgraded = crops_upgraded[0] if crops_upgraded else None

    # 3. 短周期高效作物 (<= 4 小时中时薪最高)
    short_crops = [c for c in crops_upgraded if c["growth_time"] <= 4.0]
    short_crops.sort(key=lambda x: x["upgraded_hourly_revenue"], reverse=True)
    top_short = short_crops[0] if short_crops else None

    with get_db() as db:
        total = len(crops_base)
        vip_count = len([c for c in crops_base if c["is_vip"]])
        non_vip_count = total - vip_count

        up_count = db.execute("""
            SELECT COUNT(*) as c FROM farm_crops 
            WHERE change_rate LIKE '+%' OR change_rate LIKE '▲%'
        """).fetchone()["c"]

        down_count = db.execute("""
            SELECT COUNT(*) as c FROM farm_crops 
            WHERE change_rate LIKE '-%' OR change_rate LIKE '▼%'
        """).fetchone()["c"]

        last_upload = db.execute("""
            SELECT filename, created_at, changed_crops 
            FROM farm_uploads 
            ORDER BY id DESC LIMIT 1
        """).fetchone()

    return {
        "total_crops": total,
        "vip_count": vip_count,
        "non_vip_count": non_vip_count,
        "up_count": up_count,
        "down_count": down_count,
        "last_filename": last_upload["filename"] if last_upload else None,
        "last_upload_time": last_upload["created_at"] if last_upload else None,
        "last_changed": last_upload["changed_crops"] if last_upload else 0,
        "top_base": top_base,
        "top_upgraded": top_upgraded,
        "top_short": top_short,
    }

def calculate_custom_yield(
    crop_name: str,
    land_count: int = 1,
    hours_available: float = 24.0,
    is_upgraded: bool = False,
    custom_price: Optional[float] = None,
) -> dict:
    """智能种植收益试算器：不计种子成本，测算多地块与挂机周期下的总产值与时薪（支持升级土地 0.6x 周期与 3x+2 产量）"""
    crops = get_crop_yield_analysis(search=crop_name, plot_mode="base")
    if not crops:
        raise ValueError(f"未找到作物: {crop_name}")
    crop = next((c for c in crops if c["name"] == crop_name), crops[0])

    price = custom_price if custom_price is not None and custom_price > 0 else crop["price"]
    time_h = crop["upgraded_time"] if is_upgraded else crop["growth_time"]
    yield_qty = crop["upgraded_yield"] if is_upgraded else crop["net_yield"]

    # 单地块单次产值
    single_land_revenue = round(yield_qty * price, 2)

    # N 块土地单次总产值
    total_land_revenue = round(single_land_revenue * land_count, 2)
    single_yield_total = yield_qty * land_count

    # 在指定挂机时长内可种植并收获的轮数
    batches = int(hours_available // time_h) if time_h > 0 else 0
    total_period_revenue = round(total_land_revenue * batches, 2)
    hourly_rate = round(total_land_revenue / time_h, 2) if time_h > 0 else 0.0

    return {
        "crop_name": crop["name"],
        "category": crop["category"],
        "is_upgraded": is_upgraded,
        "land_count": land_count,
        "hours_available": hours_available,
        "unit_price": price,
        "growth_time": time_h,
        "single_yield_count": yield_qty,
        "single_yield_total": single_yield_total,
        "single_land_revenue": single_land_revenue,
        "total_land_revenue": total_land_revenue,
        "batches": batches,
        "total_period_revenue": total_period_revenue,
        "hourly_rate": hourly_rate,
    }

def export_crops_csv() -> str:
    """导出全部作物收益分析为 CSV (包含基础周期、升级后时间、基础产量、升级产量(3x+2)及基础/升级时薪)"""
    crops = get_crop_yield_analysis(category="all", sort_by="upgraded_hourly_desc")
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "作物名称", "分类类型", "基础周期(小时)", "升级后时间(小时)", 
        "基础产量(个)", "升级后产量(3x+2)", "单位现价($)", 
        "基础单次收益($)", "升级后单次收益($)", "基础时薪($/h)", "升级后时薪($/h)",
        "涨跌幅", "持有数量", "网页更新时间"
    ])
    for c in crops:
        writer.writerow([
            c["name"], c["category"], c["growth_time_str"], c["upgraded_time_str"],
            c["net_yield"], c["upgraded_yield"],
            f"${c['price']:.2f}", f"${c['single_revenue']:.2f}", f"${c['upgraded_revenue']:.2f}",
            f"${c['hourly_revenue']:.4f}", f"${c['upgraded_hourly_revenue']:.4f}",
            c["change_rate"], c["hold"], c["source_update_time"]
        ])
    return output.getvalue()

def get_xlsx_file_bytes() -> bytes:
    """读取并返回最新的 Farming_Crop_Yield_Analysis.xlsx 字节流"""
    if XLSX_PATH.exists():
        return XLSX_PATH.read_bytes()
    
    # 动态生成兜底
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "作物收益分析"
    crops = get_crop_yield_analysis(category="all", sort_by="upgraded_hourly_desc")
    headers = [
        "作物名称", "基础时间(小时)", "升级后时间(小时)", "基础产量(个)", "升级后产量(3x+2)", 
        "单位现价($)", "基础单次收益($)", "升级单次收益($)", "基础时薪($/h)", "升级后时薪($/h)"
    ]
    ws.append(headers)
    for c in crops:
        ws.append([
            c["name"], c["growth_time"], c["upgraded_time"], c["net_yield"], c["upgraded_yield"],
            c["price"], c["single_revenue"], c["upgraded_revenue"], c["hourly_revenue"], c["upgraded_hourly_revenue"]
        ])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
