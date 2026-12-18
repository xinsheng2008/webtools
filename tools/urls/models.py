from __future__ import annotations

import json
import logging
from pathlib import Path
from core.config import BASE_DIR
from core.database import get_db

logger = logging.getLogger("webtools.urls")

def init_db():
    """初始化 URLs 插件的 SQLite 表结构并从 2url/data.json 自动注入种子数据"""
    with get_db() as db:
        # 1. 创建分类表
        db.execute("""
            CREATE TABLE IF NOT EXISTS url_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                sort_order INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 2. 创建网址表
        db.execute("""
            CREATE TABLE IF NOT EXISTS url_sites (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                url TEXT NOT NULL,
                notes TEXT DEFAULT '',
                category TEXT DEFAULT '',
                rating TEXT DEFAULT '一般',
                game_url TEXT DEFAULT '',
                l_url TEXT DEFAULT '',
                enabled INTEGER DEFAULT 1,
                sort_order INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 检查是否需要从 2url/data.json 导入初始数据
        count_row = db.execute("SELECT COUNT(*) AS cnt FROM url_sites").fetchone()
        site_count = count_row["cnt"] if count_row else 0

        if site_count == 0:
            seed_file = BASE_DIR / "2url" / "data.json"
            if seed_file.exists():
                try:
                    logger.info(f"Seeding URLs database from {seed_file}...")
                    with open(seed_file, "r", encoding="utf-8") as f:
                        data = json.load(f)

                    categories = data.get("categories", [])
                    sites = data.get("sites", [])

                    # 插入分类
                    for idx, cat_name in enumerate(categories):
                        if cat_name and cat_name.strip():
                            db.execute(
                                "INSERT OR IGNORE INTO url_categories (name, sort_order) VALUES (?, ?)",
                                (cat_name.strip(), idx)
                            )

                    # 插入站点
                    for idx, site in enumerate(sites):
                        site_id = site.get("id")
                        name = site.get("name", "").strip()
                        url = site.get("url", "").strip()
                        if not name and not url:
                            continue

                        notes = site.get("notes", "") or ""
                        category = site.get("category", "") or ""
                        rating = site.get("rating", "一般") or "一般"
                        game_url = site.get("gameUrl", "") or ""
                        l_url = site.get("lUrl", "") or ""
                        enabled = 1 if site.get("enabled", True) else 0

                        if site_id is not None:
                            db.execute("""
                                INSERT OR REPLACE INTO url_sites 
                                (id, name, url, notes, category, rating, game_url, l_url, enabled, sort_order)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """, (site_id, name, url, notes, category, rating, game_url, l_url, enabled, idx))
                        else:
                            db.execute("""
                                INSERT INTO url_sites 
                                (name, url, notes, category, rating, game_url, l_url, enabled, sort_order)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """, (name, url, notes, category, rating, game_url, l_url, enabled, idx))

                    logger.info(f"Successfully seeded {len(categories)} categories and {len(sites)} sites from 2url/data.json.")
                except Exception as e:
                    logger.error(f"Failed to seed URLs from {seed_file}: {e}", exc_info=True)
