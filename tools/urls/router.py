from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from core.plugin_manager import plugin_manager
from core.templates import templates
from tools.urls.manifest import Manifest
from tools.urls import service

router = APIRouter()
manifest = Manifest()

class SitePayload(BaseModel):
    id: Optional[int] = None
    name: str
    url: str
    notes: Optional[str] = ""
    category: Optional[str] = ""
    rating: Optional[str] = "一般"
    gameUrl: Optional[str] = ""
    lUrl: Optional[str] = ""
    enabled: Optional[bool] = True

class TogglePayload(BaseModel):
    enabled: Optional[bool] = None

class BatchTogglePayload(BaseModel):
    site_ids: List[int]
    enabled: bool

class BatchDeletePayload(BaseModel):
    site_ids: List[int]

class CategoryPayload(BaseModel):
    name: str

class CategoriesListPayload(BaseModel):
    categories: List[str]

@router.get("/", response_class=HTMLResponse)
async def urls_dashboard(request: Request):
    """网址批量管理器主交互页面"""
    url_categories = service.get_category_names()
    sites = service.get_sites()
    stats = service.get_summary_stats()
    all_manifests = plugin_manager.get_all_manifests()
    platform_categories = plugin_manager.get_categories()

    return templates.TemplateResponse(
        request=request,
        name="urls/index.html",
        context={
            "manifest": manifest,
            "url_categories": url_categories,
            "url_categories_json": json.dumps(url_categories, ensure_ascii=False),
            "sites": sites,
            "sites_json": json.dumps(sites, ensure_ascii=False),
            "stats": stats,
            "tools": all_manifests,
            "tools_json": json.dumps([m.model_dump() for m in all_manifests], ensure_ascii=False),
            "categories": platform_categories,
            "current_path": request.url.path,
        }
    )

# ==================== 100% 兼容原版 2url 的全量数据 API ====================

@router.get("/api/data")
async def api_get_all_data():
    """获取全量数据 JSON（完全兼容原版 index.html 调用的 /api/data 端点）"""
    data = service.export_full_data()
    return JSONResponse(content=data)

@router.put("/api/data")
async def api_put_all_data(request: Request):
    """全量覆盖/同步数据（完全兼容原版 index.html 调用的 /api/data 端点）"""
    try:
        body = await request.json()
        result = service.import_full_data(body, mode="replace")
        return {
            "status": "ok",
            "message": "数据已成功保存至 SQLite",
            "savedAt": result["savedAt"],
            "data": service.export_full_data()
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# ==================== 细粒度 RESTful 接口（现代化即时同步） ====================

@router.get("/api/sites")
async def api_list_sites(
    category: Optional[str] = None,
    search: Optional[str] = None,
    rating: Optional[str] = None,
    enabled_only: Optional[bool] = None,
):
    """多维度筛选获取网址列表"""
    return service.get_sites(category=category, search=search, rating=rating, enabled_only=enabled_only)

@router.post("/api/sites")
async def api_create_site(payload: SitePayload):
    """创建新网址"""
    try:
        created = service.create_site(payload.model_dump())
        return {"success": True, "site": created}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.put("/api/sites/{site_id}")
async def api_update_site(site_id: int, payload: SitePayload):
    """更新指定网址"""
    try:
        updated = service.update_site(site_id, payload.model_dump())
        return {"success": True, "site": updated}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.delete("/api/sites/{site_id}")
async def api_delete_site(site_id: int):
    """删除指定网址"""
    success = service.delete_site(site_id)
    if not success:
        raise HTTPException(status_code=404, detail="网址不存在或已删除")
    return {"success": True, "id": site_id}

@router.patch("/api/sites/{site_id}/toggle")
async def api_toggle_site(site_id: int, payload: Optional[TogglePayload] = None):
    """即时切换单个网址的启用/禁用状态"""
    desired = payload.enabled if payload else None
    new_state = service.toggle_site_enabled(site_id, enabled=desired)
    return {"success": True, "id": site_id, "enabled": new_state}

@router.get("/api/categories")
async def api_list_categories():
    """获取所有分类"""
    return {
        "categories": service.get_category_names(),
        "details": service.get_categories_detail()
    }

@router.post("/api/categories")
async def api_add_category(payload: CategoryPayload):
    """添加新分类"""
    success = service.add_category(payload.name)
    if not success:
        raise HTTPException(status_code=400, detail="分类名称不能为空")
    return {"success": True, "categories": service.get_category_names()}

@router.put("/api/categories")
async def api_save_categories(payload: CategoriesListPayload):
    """批量更新/重命名/删除分类"""
    try:
        updated_cats = service.save_categories(payload.categories)
        return {"success": True, "categories": updated_cats}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/api/batch/toggle")
async def api_batch_toggle(payload: BatchTogglePayload):
    """批量切换启用状态"""
    affected = service.batch_toggle_sites(payload.site_ids, payload.enabled)
    return {"success": True, "affected": affected}

@router.post("/api/batch/delete")
async def api_batch_delete(payload: BatchDeletePayload):
    """批量删除网址"""
    affected = service.batch_delete_sites(payload.site_ids)
    return {"success": True, "affected": affected}

@router.get("/api/stats")
async def api_get_stats():
    """获取统计指标"""
    return service.get_summary_stats()

# ==================== 备份导入与导出 ====================

@router.get("/export/json")
async def export_json():
    """导出 data.json 备份文件"""
    data = service.export_full_data()
    content = json.dumps(data, ensure_ascii=False, indent=2)
    return Response(
        content=content,
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="data.json"',
            "Content-Type": "application/json; charset=utf-8"
        }
    )

@router.post("/import/json")
async def import_json(file: UploadFile = File(...), mode: str = Query("replace")):
    """上传本地 JSON 导入至 SQLite（支持 replace 或 merge 模式）"""
    if not file.filename.endswith(".json"):
        raise HTTPException(status_code=400, detail="仅支持导入 .json 格式文件")

    try:
        raw = await file.read()
        payload = json.loads(raw.decode("utf-8"))
        result = service.import_full_data(payload, mode=mode)
        return {
            "success": True,
            "message": f"成功导入 {result['sites_count']} 个网址，{result['categories_count']} 个分类",
            "stats": result
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"导入失败: {str(e)}")
