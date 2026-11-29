"""模型模拟领域服务。

模拟输入不再是一段自由文字，而是一份「海流模拟输入单」：

- 流速与流向必须取自同一条已校验海流测量（同站同次绑定，不允许拼接
  不同站点的两条记录）；
- 受理输入单时把当时的流速、流向、版本号冻结进单据，后续测量更正只
  产生候选新版本，不覆盖已受理/已完成模拟的老结果；
- 同一轮模拟重复提交只保留一份输入单，第二次直接回显已受理版本；
- 启动模拟时若存在已受理输入单即可按冻结向量运行，否则必须回到选样；
- 复算始终读取输入单冻结的同一读数，与测量当前版本无关。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.services.current_measure import CurrentMeasureService, VERSION_FIELD
from app.store import store

SHEET_FIELD = "海流输入单"
VERIFIED_STATUS = "已校验"
MEASURE_MODULE = "current_measure"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class ModelSimulationService(BaseModuleService):
    MODULE = "model_simulation"
    ENTITY = "模拟记录"
    OPERATION_TERM = "开始模拟"
    LIST_FIELDS = ["模拟主题", "模型类型", "输入参数", "模拟结果", "验证状态", "操作人", "模拟日期", "备注说明"]
    REQUIRED_FIELDS = ["模拟主题", "模型类型", "输入参数"]
    STATUS_ORDER = ["待模拟", "模拟中", "已提交", "已验证"]
    ACTION_RULES = {"开始模拟": "模拟中", "提交结果": "已提交", "验证结果": "已验证"}
    NEGATIVE_ACTIONS = []

    def __init__(self) -> None:
        self._current_svc = CurrentMeasureService()

    # ---- 输入单字段归一化 -----------------------------------------------
    def _ensure_sheet_field(self, row: dict[str, Any]) -> dict[str, Any]:
        row.setdefault(SHEET_FIELD, None)
        return row

    def list_entries(self, **kwargs: Any) -> tuple[list[dict[str, Any]], int]:
        rows, total = super().list_entries(**kwargs)
        for row in rows:
            self._ensure_sheet_field(row)
        return rows, total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        row = super().get_entry(entry_id)
        if row is not None:
            self._ensure_sheet_field(row)
        return row

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super().create_entry(values)
        if entry is not None:
            self._ensure_sheet_field(entry)
        return entry, missing

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        # 通用动作通道也要守住输入合法性：没有海流输入单不得启动模拟。
        if action == "开始模拟":
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            self._ensure_sheet_field(entry)
            if not entry[SHEET_FIELD]:
                return None, "尚未受理海流模拟输入单，请先在选样面板选择同站同次已校验测量"
        return super().run_action(entry_id, action)

    # ---- 选样面板数据 ---------------------------------------------------
    def current_candidates(self, station: str | None = None) -> list[dict[str, Any]]:
        """选样面板可选的海流测量：只列已校验记录，流速流向来自同一条记录。"""
        rows, _ = self._current_svc.list_entries(size=10_000)
        candidates: list[dict[str, Any]] = []
        for row in rows:
            if row.get("status") != VERIFIED_STATUS:
                continue
            if not str(row.get("流速数据", "")).strip() or not str(row.get("流向数据", "")).strip():
                continue
            if station and station.casefold() not in str(row.get("测量站点", "")).casefold():
                continue
            candidates.append({
                "测量记录ID": row["id"],
                "测量站点": row.get("测量站点", ""),
                "流速数据": row.get("流速数据", ""),
                "流向数据": row.get("流向数据", ""),
                VERSION_FIELD: int(row.get(VERSION_FIELD, 1)),
                "测量层次": row.get("测量层次", ""),
                "测量方法": row.get("测量方法", ""),
                "测量人": row.get("测量人", ""),
                "测量时间": row.get("测量时间", ""),
                "状态": row.get("status", ""),
            })
        return candidates

    # ---- 输入单受理（幂等） ---------------------------------------------
    def submit_input(
        self,
        simulation_id: int,
        measure_id: int,
        operator: str | None = None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """用一条已校验海流测量提交模拟输入单。

        返回 (模拟记录, 受理说明)。同一轮重复提交同一条候选时不新建单据，
        直接回显已受理输入版本；重复提交指向另一条候选会被明确拒绝，
        换数据必须走显式重选。
        """
        entry = store.find(self.MODULE, simulation_id)
        if entry is None:
            return None, {"ok": False, "message": f"{self.ENTITY} {simulation_id} 不存在或已归档"}
        self._ensure_sheet_field(entry)

        measure = store.find(MEASURE_MODULE, measure_id)
        if measure is None:
            return entry, {"ok": False, "message": f"海流数据 {measure_id} 不存在或已归档"}
        self._current_svc._ensure_version_fields(measure)
        if measure.get("status") != VERIFIED_STATUS:
            return entry, {
                "ok": False,
                "message": f"海流数据 {measure_id} 当前状态为「{measure.get('status')}」，只有已校验测量才能进入输入单",
            }
        speed = str(measure.get("流速数据", "")).strip()
        direction = str(measure.get("流向数据", "")).strip()
        if not speed or not direction:
            return entry, {"ok": False, "message": "该测量缺少流速或流向读数，无法组成合法输入单"}

        existing = entry[SHEET_FIELD]
        if existing:
            if int(existing["测量记录ID"]) == measure_id and int(existing["版本号"]) == int(measure[VERSION_FIELD]):
                return entry, {
                    "ok": True,
                    "already_accepted": True,
                    "message": "本轮模拟已受理过该输入单，未重复生成，回显已受理输入版本",
                    "输入单": existing,
                }
            return entry, {
                "ok": False,
                "already_accepted": True,
                "message": (
                    f"本轮已受理输入单（海流数据 {existing['测量记录ID']} v{existing['版本号']}），"
                    "不能直接拼接另一条记录；如需更换请执行重新选样"
                ),
                "输入单": existing,
            }

        sheet: dict[str, Any] = {
            "输入单编号": self._next_sheet_no(),
            "测量记录ID": measure_id,
            "测量站点": measure.get("测量站点", ""),
            "流速数据": speed,
            "流向数据": direction,
            "版本号": int(measure[VERSION_FIELD]),
            "测量层次": measure.get("测量层次", ""),
            "测量方法": measure.get("测量方法", ""),
            "测量时间": measure.get("测量时间", ""),
            "受理时间": _now(),
            "受理人": operator or entry.get("操作人") or "",
            "状态": "已受理",
        }
        entry[SHEET_FIELD] = sheet
        entry["输入参数"] = self._describe_sheet(sheet)
        return entry, {
            "ok": True,
            "already_accepted": False,
            "message": (
                f"海流模拟输入单 {sheet['输入单编号']} 已受理：{sheet['测量站点']} "
                f"v{sheet['版本号']}，流速 {speed}，流向 {direction}"
            ),
            "输入单": sheet,
        }

    def reselect_input(
        self,
        simulation_id: int,
        measure_id: int,
        operator: str | None = None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """显式重新选样：旧输入单归档保留，新候选受理为当前输入单。

        模拟一旦启动（模拟中/已提交/已验证），采用的输入即冻结，不允许
        再重选；需要换读数必须另开一轮模拟，保证任一完成的模拟始终只
        引用一组明确且合法的海流输入。
        """
        entry = store.find(self.MODULE, simulation_id)
        if entry is None:
            return None, {"ok": False, "message": f"{self.ENTITY} {simulation_id} 不存在或已归档"}
        self._ensure_sheet_field(entry)
        if entry.get("status") != "待模拟":
            return entry, {
                "ok": False,
                "message": (
                    f"模拟当前状态为「{entry.get('status')}」，已采用输入单冻结，不能重新选样；"
                    "如需更换海流读数请另开一轮模拟"
                ),
                "输入单": entry[SHEET_FIELD],
            }

        measure = store.find(MEASURE_MODULE, measure_id)
        if measure is None:
            return entry, {"ok": False, "message": f"海流数据 {measure_id} 不存在或已归档"}
        self._current_svc._ensure_version_fields(measure)
        if measure.get("status") != VERIFIED_STATUS:
            return entry, {
                "ok": False,
                "message": f"海流数据 {measure_id} 当前状态为「{measure.get('status')}」，只有已校验测量才能进入输入单",
            }
        speed = str(measure.get("流速数据", "")).strip()
        direction = str(measure.get("流向数据", "")).strip()
        if not speed or not direction:
            return entry, {"ok": False, "message": "该测量缺少流速或流向读数，无法组成合法输入单"}

        old = entry[SHEET_FIELD]
        history = entry.setdefault("输入单历史", [])
        if old:
            archived = dict(old)
            archived["状态"] = "已作废"
            archived["作废时间"] = _now()
            history.append(archived)

        sheet: dict[str, Any] = {
            "输入单编号": self._next_sheet_no(),
            "测量记录ID": measure_id,
            "测量站点": measure.get("测量站点", ""),
            "流速数据": speed,
            "流向数据": direction,
            "版本号": int(measure[VERSION_FIELD]),
            "测量层次": measure.get("测量层次", ""),
            "测量方法": measure.get("测量方法", ""),
            "测量时间": measure.get("测量时间", ""),
            "受理时间": _now(),
            "受理人": operator or entry.get("操作人") or "",
            "状态": "已受理",
        }
        entry[SHEET_FIELD] = sheet
        entry["输入参数"] = self._describe_sheet(sheet)
        return entry, {
            "ok": True,
            "message": f"已重新选样，新输入单 {sheet['输入单编号']} 受理，旧输入单已归档",
            "输入单": sheet,
        }

    def input_detail(self, simulation_id: int) -> dict[str, Any] | None:
        """模型详情里的输入单视图：当前单据、历史单据，以及测量侧候选版本提示。"""
        entry = store.find(self.MODULE, simulation_id)
        if entry is None:
            return None
        self._ensure_sheet_field(entry)
        sheet = entry[SHEET_FIELD]
        candidate_versions: list[dict[str, Any]] = []
        newer_available = False
        if sheet:
            snapshots = self._current_svc.version_snapshots(int(sheet["测量记录ID"])) or []
            for snapshot in snapshots:
                candidate_versions.append({
                    "版本号": snapshot[VERSION_FIELD],
                    "流速数据": snapshot.get("流速数据", ""),
                    "流向数据": snapshot.get("流向数据", ""),
                    "状态": snapshot.get("状态", ""),
                })
                if int(snapshot[VERSION_FIELD]) > int(sheet["版本号"]):
                    newer_available = True
        return {
            "模拟记录ID": simulation_id,
            "模拟主题": entry.get("模拟主题", ""),
            "状态": entry.get("status", ""),
            "输入单": sheet,
            "输入单历史": list(entry.get("输入单历史", [])),
            "测量侧候选版本": candidate_versions,
            "存在更新候选版本": newer_available,
        }

    # ---- 启动裁决与复算 -------------------------------------------------
    def start_simulation(
        self,
        simulation_id: int,
        receipt_no: str | None = None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """启动模拟并给出明确裁决。

        - 有已受理输入单：按冻结的流速/流向运行，迟到更正不影响本次；
        - 无输入单：拒绝启动，必须回到选样面板重选；
        - receipt_no 用于回执重放：编号对得上时按同一输入单幂等重放。
        无论启动请求是否失败，输入单冻结的向量都保留在模型详情里。
        """
        entry = store.find(self.MODULE, simulation_id)
        if entry is None:
            return None, {"ok": False, "can_proceed": False, "message": f"{self.ENTITY} {simulation_id} 不存在或已归档"}
        self._ensure_sheet_field(entry)
        sheet = entry[SHEET_FIELD]
        if not sheet:
            return entry, {
                "ok": False,
                "can_proceed": False,
                "must_reselect": True,
                "message": "没有已受理的海流输入单，不能启动模拟，请回到选样面板选择同站同次已校验测量",
            }
        if receipt_no and str(receipt_no) != str(sheet["输入单编号"]):
            return entry, {
                "ok": False,
                "can_proceed": False,
                "must_reselect": True,
                "message": f"回执 {receipt_no} 与本轮已受理输入单 {sheet['输入单编号']} 不一致，请核对后重放或重新选样",
                "输入单": sheet,
            }

        snapshots = self._current_svc.version_snapshots(int(sheet["测量记录ID"])) or []
        current_version = max((int(item[VERSION_FIELD]) for item in snapshots), default=int(sheet["版本号"]))
        superseded = current_version > int(sheet["版本号"])

        if entry.get("status") == "待模拟":
            entry["status"] = "模拟中"
            entry["pending"] = True
        adopted = dict(sheet)
        adopted["状态"] = "已采用"
        entry[SHEET_FIELD] = adopted
        entry["模拟日期"] = entry.get("模拟日期") or _now()[:10]

        return entry, {
            "ok": True,
            "can_proceed": True,
            "must_reselect": False,
            "replayed": bool(receipt_no),
            "message": (
                f"按已受理输入单 {sheet['输入单编号']} 冻结读数启动（流速 {sheet['流速数据']}、"
                f"流向 {sheet['流向数据']}，v{sheet['版本号']}）；测量侧迟到更正不影响本次运行"
                if superseded
                else f"按已受理输入单 {sheet['输入单编号']} 启动，采用流速 {sheet['流速数据']}、流向 {sheet['流向数据']}"
            ),
            "输入单": adopted,
            "采用版本号": int(sheet["版本号"]),
            "测量侧最新版本号": current_version,
            "存在迟到更正": superseded,
            "回执编号": sheet["输入单编号"],
        }

    def recompute(self, simulation_id: int) -> tuple[dict[str, Any] | None, dict[str, Any]]:
        """验证入口复算：始终用输入单冻结的同一读数，与测量当前版本无关。"""
        entry = store.find(self.MODULE, simulation_id)
        if entry is None:
            return None, {"ok": False, "message": f"{self.ENTITY} {simulation_id} 不存在或已归档"}
        self._ensure_sheet_field(entry)
        sheet = entry[SHEET_FIELD]
        if not sheet:
            return entry, {"ok": False, "must_reselect": True, "message": "没有已受理输入单，无法复算，请先完成选样"}
        try:
            speed = float(sheet["流速数据"])
        except (TypeError, ValueError):
            speed = 0.0
        # 复算结果只由冻结读数决定，保证更正前后复算一致。
        result_value = round(speed * 10.0, 4)
        return entry, {
            "ok": True,
            "message": f"按输入单 {sheet['输入单编号']} 冻结读数复算完成",
            "输入单": dict(sheet),
            "采用读数": {
                "测量记录ID": sheet["测量记录ID"],
                "测量站点": sheet["测量站点"],
                "流速数据": sheet["流速数据"],
                "流向数据": sheet["流向数据"],
                "版本号": sheet["版本号"],
            },
            "复算结果": f"复算特征值 {result_value}（基于冻结流速 {sheet['流速数据']}、流向 {sheet['流向数据']}）",
        }

    # ---- 内部工具 -------------------------------------------------------
    def _next_sheet_no(self) -> str:
        rows = store.rows(self.MODULE)
        existing_numbers: list[int] = []
        for row in rows:
            sheet = row.get(SHEET_FIELD)
            if sheet and str(sheet.get("输入单编号", "")).startswith("SI-"):
                try:
                    existing_numbers.append(int(str(sheet["输入单编号"]).split("-", 1)[1]))
                except ValueError:
                    continue
            for old in row.get("输入单历史", []):
                if str(old.get("输入单编号", "")).startswith("SI-"):
                    try:
                        existing_numbers.append(int(str(old["输入单编号"]).split("-", 1)[1]))
                    except ValueError:
                        pass
        return f"SI-{max(existing_numbers, default=0) + 1:04d}"

    @staticmethod
    def _describe_sheet(sheet: dict[str, Any]) -> str:
        return (
            f"海流输入单{sheet['输入单编号']}：{sheet['测量站点']} v{sheet['版本号']}，"
            f"流速 {sheet['流速数据']} m/s，流向 {sheet['流向数据']}"
        )
