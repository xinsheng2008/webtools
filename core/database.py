from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Generator

from core.config import DB_PATH

def get_connection() -> sqlite3.Connection:
    """获取启用了 WAL 模式和 Row 字典游标的 SQLite 连接"""
    conn = sqlite3.connect(
        str(DB_PATH),
        timeout=20.0,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    # 启用 WAL 模式提高并发读写性能，启用外键约束
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn

@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    """数据库上下文管理器，自动处理提交与回滚"""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_core_tables():
    """初始化核心系统表（系统配置、工具访问记录等）"""
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS sys_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                level TEXT NOT NULL,
                module TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
