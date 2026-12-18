from __future__ import annotations

from pathlib import Path
from core.database import get_db

# 31 种作物来自 Farming_Crop_Yield_Analysis.xlsx 的基础测算数据
CROPS_METADATA = {
    '胡萝卜': {'category': '非VIP', 'growth_time': 1.0, 'net_yield': 17, 'seed_cost': 0.95, 'default_price': 0.10, 'tier7_supported': 0},
    '番茄': {'category': '非VIP', 'growth_time': 1.0, 'net_yield': 31, 'seed_cost': 0.95, 'default_price': 0.06, 'tier7_supported': 0},
    '玉米': {'category': '非VIP', 'growth_time': 1.5, 'net_yield': 27, 'seed_cost': 1.49, 'default_price': 0.15, 'tier7_supported': 0},
    '南瓜': {'category': '非VIP', 'growth_time': 2.0, 'net_yield': 29, 'seed_cost': 2.04, 'default_price': 0.15, 'tier7_supported': 0},
    '蓝莓': {'category': '非VIP', 'growth_time': 3.0, 'net_yield': 31, 'seed_cost': 3.19, 'default_price': 0.28, 'tier7_supported': 0},
    '草莓': {'category': '非VIP', 'growth_time': 4.0, 'net_yield': 34, 'seed_cost': 4.38, 'default_price': 0.28, 'tier7_supported': 0},
    '西瓜': {'category': '非VIP', 'growth_time': 6.0, 'net_yield': 37, 'seed_cost': 6.85, 'default_price': 0.39, 'tier7_supported': 0},
    '芒果': {'category': '非VIP', 'growth_time': 7.0, 'net_yield': 39, 'seed_cost': 8.11, 'default_price': 0.50, 'tier7_supported': 0},
    '土豆': {'category': '非VIP', 'growth_time': 8.0, 'net_yield': 39, 'seed_cost': 9.40, 'default_price': 0.41, 'tier7_supported': 0},
    '茄子': {'category': '非VIP', 'growth_time': 11.0, 'net_yield': 41, 'seed_cost': 13.34, 'default_price': 0.55, 'tier7_supported': 0},
    '辣椒': {'category': '非VIP', 'growth_time': 14.0, 'net_yield': 45, 'seed_cost': 17.39, 'default_price': 0.66, 'tier7_supported': 0},
    '向日葵': {'category': '非VIP', 'growth_time': 17.0, 'net_yield': 49, 'seed_cost': 21.53, 'default_price': 0.74, 'tier7_supported': 0},
    '蜜桃': {'category': '非VIP', 'growth_time': 19.0, 'net_yield': 51, 'seed_cost': 24.33, 'default_price': 0.80, 'tier7_supported': 0},
    '黄金麦穗': {'category': '非VIP', 'growth_time': 20.0, 'net_yield': 51, 'seed_cost': 25.74, 'default_price': 1.27, 'tier7_supported': 0},
    '翡翠卷心菜': {'category': '非VIP', 'growth_time': 24.0, 'net_yield': 54, 'seed_cost': 31.46, 'default_price': 1.50, 'tier7_supported': 0},
    '玛瑙豆': {'category': '非VIP', 'growth_time': 30.0, 'net_yield': 59, 'seed_cost': 40.22, 'default_price': 1.16, 'tier7_supported': 0},
    '白金芋': {'category': '非VIP', 'growth_time': 36.0, 'net_yield': 61, 'seed_cost': 49.15, 'default_price': 1.37, 'tier7_supported': 0},
    '火龙果': {'category': 'VIP专属', 'growth_time': 8.0, 'net_yield': 39, 'seed_cost': 12.69, 'default_price': 0.56, 'tier7_supported': 1},
    '杨桃': {'category': 'VIP专属', 'growth_time': 10.0, 'net_yield': 41, 'seed_cost': 16.21, 'default_price': 0.89, 'tier7_supported': 1},
    '榴莲': {'category': 'VIP专属', 'growth_time': 12.0, 'net_yield': 59, 'seed_cost': 19.81, 'default_price': 0.68, 'tier7_supported': 1},
    '金苹果': {'category': 'VIP专属', 'growth_time': 12.0, 'net_yield': 29, 'seed_cost': 19.81, 'default_price': 1.36, 'tier7_supported': 1},
    '琥珀梨': {'category': 'VIP专属', 'growth_time': 15.0, 'net_yield': 47, 'seed_cost': 25.33, 'default_price': 0.93, 'tier7_supported': 1},
    '霜华梅': {'category': 'VIP专属', 'growth_time': 18.0, 'net_yield': 49, 'seed_cost': 30.95, 'default_price': 1.08, 'tier7_supported': 1},
    '玉露蓝玫瑰': {'category': 'VIP专属', 'growth_time': 24.0, 'net_yield': 54, 'seed_cost': 42.47, 'default_price': 1.53, 'tier7_supported': 1},
    '水晶葡萄': {'category': 'VIP专属', 'growth_time': 30.0, 'net_yield': 59, 'seed_cost': 54.29, 'default_price': 1.67, 'tier7_supported': 1},
    '星尘莓': {'category': 'VIP专属', 'growth_time': 36.0, 'net_yield': 61, 'seed_cost': 66.35, 'default_price': 1.87, 'tier7_supported': 1},
    '月光花': {'category': 'VIP专属', 'growth_time': 48.0, 'net_yield': 64, 'seed_cost': 91.05, 'default_price': 2.67, 'tier7_supported': 1},
    '极光蜜瓜': {'category': 'VIP专属', 'growth_time': 60.0, 'net_yield': 69, 'seed_cost': 116.37, 'default_price': 2.93, 'tier7_supported': 1},
    '彩虹凤梨': {'category': 'VIP专属', 'growth_time': 72.0, 'net_yield': 74, 'seed_cost': 142.22, 'default_price': 3.88, 'tier7_supported': 1},
    '赤阳莲': {'category': 'VIP专属', 'growth_time': 108.0, 'net_yield': 84, 'seed_cost': 222.16, 'default_price': 4.69, 'tier7_supported': 1},
    '七日彩莲': {'category': 'VIP专属', 'growth_time': 168.0, 'net_yield': 99, 'seed_cost': 361.19, 'default_price': 7.65, 'tier7_supported': 1},
}

def init_db():
    """初始化 Farm 插件专用的 SQLite 表结构及 31 种作物收益测算基础参数"""
    with get_db() as db:
        # 1. 作物基础与最新价格表
        db.execute("""
            CREATE TABLE IF NOT EXISTS farm_crops (
                name TEXT PRIMARY KEY,
                slug TEXT,
                category TEXT DEFAULT '非VIP',
                growth_time REAL DEFAULT 1.0,
                net_yield INTEGER DEFAULT 0,
                seed_cost REAL DEFAULT 0.0,
                tier7_supported INTEGER DEFAULT 0,
                current_price REAL NOT NULL,
                previous_price REAL,
                change_rate TEXT,
                trend_points TEXT,
                yesterday_avg TEXT,
                hold INTEGER DEFAULT 0,
                source_update_time TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 检查是否需要进行表结构平滑升级（补齐收益分析字段）
        cur = db.execute("PRAGMA table_info(farm_crops)")
        existing_cols = {row["name"] for row in cur.fetchall()}
        
        needed_cols = {
            "category": "TEXT DEFAULT '非VIP'",
            "growth_time": "REAL DEFAULT 1.0",
            "net_yield": "INTEGER DEFAULT 0",
            "seed_cost": "REAL DEFAULT 0.0",
            "tier7_supported": "INTEGER DEFAULT 0",
        }
        for col, col_type in needed_cols.items():
            if col not in existing_cols:
                db.execute(f"ALTER TABLE farm_crops ADD COLUMN {col} {col_type};")

        # 2. 作物历史价格变动轨迹表
        db.execute("""
            CREATE TABLE IF NOT EXISTS farm_price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                crop_name TEXT NOT NULL,
                price REAL NOT NULL,
                upload_id INTEGER,
                source_update_time TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (crop_name) REFERENCES farm_crops(name) ON DELETE CASCADE
            );
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_farm_history_crop ON farm_price_history(crop_name);")
        db.execute("CREATE INDEX IF NOT EXISTS idx_farm_history_time ON farm_price_history(created_at);")

        # 3. 上传审计日志表
        db.execute("""
            CREATE TABLE IF NOT EXISTS farm_uploads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                total_crops INTEGER NOT NULL,
                changed_crops INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 4. 同步种子成本、生长周期、产量等收益分析元数据
        for name, meta in CROPS_METADATA.items():
            db.execute("""
                INSERT INTO farm_crops (
                    name, category, growth_time, net_yield, seed_cost, tier7_supported, current_price
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    category = excluded.category,
                    growth_time = excluded.growth_time,
                    net_yield = excluded.net_yield,
                    seed_cost = excluded.seed_cost,
                    tier7_supported = excluded.tier7_supported;
            """, (
                name, meta["category"], meta["growth_time"], 
                meta["net_yield"], meta["seed_cost"], meta["tier7_supported"], 
                meta["default_price"]
            ))
