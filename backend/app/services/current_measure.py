"""海流测量领域服务。

在通用资源骨架之上增加测量版本管理：海流值班员提交迟到更正时，原读数
（流速、流向）按原记录整体归档为历史版本，当前行切换为候选新版本，
流向文字始终原样保存，不做归一化或反向折算。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

VERSION_FIELD = "版本号"
HISTORY_FIELD = "版本历史"
SNAPSHOT_FIELDS = ("流速数据", "流向数据", "测量层次", "测量方法", "测量时间", "备注说明")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class CurrentMeasureService(BaseModuleService):
    MODULE = "current_measure"
    ENTITY = "海流数据"
    OPERATION_TERM = "开始测量"
    LIST_FIELDS = ["测量站点", "流速数据", "流向数据", "测量层次", "测量方法", "测量人", "测量时间", "备注说明"]
    REQUIRED_FIELDS = ["测量站点", "流速数据", "流向数据"]
    STATUS_ORDER = ["待测量", "已测量", "已校验", "数据异常"]
    ACTION_RULES = {"开始测量": "已测量", "提交数据": "已校验", "校验数据": "数据异常"}
    NEGATIVE_ACTIONS = []

    # ---- 版本字段归一化 -------------------------------------------------
    def _ensure_version_fields(self, row: dict[str, Any]) -> dict[str, Any]:
        row.setdefault(VERSION_FIELD, 1)
        row.setdefault(HISTORY_FIELD, [])
        return row

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        rows, total = super().list_entries(**kwargs)
        for row in rows:
            self._ensure_version_fields(row)
        return rows, total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        row = super().get_entry(entry_id)
        if row is not None:
            self._ensure_version_fields(row)
        return row

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is not None:
            self._ensure_version_fields(entry)
        return entry, missing

    # ---- 迟到更正 -------------------------------------------------------
    def correct_measure(
        self,
        entry_id: int,
        speed: str,
        direction: str,
        operator: str | None = None,
        remark: str | None = None,
    ) -> dict[str, Any]:
        """登记迟到更正：原读数整体归档，当前行升为新版本。

        流向按原记录保存，不做任何方向折算；新版本回到「已测量」，
        需重新提交校验后才能再次进入模拟选样。
        """
        row = store.find(self.MODULE, entry_id)
        if row is None:
            return {"ok": False, "entry": None, "message": f"{self.ENTITY} {entry_id} 不存在或已归档"}
        speed = (speed or "").strip()
        direction = (direction or "").strip()
        if not speed or not direction:
            return {"ok": False, "entry": row, "message": "迟到更正必须同时给出流速数据和流向数据"}

        self._ensure_version_fields(row)
        archived_version = int(row[VERSION_FIELD])
        archive: dict[str, Any] = {
            VERSION_FIELD: archived_version,
            "状态": row.get("status", ""),
            "归档时间": _now(),
            "归档原因": "海流值班员迟到更正",
        }
        for field in SNAPSHOT_FIELDS:
            archive[field] = row.get(field, "")
        row[HISTORY_FIELD].append(archive)

        row[VERSION_FIELD] = archived_version + 1
        row["流速数据"] = speed
        row["流向数据"] = direction  # 逆流方向按原记录保存，不折算
        row["status"] = "已测量"
        row["pending"] = True
        row["abnormal"] = False
        if operator:
            row["测量人"] = operator
        if remark:
            row["备注说明"] = remark.strip()
        return {
            "ok": True,
            "entry": row,
            "message": (
                f"海流数据 {entry_id} 迟到更正已登记：v{archived_version} 原读数已归档，"
                f"当前为 v{row[VERSION_FIELD]} 候选版本，待重新校验"
            ),
        }

    def version_snapshots(self, entry_id: int) -> list[dict[str, Any]] | None:
        """返回一条测量的全部版本（历史版本 + 当前版本），按版本号升序。"""
        row = store.find(self.MODULE, entry_id)
        if row is None:
            return None
        self._ensure_version_fields(row)
        snapshots = [dict(item) for item in row[HISTORY_FIELD]]
        current: dict[str, Any] = {
            VERSION_FIELD: int(row[VERSION_FIELD]),
            "状态": row.get("status", ""),
        }
        for field in SNAPSHOT_FIELDS:
            current[field] = row.get(field, "")
        snapshots.append(current)
        snapshots.sort(key=lambda item: int(item[VERSION_FIELD]))
        return snapshots

    def find_version(self, entry_id: int, version: int) -> dict[str, Any] | None:
        """按版本号取读数快照；找不到返回 None。"""
        snapshots = self.version_snapshots(entry_id)
        if not snapshots:
            return None
        for snapshot in snapshots:
            if int(snapshot[VERSION_FIELD]) == int(version):
                return snapshot
        return None
