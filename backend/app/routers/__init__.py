"""业务路由汇总。

注册顺序即匹配优先级：pipeline 与模型模拟/海流测量的专用路由必须排在通用
资源路由之前，否则 /api/simulation/* 等固定路径会被 /api/{module} 动态路由抢先匹配。
"""
from __future__ import annotations

from app.routers import current_measure, resource, simulation

ROUTERS = [simulation, current_measure, resource]
