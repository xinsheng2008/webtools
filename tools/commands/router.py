from __future__ import annotations

import json
from typing import List, Optional

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel

from core.plugin_manager import plugin_manager
from core.templates import templates
from tools.commands import service
from tools.commands.manifest import Manifest

router = APIRouter()
manifest = Manifest()


def _safe_json(data) -> str:
    """安全序列化 JSON 嵌入 HTML <script> 标签，防止 </script> 注入截断"""
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


class MachinePayload(BaseModel):
    name: str
    os_type: Optional[str] = "windows"
    description: Optional[str] = ""


class MachineReorderPayload(BaseModel):
    machine_ids: List[int]


class EntryPayload(BaseModel):
    machine_id: Optional[int] = None
    title: str
    summary: Optional[str] = ""
    folder_path: Optional[str] = ""
    command: str
    notes: Optional[str] = ""
    pinned: Optional[bool] = False


class PinPayload(BaseModel):
    pinned: Optional[bool] = None


@router.get("/", response_class=HTMLResponse)
async def commands_dashboard(request: Request):
    """电脑命令记录工具主界面"""
    machines = service.get_machines()
    entries = service.get_entries()
    stats = service.get_summary_stats()
    all_manifests = plugin_manager.get_all_manifests()
    platform_categories = plugin_manager.get_categories()

    return templates.TemplateResponse(
        request=request,
        name="commands/index.html",
        context={
            "manifest": manifest,
            "machines": machines,
            "machines_json": _safe_json(machines),
            "entries": entries,
            "entries_json": _safe_json(entries),
            "stats": stats,
            "tools": all_manifests,
            "tools_json": _safe_json([m.model_dump() for m in all_manifests]),
            "categories": platform_categories,
            "current_path": request.url.path,
        },
    )


# ==================== 全量数据 API ====================


@router.get("/api/data")
async def api_get_all_data():
    return JSONResponse(
        content={
            "machines": service.get_machines(),
            "entries": service.get_entries(),
            "stats": service.get_summary_stats(),
        }
    )


# ==================== 电脑分组 CRUD ====================


@router.get("/api/machines")
async def api_list_machines():
    return {"machines": service.get_machines()}


@router.post("/api/machines")
async def api_create_machine(payload: MachinePayload):
    try:
        machine = service.create_machine(payload.model_dump())
        return {"success": True, "machine": machine}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/api/machines/reorder")
async def api_reorder_machines(payload: MachineReorderPayload):
    machines = service.reorder_machines(payload.machine_ids)
    return {"success": True, "machines": machines}


@router.put("/api/machines/{machine_id}")
async def api_update_machine(machine_id: int, payload: MachinePayload):
    try:
        machine = service.update_machine(machine_id, payload.model_dump())
        return {"success": True, "machine": machine}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/machines/{machine_id}")
async def api_delete_machine(
    machine_id: int,
    delete_entries: bool = Query(False, description="是否同时删除该电脑下的所有命令记录"),
):
    ok = service.delete_machine(machine_id, delete_entries=delete_entries)
    if not ok:
        raise HTTPException(status_code=404, detail="电脑分组不存在或已删除")
    return {"success": True, "id": machine_id, "delete_entries": delete_entries}


# ==================== 命令记录 CRUD ====================


@router.get("/api/entries")
async def api_list_entries(
    machine_id: Optional[int] = None,
    ungrouped_only: bool = False,
    search: Optional[str] = None,
    pinned_only: bool = False,
):
    return service.get_entries(
        machine_id=machine_id,
        ungrouped_only=ungrouped_only,
        search=search,
        pinned_only=pinned_only,
    )


@router.post("/api/entries")
async def api_create_entry(payload: EntryPayload):
    try:
        entry = service.create_entry(payload.model_dump())
        return {"success": True, "entry": entry}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/api/entries/{entry_id}")
async def api_update_entry(entry_id: int, payload: EntryPayload):
    try:
        entry = service.update_entry(entry_id, payload.model_dump())
        return {"success": True, "entry": entry}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/entries/{entry_id}")
async def api_delete_entry(entry_id: int):
    ok = service.delete_entry(entry_id)
    if not ok:
        raise HTTPException(status_code=404, detail="命令记录不存在或已删除")
    return {"success": True, "id": entry_id}


@router.patch("/api/entries/{entry_id}/pin")
async def api_toggle_pin(entry_id: int, payload: Optional[PinPayload] = None):
    desired = payload.pinned if payload else None
    new_state = service.toggle_entry_pin(entry_id, pinned=desired)
    if new_state is None:
        raise HTTPException(status_code=404, detail="命令记录不存在")
    return {"success": True, "id": entry_id, "pinned": new_state}


# ==================== 备份导出与导入 ====================


@router.get("/export/json")
async def export_json():
    data = service.export_full_data()
    content = json.dumps(data, ensure_ascii=False, indent=2)
    return Response(
        content=content,
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="commands_backup.json"',
            "Content-Type": "application/json; charset=utf-8",
        },
    )


@router.post("/import/json")
async def import_json(file: UploadFile = File(...), mode: str = Query("merge")):
    if not file.filename or not file.filename.lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="仅支持导入 .json 格式备份文件")
    try:
        raw = await file.read()
        payload = json.loads(raw.decode("utf-8"))
        result = service.import_full_data(payload, mode=mode)
        return {
            "success": True,
            "message": f"成功导入 {result['machines_count']} 台电脑、{result['entries_count']} 条命令记录",
            "stats": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"导入失败: {str(e)}")
