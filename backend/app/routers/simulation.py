"""模型模拟专用路由：海流选样、输入单受理/重选、启动裁决与复算。

这些路径在 main.py 中先于通用资源路由注册，避免被 /api/{module} 动态路由抢占。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import InputSheetPayload, ReselectPayload, StartSimulationPayload
from app.services import service_for
from app.services.model_simulation import ModelSimulationService

router = APIRouter(prefix="/api/simulation", tags=["模型模拟输入单"])

service: ModelSimulationService = service_for("model_simulation")  # type: ignore[assignment]


@router.get("/candidates")
def candidates(station: str | None = Query(default=None)) -> dict[str, Any]:
    """选样面板数据：只返回已校验、流速流向齐全的海流测量。"""
    return {"items": service.current_candidates(station)}


@router.get("/{simulation_id}/input")
def input_detail(simulation_id: int) -> dict[str, Any]:
    detail = service.input_detail(simulation_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"模拟记录 {simulation_id} 不存在或已归档")
    return detail


@router.post("/{simulation_id}/input")
def submit_input(simulation_id: int, payload: InputSheetPayload) -> dict[str, Any]:
    entry, result = service.submit_input(simulation_id, payload.measure_id, payload.operator)
    if entry is None:
        raise HTTPException(status_code=404, detail=result["message"])
    result["entry"] = entry
    return result


@router.put("/{simulation_id}/input")
def reselect_input(simulation_id: int, payload: ReselectPayload) -> dict[str, Any]:
    entry, result = service.reselect_input(simulation_id, payload.measure_id, payload.operator)
    if entry is None:
        raise HTTPException(status_code=404, detail=result["message"])
    result["entry"] = entry
    return result


@router.post("/{simulation_id}/start")
def start_simulation(simulation_id: int, payload: StartSimulationPayload) -> dict[str, Any]:
    entry, result = service.start_simulation(simulation_id, payload.receipt_no)
    if entry is None:
        raise HTTPException(status_code=404, detail=result["message"])
    result["entry"] = entry
    return result


@router.post("/{simulation_id}/recompute")
def recompute(simulation_id: int) -> dict[str, Any]:
    entry, result = service.recompute(simulation_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=result["message"])
    result["entry"] = entry
    return result
