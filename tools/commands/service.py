from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

from core.database import get_db

VALID_OS_TYPES = ("windows", "linux", "macos", "other")


def normalize_os_type(os_type: Optional[str]) -> str:
    val = (os_type or "windows").strip().lower()
    return val if val in VALID_OS_TYPES else "other"


def _normalize_command(command: str) -> str:
    """统一换行符为 \\n，保留完整缩进与多行结构"""
    return command.replace("\r\n", "\n").replace("\r", "\n")


def _serialize_machine(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "os_type": normalize_os_type(row["os_type"]),
        "description": row["description"] or "",
        "sort_order": row["sort_order"],
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def _serialize_entry(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "machine_id": row["machine_id"],
        "title": row["title"],
        "summary": row["summary"] or "",
        "folder_path": row["folder_path"] or "",
        "command": row["command"] or "",
        "notes": row["notes"] or "",
        "pinned": bool(row["pinned"]),
        "sort_order": row["sort_order"],
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


# ==================== 电脑分组管理 ====================


def get_machines() -> List[Dict[str, Any]]:
    with get_db() as db:
        rows = db.execute(
            "SELECT * FROM cmd_machines ORDER BY sort_order ASC, id ASC"
        ).fetchall()
        return [_serialize_machine(r) for r in rows]


def get_machine_by_id(machine_id: int) -> Optional[Dict[str, Any]]:
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM cmd_machines WHERE id = ?", (machine_id,)
        ).fetchone()
        return _serialize_machine(row) if row else None


def create_machine(data: Dict[str, Any]) -> Dict[str, Any]:
    name = str(data.get("name", "")).strip()
    if not name:
        raise ValueError("电脑名称不能为空")

    os_type = normalize_os_type(data.get("os_type"))
    description = str(data.get("description", "") or "").strip()

    with get_db() as db:
        max_row = db.execute("SELECT MAX(sort_order) AS max_o FROM cmd_machines").fetchone()
        next_order = (max_row["max_o"] + 1) if (max_row and max_row["max_o"] is not None) else 0
        try:
            cur = db.execute(
                """
                INSERT INTO cmd_machines (name, os_type, description, sort_order)
                VALUES (?, ?, ?, ?)
                """,
                (name, os_type, description, next_order),
            )
            new_id = cur.lastrowid
        except sqlite3.IntegrityError:
            raise ValueError(f"电脑分组「{name}」已存在，请使用其他名称")

    machine = get_machine_by_id(new_id)
    assert machine is not None
    return machine


def update_machine(machine_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    existing = get_machine_by_id(machine_id)
    if not existing:
        raise ValueError(f"电脑分组 ID {machine_id} 不存在")

    name = str(data.get("name", existing["name"])).strip()
    if not name:
        raise ValueError("电脑名称不能为空")

    os_type = normalize_os_type(data.get("os_type", existing["os_type"]))
    description = str(data.get("description", existing["description"]) or "").strip()
    sort_order = int(data.get("sort_order", existing["sort_order"]))

    with get_db() as db:
        try:
            db.execute(
                """
                UPDATE cmd_machines
                SET name = ?, os_type = ?, description = ?, sort_order = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (name, os_type, description, sort_order, machine_id),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"电脑分组「{name}」已存在，请使用其他名称")

    machine = get_machine_by_id(machine_id)
    assert machine is not None
    return machine


def reorder_machines(machine_ids: List[int]) -> List[Dict[str, Any]]:
    with get_db() as db:
        for idx, mid in enumerate(machine_ids):
            db.execute(
                "UPDATE cmd_machines SET sort_order = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (idx, mid),
            )
    return get_machines()


def delete_machine(machine_id: int, delete_entries: bool = False) -> bool:
    with get_db() as db:
        existing = db.execute(
            "SELECT id FROM cmd_machines WHERE id = ?", (machine_id,)
        ).fetchone()
        if not existing:
            return False

        if delete_entries:
            db.execute("DELETE FROM cmd_entries WHERE machine_id = ?", (machine_id,))
        else:
            db.execute(
                "UPDATE cmd_entries SET machine_id = NULL, updated_at = CURRENT_TIMESTAMP WHERE machine_id = ?",
                (machine_id,),
            )

        res = db.execute("DELETE FROM cmd_machines WHERE id = ?", (machine_id,))
        return res.rowcount > 0


# ==================== 命令记录管理 ====================


def get_entries(
    machine_id: Optional[int] = None,
    ungrouped_only: bool = False,
    search: Optional[str] = None,
    pinned_only: bool = False,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM cmd_entries WHERE 1=1"
    params: List[Any] = []

    if ungrouped_only:
        query += " AND machine_id IS NULL"
    elif machine_id is not None:
        query += " AND machine_id = ?"
        params.append(machine_id)

    if pinned_only:
        query += " AND pinned = 1"

    if search and search.strip():
        kw = f"%{search.strip()}%"
        query += (
            " AND (title LIKE ? OR summary LIKE ? OR folder_path LIKE ? "
            "OR command LIKE ? OR notes LIKE ?)"
        )
        params.extend([kw, kw, kw, kw, kw])

    query += " ORDER BY pinned DESC, sort_order ASC, id DESC"

    with get_db() as db:
        rows = db.execute(query, params).fetchall()
        return [_serialize_entry(r) for r in rows]


def get_entry_by_id(entry_id: int) -> Optional[Dict[str, Any]]:
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM cmd_entries WHERE id = ?", (entry_id,)
        ).fetchone()
        return _serialize_entry(row) if row else None


def _validate_machine_ref(db: sqlite3.Connection, machine_id: Optional[int]) -> Optional[int]:
    if machine_id is None or machine_id == "":
        return None
    mid = int(machine_id)
    row = db.execute("SELECT id FROM cmd_machines WHERE id = ?", (mid,)).fetchone()
    if not row:
        raise ValueError(f"指定的电脑分组 (ID={mid}) 不存在")
    return mid


def create_entry(data: Dict[str, Any]) -> Dict[str, Any]:
    title = str(data.get("title", "")).strip()
    raw_command = str(data.get("command", ""))
    command = _normalize_command(raw_command).strip("\n")

    if not title:
        raise ValueError("命令标题不能为空")
    if not command.strip():
        raise ValueError("命令内容不能为空")

    summary = str(data.get("summary", "") or "").strip()
    folder_path = str(data.get("folder_path", "") or "").strip()
    notes = str(data.get("notes", "") or "").strip()
    pinned = 1 if data.get("pinned", False) else 0

    with get_db() as db:
        machine_id = _validate_machine_ref(db, data.get("machine_id"))
        max_row = db.execute("SELECT MAX(sort_order) AS max_o FROM cmd_entries").fetchone()
        next_order = (max_row["max_o"] + 1) if (max_row and max_row["max_o"] is not None) else 0

        cur = db.execute(
            """
            INSERT INTO cmd_entries (
                machine_id, title, summary, folder_path, command, notes, pinned, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (machine_id, title, summary, folder_path, command, notes, pinned, next_order),
        )
        new_id = cur.lastrowid

    entry = get_entry_by_id(new_id)
    assert entry is not None
    return entry


def update_entry(entry_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    existing = get_entry_by_id(entry_id)
    if not existing:
        raise ValueError(f"命令记录 ID {entry_id} 不存在")

    title = str(data.get("title", existing["title"])).strip()
    raw_command = str(data.get("command", existing["command"]))
    command = _normalize_command(raw_command).strip("\n")

    if not title:
        raise ValueError("命令标题不能为空")
    if not command.strip():
        raise ValueError("命令内容不能为空")

    summary = str(data.get("summary", existing["summary"]) or "").strip()
    folder_path = str(data.get("folder_path", existing["folder_path"]) or "").strip()
    notes = str(data.get("notes", existing["notes"]) or "").strip()
    pinned = 1 if data.get("pinned", existing["pinned"]) else 0

    with get_db() as db:
        raw_mid = data["machine_id"] if "machine_id" in data else existing["machine_id"]
        machine_id = _validate_machine_ref(db, raw_mid)

        db.execute(
            """
            UPDATE cmd_entries
            SET machine_id = ?, title = ?, summary = ?, folder_path = ?,
                command = ?, notes = ?, pinned = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (machine_id, title, summary, folder_path, command, notes, pinned, entry_id),
        )

    entry = get_entry_by_id(entry_id)
    assert entry is not None
    return entry


def delete_entry(entry_id: int) -> bool:
    with get_db() as db:
        res = db.execute("DELETE FROM cmd_entries WHERE id = ?", (entry_id,))
        return res.rowcount > 0


def toggle_entry_pin(entry_id: int, pinned: Optional[bool] = None) -> Optional[bool]:
    with get_db() as db:
        existing = db.execute("SELECT pinned FROM cmd_entries WHERE id = ?", (entry_id,)).fetchone()
        if not existing:
            return None

        if pinned is None:
            new_val = 0 if existing["pinned"] else 1
        else:
            new_val = 1 if pinned else 0

        db.execute(
            "UPDATE cmd_entries SET pinned = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (new_val, entry_id),
        )
        return bool(new_val)


# ==================== 统计与备份导入导出 ====================


def get_summary_stats() -> Dict[str, Any]:
    machines = get_machines()
    entries = get_entries()
    pinned_count = sum(1 for e in entries if e["pinned"])
    ungrouped_count = sum(1 for e in entries if e["machine_id"] is None)
    return {
        "machines_count": len(machines),
        "entries_count": len(entries),
        "pinned_count": pinned_count,
        "ungrouped_count": ungrouped_count,
    }


def export_full_data() -> Dict[str, Any]:
    machines = get_machines()
    entries = get_entries()
    machine_name_map = {m["id"]: m["name"] for m in machines}

    clean_machines = [
        {
            "name": m["name"],
            "os_type": m["os_type"],
            "description": m["description"],
        }
        for m in machines
    ]
    clean_entries = [
        {
            "machine_name": machine_name_map.get(e["machine_id"], "") if e["machine_id"] is not None else "",
            "title": e["title"],
            "summary": e["summary"],
            "folder_path": e["folder_path"],
            "command": e["command"],
            "notes": e["notes"],
            "pinned": e["pinned"],
        }
        for e in entries
    ]
    return {
        "version": "1.0",
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "machines": clean_machines,
        "entries": clean_entries,
    }


def import_full_data(payload: Dict[str, Any], mode: str = "replace") -> Dict[str, Any]:
    machines = payload.get("machines", [])
    entries = payload.get("entries", [])
    if not isinstance(machines, list) or not isinstance(entries, list):
        raise ValueError("导入格式错误：需要包含 machines 与 entries 数组")

    with get_db() as db:
        if mode == "replace":
            db.execute("DELETE FROM cmd_entries")
            db.execute("DELETE FROM cmd_machines")

        # 1. 处理电脑分组并构建 name -> id 映射
        existing_rows = db.execute("SELECT id, name FROM cmd_machines").fetchall()
        name_to_id: Dict[str, int] = {r["name"]: r["id"] for r in existing_rows}

        max_m_row = db.execute("SELECT MAX(sort_order) AS max_o FROM cmd_machines").fetchone()
        next_m_order = (max_m_row["max_o"] + 1) if (max_m_row and max_m_row["max_o"] is not None) else 0

        for m in machines:
            if not isinstance(m, dict):
                continue
            m_name = str(m.get("name", "")).strip()
            if not m_name:
                continue
            os_type = normalize_os_type(m.get("os_type"))
            desc = str(m.get("description", "") or "").strip()

            if m_name not in name_to_id:
                cur = db.execute(
                    """
                    INSERT INTO cmd_machines (name, os_type, description, sort_order)
                    VALUES (?, ?, ?, ?)
                    """,
                    (m_name, os_type, desc, next_m_order),
                )
                name_to_id[m_name] = cur.lastrowid
                next_m_order += 1

        # 2. 处理命令记录
        max_e_row = db.execute("SELECT MAX(sort_order) AS max_o FROM cmd_entries").fetchone()
        next_e_order = (max_e_row["max_o"] + 1) if (max_e_row and max_e_row["max_o"] is not None) else 0

        for e in entries:
            if not isinstance(e, dict):
                continue
            title = str(e.get("title", "")).strip()
            command = _normalize_command(str(e.get("command", ""))).strip("\n")
            if not title or not command.strip():
                continue

            m_name = str(e.get("machine_name", "") or "").strip()
            mid: Optional[int] = None
            if m_name:
                if m_name not in name_to_id:
                    cur = db.execute(
                        """
                        INSERT INTO cmd_machines (name, os_type, description, sort_order)
                        VALUES (?, ?, ?, ?)
                        """,
                        (m_name, "windows", "", next_m_order),
                    )
                    name_to_id[m_name] = cur.lastrowid
                    next_m_order += 1
                mid = name_to_id[m_name]

            db.execute(
                """
                INSERT INTO cmd_entries (
                    machine_id, title, summary, folder_path, command, notes, pinned, sort_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid,
                    title,
                    str(e.get("summary", "") or "").strip(),
                    str(e.get("folder_path", "") or "").strip(),
                    command,
                    str(e.get("notes", "") or "").strip(),
                    1 if e.get("pinned", False) else 0,
                    next_e_order,
                ),
            )
            next_e_order += 1

    stats = get_summary_stats()
    return {
        "success": True,
        "machines_count": stats["machines_count"],
        "entries_count": stats["entries_count"],
        "savedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
