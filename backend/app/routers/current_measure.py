"""海流测量专用路由：迟到更正与版本快照查询。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas import CorrectionPayload
from app.services import service_for
from app.services.current_measure import CurrentMeasureService

router = APIRouter(prefix="/api/current-measure", tags=["海流测量版本"])

service: CurrentMeasureService = service_for("current_measure")  # type: ignore[assignment]


@router.get("/{measure_id}/versions")
def versions(measure_id: int) -> dict[str, Any]:
    snapshots = service.version_snapshots(measure_id)
    if snapshots is None:
        raise HTTPException(status_code=404, detail=f"海流数据 {measure_id} 不存在或已归档")
    return {"measure_id": measure_id, "versions": snapshots}


@router.post("/{measure_id}/corrections")
def correct_measure(measure_id: int, payload: CorrectionPayload) -> dict[str, Any]:
    result = service.correct_measure(
        measure_id, payload.speed, payload.direction, payload.operator, payload.remark)
    if result["entry"] is None:
        raise HTTPException(status_code=404, detail=result["message"])
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["message"])
    return {"ok": True, "message": result["message"], "entry": result["entry"]}
