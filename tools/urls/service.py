from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional
from core.database import get_db

DEFAULT_CATEGORIES = ["签到", "游戏", "L分", "无限", "富可敌国"]
RATING_OPTIONS = ["最好", "好", "一般", "差"]

def normalize_rating(rating: Optional[str]) -> str:
    return rating if rating in RATING_OPTIONS else "一般"

def get_category_names() -> List[str]:
    """获取所有分类名称列表（按顺序）"""
    with get_db() as db:
        rows = db.execute("SELECT name FROM url_categories ORDER BY sort_order ASC, id ASC").fetchall()
        return [r["name"] for r in rows]

def get_categories_detail() -> List[Dict[str, Any]]:
    """获取分类详细信息列表"""
    with get_db() as db:
        rows = db.execute("SELECT id, name, sort_order FROM url_categories ORDER BY sort_order ASC, id ASC").fetchall()
        return [dict(r) for r in rows]

def add_category(name: str) -> bool:
    """新增分类"""
    name = name.strip()
    if not name:
        return False
    with get_db() as db:
        max_order_row = db.execute("SELECT MAX(sort_order) AS max_o FROM url_categories").fetchone()
        next_order = (max_order_row["max_o"] or 0) + 1 if max_order_row else 0
        db.execute(
            "INSERT OR IGNORE INTO url_categories (name, sort_order) VALUES (?, ?)",
            (name, next_order)
        )
    return True

def save_categories(new_categories: List[str]) -> List[str]:
    """
    保存/重命名/删除分类列表，自动级联更新 url_sites 中的分类字段
    """
    cleaned_cats = []
    seen = set()
    for cat in new_categories:
        c = cat.strip()
        if c and c not in seen:
            seen.add(c)
            cleaned_cats.append(c)

    with get_db() as db:
        old_cats_rows = db.execute("SELECT name FROM url_categories ORDER BY sort_order ASC, id ASC").fetchall()
        old_cats = [r["name"] for r in old_cats_rows]

        # 检查被删除的分类，将其下的网址 category 重置为空
        deleted_cats = set(old_cats) - set(cleaned_cats)
        for dc in deleted_cats:
            db.execute("UPDATE url_sites SET category = '' WHERE category = ?", (dc,))

        # 重构分类表
        db.execute("DELETE FROM url_categories")
        for idx, cat_name in enumerate(cleaned_cats):
            db.execute(
                "INSERT INTO url_categories (name, sort_order) VALUES (?, ?)",
                (cat_name, idx)
            )

    return cleaned_cats

def get_sites(
    category: Optional[str] = None,
    search: Optional[str] = None,
    rating: Optional[str] = None,
    enabled_only: Optional[bool] = None,
) -> List[Dict[str, Any]]:
    """获取网址列表，支持多条件筛选与搜索"""
    query = "SELECT * FROM url_sites WHERE 1=1"
    params: List[Any] = []

    if category and category != "all" and category != "":
        query += " AND category = ?"
        params.append(category)

    if rating and rating in RATING_OPTIONS:
        query += " AND rating = ?"
        params.append(rating)

    if enabled_only is not None:
        query += " AND enabled = ?"
        params.append(1 if enabled_only else 0)

    if search and search.strip():
        term = f"%{search.strip()}%"
        query += " AND (name LIKE ? OR url LIKE ? OR notes LIKE ?)"
        params.extend([term, term, term])

    query += " ORDER BY sort_order ASC, id ASC"

    with get_db() as db:
        rows = db.execute(query, params).fetchall()
        results = []
        for r in rows:
            results.append({
                "id": r["id"],
                "name": r["name"],
                "url": r["url"],
                "notes": r["notes"] or "",
                "category": r["category"] or "",
                "rating": normalize_rating(r["rating"]),
                "gameUrl": r["game_url"] or "",
                "lUrl": r["l_url"] or "",
                "enabled": bool(r["enabled"]),
                "sort_order": r["sort_order"],
                "created_at": str(r["created_at"]),
                "updated_at": str(r["updated_at"]),
            })
        return results

def get_site_by_id(site_id: int) -> Optional[Dict[str, Any]]:
    """根据 ID 获取单个网址"""
    with get_db() as db:
        r = db.execute("SELECT * FROM url_sites WHERE id = ?", (site_id,)).fetchone()
        if not r:
            return None
        return {
            "id": r["id"],
            "name": r["name"],
            "url": r["url"],
            "notes": r["notes"] or "",
            "category": r["category"] or "",
            "rating": normalize_rating(r["rating"]),
            "gameUrl": r["game_url"] or "",
            "lUrl": r["l_url"] or "",
            "enabled": bool(r["enabled"]),
            "sort_order": r["sort_order"],
            "created_at": str(r["created_at"]),
            "updated_at": str(r["updated_at"]),
        }

def create_site(site_data: Dict[str, Any]) -> Dict[str, Any]:
    """新增网址"""
    name = str(site_data.get("name", "")).strip()
    url = str(site_data.get("url", "")).strip()
    if not name or not url:
        raise ValueError("网站名称和主要网址不能为空")

    notes = str(site_data.get("notes", "")).strip()
    category = str(site_data.get("category", "")).strip()
    rating = normalize_rating(site_data.get("rating"))
    game_url = str(site_data.get("gameUrl", site_data.get("game_url", ""))).strip()
    l_url = str(site_data.get("lUrl", site_data.get("l_url", ""))).strip()
    enabled = 1 if site_data.get("enabled", True) else 0

    with get_db() as db:
        # 获取下一个最大 sort_order
        max_order_row = db.execute("SELECT MAX(sort_order) AS max_o, MAX(id) AS max_id FROM url_sites").fetchone()
        next_order = (max_order_row["max_o"] or 0) + 1 if max_order_row else 0
        
        # 允许指定 id (如原版导入迁移)
        specified_id = site_data.get("id")
        if specified_id is not None:
            db.execute("""
                INSERT OR REPLACE INTO url_sites
                (id, name, url, notes, category, rating, game_url, l_url, enabled, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (specified_id, name, url, notes, category, rating, game_url, l_url, enabled, next_order))
            new_id = specified_id
        else:
            cur = db.execute("""
                INSERT INTO url_sites
                (name, url, notes, category, rating, game_url, l_url, enabled, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (name, url, notes, category, rating, game_url, l_url, enabled, next_order))
            new_id = cur.lastrowid

    return get_site_by_id(new_id)

def update_site(site_id: int, site_data: Dict[str, Any]) -> Dict[str, Any]:
    """更新已有网址信息"""
    existing = get_site_by_id(site_id)
    if not existing:
        raise ValueError(f"网址 ID {site_id} 不存在")

    name = str(site_data.get("name", existing["name"])).strip()
    url = str(site_data.get("url", existing["url"])).strip()
    if not name or not url:
        raise ValueError("网站名称和主要网址不能为空")

    notes = str(site_data.get("notes", existing["notes"])).strip()
    category = str(site_data.get("category", existing["category"])).strip()
    rating = normalize_rating(site_data.get("rating", existing["rating"]))
    game_url = str(site_data.get("gameUrl", site_data.get("game_url", existing["gameUrl"]))).strip()
    l_url = str(site_data.get("lUrl", site_data.get("l_url", existing["lUrl"]))).strip()
    enabled = 1 if site_data.get("enabled", existing["enabled"]) else 0

    with get_db() as db:
        db.execute("""
            UPDATE url_sites
            SET name = ?, url = ?, notes = ?, category = ?, rating = ?, game_url = ?, l_url = ?, enabled = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (name, url, notes, category, rating, game_url, l_url, enabled, site_id))

    return get_site_by_id(site_id)

def delete_site(site_id: int) -> bool:
    """删除指定网址"""
    with get_db() as db:
        res = db.execute("DELETE FROM url_sites WHERE id = ?", (site_id,))
        return res.rowcount > 0

def toggle_site_enabled(site_id: int, enabled: Optional[bool] = None) -> bool:
    """单项切换启用/禁用状态"""
    with get_db() as db:
        if enabled is None:
            db.execute("UPDATE url_sites SET enabled = CASE WHEN enabled = 1 THEN 0 ELSE 1 END, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (site_id,))
        else:
            db.execute("UPDATE url_sites SET enabled = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (1 if enabled else 0, site_id))
        
        row = db.execute("SELECT enabled FROM url_sites WHERE id = ?", (site_id,)).fetchone()
        return bool(row["enabled"]) if row else False

def batch_toggle_sites(site_ids: List[int], enabled: bool) -> int:
    """批量启用或禁用多个网址"""
    if not site_ids:
        return 0
    with get_db() as db:
        placeholders = ",".join(["?"] * len(site_ids))
        res = db.execute(
            f"UPDATE url_sites SET enabled = ?, updated_at = CURRENT_TIMESTAMP WHERE id IN ({placeholders})",
            [1 if enabled else 0] + site_ids
        )
        return res.rowcount

def batch_delete_sites(site_ids: List[int]) -> int:
    """批量删除多个网址"""
    if not site_ids:
        return 0
    with get_db() as db:
        placeholders = ",".join(["?"] * len(site_ids))
        res = db.execute(f"DELETE FROM url_sites WHERE id IN ({placeholders})", site_ids)
        return res.rowcount

def export_full_data() -> Dict[str, Any]:
    """导出与原版 2url/data.json 结构完全兼容的数据字典"""
    categories = get_category_names()
    sites = get_sites()
    clean_sites = []
    for s in sites:
        clean_sites.append({
            "id": s["id"],
            "name": s["name"],
            "url": s["url"],
            "notes": s["notes"],
            "category": s["category"],
            "rating": s["rating"],
            "gameUrl": s["gameUrl"],
            "lUrl": s["lUrl"],
            "enabled": s["enabled"],
        })
    return {
        "categories": categories,
        "sites": clean_sites,
    }

def import_full_data(payload: Dict[str, Any], mode: str = "replace") -> Dict[str, Any]:
    """
    导入符合规范的数据 JSON。
    mode:
      - 'replace': 清空并重置为导入数据
      - 'merge': 保留现有，追加新增分类与站点
    """
    categories = payload.get("categories", [])
    sites = payload.get("sites", [])

    if not isinstance(categories, list) or not isinstance(sites, list):
        raise ValueError("导入格式错误：缺少 categories 或 sites 数组")

    with get_db() as db:
        if mode == "replace":
            db.execute("DELETE FROM url_categories")
            db.execute("DELETE FROM url_sites")

            for idx, cat in enumerate(categories):
                if cat and str(cat).strip():
                    db.execute("INSERT OR IGNORE INTO url_categories (name, sort_order) VALUES (?, ?)", (str(cat).strip(), idx))

            for idx, site in enumerate(sites):
                name = str(site.get("name", "")).strip()
                url = str(site.get("url", "")).strip()
                if not name and not url:
                    continue
                db.execute("""
                    INSERT OR REPLACE INTO url_sites
                    (id, name, url, notes, category, rating, game_url, l_url, enabled, sort_order)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    site.get("id"),
                    name,
                    url,
                    str(site.get("notes", "")).strip(),
                    str(site.get("category", "")).strip(),
                    normalize_rating(site.get("rating")),
                    str(site.get("gameUrl", "")).strip(),
                    str(site.get("lUrl", "")).strip(),
                    1 if site.get("enabled", True) else 0,
                    idx
                ))
        else: # merge
            # 补充新分类
            existing_cats = set(get_category_names())
            max_order_row = db.execute("SELECT MAX(sort_order) AS max_o FROM url_categories").fetchone()
            cur_order = (max_order_row["max_o"] or 0) + 1 if max_order_row else 0
            for cat in categories:
                c = str(cat).strip()
                if c and c not in existing_cats:
                    existing_cats.add(c)
                    db.execute("INSERT INTO url_categories (name, sort_order) VALUES (?, ?)", (c, cur_order))
                    cur_order += 1

            # 插入站点（不覆盖已有 ID，重新生成新自增 ID）
            max_order_row = db.execute("SELECT MAX(sort_order) AS max_o FROM url_sites").fetchone()
            cur_site_order = (max_order_row["max_o"] or 0) + 1 if max_order_row else 0
            for site in sites:
                name = str(site.get("name", "")).strip()
                url = str(site.get("url", "")).strip()
                if not name and not url:
                    continue
                db.execute("""
                    INSERT INTO url_sites
                    (name, url, notes, category, rating, game_url, l_url, enabled, sort_order)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    name,
                    url,
                    str(site.get("notes", "")).strip(),
                    str(site.get("category", "")).strip(),
                    normalize_rating(site.get("rating")),
                    str(site.get("gameUrl", "")).strip(),
                    str(site.get("lUrl", "")).strip(),
                    1 if site.get("enabled", True) else 0,
                    cur_site_order
                ))
                cur_site_order += 1

    return {
        "success": True,
        "categories_count": len(get_category_names()),
        "sites_count": len(get_sites()),
        "savedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

def get_summary_stats() -> Dict[str, Any]:
    """汇总统计指标"""
    with get_db() as db:
        sites_rows = db.execute("SELECT id, category, rating, enabled FROM url_sites").fetchall()
        total_sites = len(sites_rows)
        enabled_count = sum(1 for r in sites_rows if r["enabled"] == 1)
        disabled_count = total_sites - enabled_count

        cat_counts: Dict[str, int] = {}
        rating_counts: Dict[str, int] = {r: 0 for r in RATING_OPTIONS}

        for r in sites_rows:
            c = r["category"] or "未分类"
            cat_counts[c] = cat_counts.get(c, 0) + 1
            rat = normalize_rating(r["rating"])
            rating_counts[rat] = rating_counts.get(rat, 0) + 1

        cats = get_category_names()

        return {
            "total": total_sites,
            "enabled": enabled_count,
            "disabled": disabled_count,
            "categories_count": len(cats),
            "category_counts": cat_counts,
            "rating_counts": rating_counts,
        }
