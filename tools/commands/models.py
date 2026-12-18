from __future__ import annotations

import logging

from core.database import get_db

logger = logging.getLogger("webtools.commands")


def init_db() -> None:
    """初始化电脑命令记录插件的 SQLite 表结构"""
    with get_db() as db:
        # 1. 电脑/设备分组表
        db.execute("""
            CREATE TABLE IF NOT EXISTS cmd_machines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                os_type TEXT DEFAULT 'windows',
                description TEXT DEFAULT '',
                sort_order INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 2. 命令记录表
        db.execute("""
            CREATE TABLE IF NOT EXISTS cmd_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_id INTEGER,
                title TEXT NOT NULL,
                summary TEXT DEFAULT '',
                folder_path TEXT DEFAULT '',
                command TEXT NOT NULL,
                notes TEXT DEFAULT '',
                pinned INTEGER DEFAULT 0,
                sort_order INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (machine_id) REFERENCES cmd_machines(id) ON DELETE SET NULL
            );
        """)

        db.execute("CREATE INDEX IF NOT EXISTS idx_cmd_entries_machine ON cmd_entries(machine_id);")
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_cmd_entries_order "
            "ON cmd_entries(pinned DESC, sort_order ASC, id DESC);"
        )

        # 首次初始化时若无任何电脑分组，创建一个默认分组以便开箱即用
        row = db.execute("SELECT COUNT(*) AS cnt FROM cmd_machines").fetchone()
        if row and row["cnt"] == 0:
            db.execute(
                """
                INSERT INTO cmd_machines (name, os_type, description, sort_order)
                VALUES (?, ?, ?, ?)
                """,
                ("默认电脑", "windows", "默认设备分组，可随时重命名或新增其他电脑", 0),
            )
            logger.info("Initialized default machine group for commands plugin.")
