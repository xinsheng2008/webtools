from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response

from core.plugin_manager import plugin_manager
from core.templates import templates
from tools.farm.manifest import Manifest
from tools.farm.parser import parse_mhtml_content
from tools.farm.service import (
    calculate_custom_yield,
    export_crops_csv,
    get_crop_history,
    get_crop_yield_analysis,
    get_farm_stats,
    get_xlsx_file_bytes,
    save_crops_data,
)

router = APIRouter()
manifest = Manifest()

@router.get("/", response_class=HTMLResponse)
async def farm_dashboard(
    request: Request, 
    search: Optional[str] = None,
    category: str = Query("all"),
    plot_mode: str = Query("base"),
    sort_by: str = Query("upgraded_hourly_desc"),
):
    """农场作物收益分析与计算大厅主页面"""
    crops = get_crop_yield_analysis(
        search=search, 
        category=category, 
        plot_mode=plot_mode, 
        sort_by=sort_by
    )
    stats = get_farm_stats()
    categories = plugin_manager.get_categories()
    all_manifests = plugin_manager.get_all_manifests()

    return templates.TemplateResponse(
        request=request,
        name="farm/index.html",
        context={
            "manifest": manifest,
            "crops": crops,
            "stats": stats,
            "search": search or "",
            "category": category,
            "plot_mode": plot_mode,
            "sort_by": sort_by,
            "categories": categories,
            "tools": all_manifests,
            "tools_json": json.dumps([m.model_dump() for m in all_manifests], ensure_ascii=False),
            "current_path": request.url.path,
        }
    )

@router.post("/upload", response_class=HTMLResponse)
async def upload_farm_file(
    request: Request,
    file: UploadFile = File(...),
    category: str = Query("all"),
    plot_mode: str = Query("base"),
    sort_by: str = Query("upgraded_hourly_desc"),
):
    """处理 MHTML/HTML 网页文件上传、解析、入库并自动同步回写 XLSX"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="未选择上传文件")

    try:
        content = await file.read()
        crops = parse_mhtml_content(content)
        result = save_crops_data(crops, file.filename)
    except Exception as exc:
        # 如果是 HTMX 请求，返回内联错误提示
        if request.headers.get("HX-Request"):
            return HTMLResponse(
                f"""<div class="alert alert-error text-xs shadow-lg mb-4 animate-bounce">
                    <span>❌ 上传处理失败: {str(exc)}</span>
                </div>""",
                status_code=400,
            )
        raise HTTPException(status_code=400, detail=str(exc))

    # 判断是否为 HTMX 局部请求
    if request.headers.get("HX-Request"):
        updated_crops = get_crop_yield_analysis(
            category=category, 
            plot_mode=plot_mode, 
            sort_by=sort_by
        )
        stats = get_farm_stats()
        return templates.TemplateResponse(
            request=request,
            name="farm/partials/crop_table.html",
            context={
                "crops": updated_crops,
                "stats": stats,
                "plot_mode": plot_mode,
                "category": category,
                "sort_by": sort_by,
                "alert": {
                    "type": "success",
                    "msg": f"✅ 成功解析 {result['total_parsed']} 种作物，本次更新 {result['changed_count']} 种现价，已同步联动收益模型与 XLSX！"
                }
            }
        )

    # 兜底常规表单刷新
    return templates.TemplateResponse(
        request=request,
        name="farm/index.html",
        context={
            "manifest": manifest,
            "crops": get_crop_yield_analysis(category=category, plot_mode=plot_mode, sort_by=sort_by),
            "stats": get_farm_stats(),
            "category": category,
            "plot_mode": plot_mode,
            "sort_by": sort_by,
            "categories": plugin_manager.get_categories(),
            "tools": plugin_manager.get_all_manifests(),
            "tools_json": json.dumps([m.model_dump() for m in plugin_manager.get_all_manifests()], ensure_ascii=False),
            "current_path": request.url.path,
            "toast": f"成功更新 {result['changed_count']} 个作物数据并同步收益计算",
        }
    )

@router.get("/table", response_class=HTMLResponse)
async def farm_table_partial(
    request: Request, 
    search: Optional[str] = Query(None),
    category: str = Query("all"),
    plot_mode: str = Query("base"),
    sort_by: str = Query("upgraded_hourly_desc"),
):
    """HTMX 局部刷新收益测算表格（支持搜索、分类、地块模式、多维排序）"""
    crops = get_crop_yield_analysis(
        search=search, 
        category=category, 
        plot_mode=plot_mode, 
        sort_by=sort_by
    )
    stats = get_farm_stats()
    return templates.TemplateResponse(
        request=request,
        name="farm/partials/crop_table.html",
        context={
            "crops": crops,
            "stats": stats,
            "search": search or "",
            "category": category,
            "plot_mode": plot_mode,
            "sort_by": sort_by,
        }
    )

@router.get("/api/calculate", response_class=JSONResponse)
async def api_calculate_yield(
    crop: str = Query(...),
    lands: int = Query(1, ge=1, le=100),
    hours: float = Query(24.0, ge=0.5, le=720.0),
    is_upgraded: bool = Query(False),
    plot_mode: str = Query("base"),
    custom_price: Optional[float] = Query(None),
):
    """智能种植收益测算计算器 API"""
    try:
        upg = is_upgraded or (plot_mode in ("upgraded", "tier7"))
        result = calculate_custom_yield(
            crop_name=crop,
            land_count=lands,
            hours_available=hours,
            is_upgraded=upg,
            custom_price=custom_price,
        )
        return JSONResponse(result)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/api/history", response_class=JSONResponse)
async def get_history_api(crop: str = Query(...)):
    """获取指定作物的历史价格轨迹 JSON"""
    history = get_crop_history(crop)
    return JSONResponse({"crop": crop, "history": history})

@router.get("/api/history-modal", response_class=HTMLResponse)
async def get_history_modal(request: Request, crop: str = Query(...)):
    """获取指定作物的收益详情与历史价格走势弹窗 HTML 片段"""
    history = get_crop_history(crop)
    crop_details = get_crop_yield_analysis(search=crop, plot_mode="base")
    crop_info = next((c for c in crop_details if c["name"] == crop), crop_details[0] if crop_details else None)

    return templates.TemplateResponse(
        request=request,
        name="farm/partials/history_modal.html",
        context={
            "crop": crop,
            "crop_info": crop_info,
            "history": history,
        }
    )

@router.get("/export/csv")
async def export_csv():
    """导出全部作物收益分析与最新价格为 CSV 文件"""
    csv_data = export_crops_csv()
    filename = "farm_crop_yield_analysis.csv"
    return Response(
        content=csv_data.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

@router.get("/export/xlsx")
async def export_xlsx():
    """导出/下载与收益分析模型完全同步的 Farming_Crop_Yield_Analysis.xlsx 文件"""
    xlsx_bytes = get_xlsx_file_bytes()
    filename = "Farming_Crop_Yield_Analysis.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
