"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class InputSheetPayload(BaseModel):
    """选样面板提交模拟输入单：只允许指定一条海流测量（流速流向同站同次绑定）。"""
    measure_id: int
    operator: str | None = None


class ReselectPayload(BaseModel):
    """重新选样：显式作废当前输入单并受理新候选。"""
    measure_id: int
    operator: str | None = None


class StartSimulationPayload(BaseModel):
    """启动模拟；receipt_no 为输入单回执编号，用于按回执重放。"""
    receipt_no: str | None = None


class CorrectionPayload(BaseModel):
    """海流迟到更正：新流速与新流向成对提交，流向按原文保存。"""
    speed: str
    direction: str
    operator: str | None = None
    remark: str | None = None
