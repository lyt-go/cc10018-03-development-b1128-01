"""模型模拟海流输入单的端到端验收测试。

覆盖业务规则：
1. 流速与流向必须出自同站同次已校验测量，不能拼接不同站点的两条记录；
2. 迟到更正归档原版本、产生候选新版本，逆流方向按原记录保存；
3. 同一轮模拟重复提交只生成一份输入单，第二次回显已受理输入版本；
4. 开始模拟与迟到更正交错时，模拟台明确裁决能否按已受理输入运行；
5. 已验证/已完成模拟始终引用冻结的同一读数，后续更正不覆盖老结果，
   验证入口可凭同一读数复算；
6. 启动请求失败或响应中断后，重开模型详情仍能看到已采用的流速与流向；
7. 用输入单回执重放启动，并复算一轮更正前已验证的结果。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

STATION = "黄海验收站"


def _register_measure(speed: str, direction: str) -> int:
    """登记一条海流测量并推进到「已校验」，返回记录 ID。"""
    resp = client.post("/api/current_measure", json={"values": {
        "测量站点": STATION,
        "流速数据": speed,
        "流向数据": direction,
        "测量层次": "表层",
        "测量方法": "ADCP",
        "测量人": "赵海流",
        "测量时间": "2026-11-29",
        "备注说明": "验收场景测量",
    }})
    assert resp.status_code == 200 and resp.json()["ok"] is True
    measure_id = resp.json()["entry"]["id"]
    action = client.post(f"/api/current_measure/{measure_id}/actions", json={"action": "开始测量"})
    assert action.json()["ok"] is True
    verify = client.post(f"/api/current_measure/{measure_id}/actions", json={"action": "提交数据"})
    assert verify.json()["ok"] is True
    assert verify.json()["entry"]["status"] == "已校验"
    return measure_id


def _register_simulation(topic: str = "验收环流模拟") -> int:
    resp = client.post("/api/model_simulation", json={"values": {
        "模拟主题": topic,
        "模型类型": "FVCOM",
        "输入参数": "待选样",
        "模拟结果": "",
        "验证状态": "待模拟",
        "操作人": "孙模型",
        "模拟日期": "2026-11-29",
        "备注说明": "验收场景",
    }})
    assert resp.status_code == 200 and resp.json()["ok"] is True
    sim_id = resp.json()["entry"]["id"]
    assert client.get(f"/api/model_simulation/{sim_id}").json()["status"] == "待模拟"
    return sim_id


@pytest.fixture()
def two_measures() -> tuple[int, int]:
    """同站两次测量：东流 0.45 与西流 0.30（逆流方向按原记录保存）。"""
    east = _register_measure("0.45", "东流")
    west = _register_measure("0.30", "西流")
    return east, west


class TestCurrentMeasureVersioning:
    """海流测量迟到更正与版本快照。"""

    def test_late_correction_archives_original_and_creates_candidate(self, two_measures):
        east, _ = two_measures
        resp = client.post(f"/api/current-measure/{east}/corrections", json={
            "speed": "0.40", "direction": "东偏北10°", "operator": "赵海流",
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        entry = body["entry"]
        assert entry["版本号"] == 2
        assert entry["流速数据"] == "0.40"
        assert entry["流向数据"] == "东偏北10°"
        # 候选新版本必须重新校验，不能直接被选样
        assert entry["status"] == "已测量"

        versions = client.get(f"/api/current-measure/{east}/versions").json()["versions"]
        assert [v["版本号"] for v in versions] == [1, 2]
        v1 = versions[0]
        assert v1["流速数据"] == "0.45"
        assert v1["流向数据"] == "东流"
        assert v1["状态"] == "已校验"

    def test_reverse_flow_direction_kept_verbatim(self, two_measures):
        _, west = two_measures
        detail = client.get(f"/api/current-measure/{west}/versions").json()
        assert detail["versions"][0]["流向数据"] == "西流"
        # 更正为相反方向时同样原样保存，不做 180° 折算
        resp = client.post(f"/api/current-measure/{west}/corrections", json={
            "speed": "0.31", "direction": "东流",
        })
        assert resp.json()["entry"]["流向数据"] == "东流"
        history = client.get(f"/api/current-measure/{west}/versions").json()["versions"]
        assert [v["流向数据"] for v in history] == ["西流", "东流"]

    def test_correction_requires_speed_and_direction(self, two_measures):
        east, _ = two_measures
        resp = client.post(f"/api/current-measure/{east}/corrections", json={
            "speed": "", "direction": "东流",
        })
        assert resp.status_code == 400


class TestSimulationInputSelection:
    """选样面板与输入单受理规则。"""

    def test_candidates_only_verified_measures(self, two_measures):
        east, west = two_measures
        items = client.get("/api/simulation/candidates").json()["items"]
        ids = {item["测量记录ID"] for item in items}
        assert {east, west} <= ids
        for item in items:
            if item["测量记录ID"] in (east, west):
                assert item["状态"] == "已校验"
                assert item["流速数据"] and item["流向数据"]

        # 迟到更正后的候选版本未重新校验，应从选样面板消失
        client.post(f"/api/current-measure/{east}/corrections", json={"speed": "0.40", "direction": "东偏北10°"})
        items_after = client.get("/api/simulation/candidates").json()["items"]
        assert east not in {item["测量记录ID"] for item in items_after}
        assert west in {item["测量记录ID"] for item in items_after}

    def test_submit_freezes_single_measure_reading(self, two_measures):
        east, _ = two_measures
        sim_id = _register_simulation()
        resp = client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east})
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True and body["already_accepted"] is False
        sheet = body["输入单"]
        assert sheet["测量记录ID"] == east
        assert sheet["测量站点"] == STATION
        assert sheet["流速数据"] == "0.45"
        assert sheet["流向数据"] == "东流"
        assert sheet["版本号"] == 1
        assert str(sheet["输入单编号"]).startswith("SI-")

        detail = client.get(f"/api/simulation/{sim_id}/input").json()
        assert detail["输入单"]["输入单编号"] == sheet["输入单编号"]

    def test_duplicate_submit_returns_same_accepted_sheet(self, two_measures):
        east, _ = two_measures
        sim_id = _register_simulation()
        first = client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east}).json()
        second = client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east}).json()
        assert second["ok"] is True
        assert second["already_accepted"] is True
        assert second["输入单"]["输入单编号"] == first["输入单"]["输入单编号"]
        # 模型记录上始终只有一份当前输入单
        entry = client.get(f"/api/model_simulation/{sim_id}").json()
        assert entry["海流输入单"]["输入单编号"] == first["输入单"]["输入单编号"]

    def test_cannot_splice_another_measure_must_reselect(self, two_measures):
        east, west = two_measures
        sim_id = _register_simulation()
        client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east})
        # 直接再提交另一条（不同测量）记录必须被拒绝，防止拼接
        blocked = client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": west}).json()
        assert blocked["ok"] is False
        assert blocked["already_accepted"] is True
        assert "重新选样" in blocked["message"]

        # 显式重选才允许更换，旧单据归档
        reselection = client.put(f"/api/simulation/{sim_id}/input", json={"measure_id": west}).json()
        assert reselection["ok"] is True
        assert reselection["输入单"]["测量记录ID"] == west
        detail = client.get(f"/api/simulation/{sim_id}/input").json()
        assert detail["输入单"]["测量记录ID"] == west
        assert len(detail["输入单历史"]) == 1
        assert detail["输入单历史"][0]["测量记录ID"] == east
        assert detail["输入单历史"][0]["状态"] == "已作废"

    def test_unverified_measure_rejected(self, two_measures):
        east, _ = two_measures
        client.post(f"/api/current-measure/{east}/corrections", json={"speed": "0.40", "direction": "东偏北10°"})
        sim_id = _register_simulation()
        resp = client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east})
        assert resp.json()["ok"] is False
        assert "已校验" in resp.json()["message"]


class TestStartInterleavedWithCorrection:
    """操作员点击开始模拟与海流值班员迟到更正交错到达的裁决。"""

    def test_start_before_correction_runs_on_accepted_vector(self, two_measures):
        """先受理 v1 → 开始模拟 → 迟到更正：本次按已受理输入继续运行。"""
        east, _ = two_measures
        sim_id = _register_simulation()
        accepted = client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east}).json()
        receipt = accepted["输入单"]["输入单编号"]

        start = client.post(f"/api/simulation/{sim_id}/start", json={}).json()
        assert start["ok"] is True and start["can_proceed"] is True
        assert start["must_reselect"] is False
        assert start["回执编号"] == receipt
        assert client.get(f"/api/model_simulation/{sim_id}").json()["status"] == "模拟中"

        # 迟到更正交错到达：同一条测量出现两个候选版本
        correction = client.post(f"/api/current-measure/{east}/corrections", json={
            "speed": "0.40", "direction": "东偏北10°",
        }).json()
        assert correction["entry"]["版本号"] == 2

        verdict = client.post(f"/api/simulation/{sim_id}/start", json={}).json()
        # 模拟台明确交代：可按已受理输入运行，无需重选
        assert verdict["ok"] is True and verdict["can_proceed"] is True
        assert verdict["must_reselect"] is False
        assert verdict["存在迟到更正"] is True
        assert verdict["采用版本号"] == 1
        assert verdict["测量侧最新版本号"] == 2
        assert verdict["输入单"]["流速数据"] == "0.45"
        assert verdict["输入单"]["流向数据"] == "东流"

        # 模型详情同步给出候选版本提示
        detail = client.get(f"/api/simulation/{sim_id}/input").json()
        assert detail["存在更新候选版本"] is True
        assert {v["版本号"] for v in detail["测量侧候选版本"]} == {1, 2}

    def test_correction_before_start_still_runs_frozen_v1(self, two_measures):
        """受理 v1 后、启动前更正到达：已受理输入仍合法，按冻结 v1 运行。"""
        east, _ = two_measures
        sim_id = _register_simulation()
        client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east})
        client.post(f"/api/current-measure/{east}/corrections", json={
            "speed": "0.40", "direction": "东偏北10°",
        })
        verdict = client.post(f"/api/simulation/{sim_id}/start", json={}).json()
        assert verdict["ok"] is True and verdict["can_proceed"] is True
        assert verdict["采用版本号"] == 1
        assert verdict["输入单"]["流速数据"] == "0.45"
        assert verdict["存在迟到更正"] is True

    def test_start_without_input_must_reselect(self):
        sim_id = _register_simulation(topic="无输入单模拟")
        verdict = client.post(f"/api/simulation/{sim_id}/start", json={}).json()
        assert verdict["ok"] is False
        assert verdict["can_proceed"] is False
        assert verdict["must_reselect"] is True
        # 通用动作通道同样拦截
        action = client.post(f"/api/model_simulation/{sim_id}/actions", json={"action": "开始模拟"}).json()
        assert action["ok"] is False
        assert "选样面板" in action["message"]
        # 重选后即可启动
        measure_id = _register_measure("0.50", "北流")
        client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": measure_id})
        again = client.post(f"/api/simulation/{sim_id}/start", json={}).json()
        assert again["ok"] is True and again["can_proceed"] is True


class TestReceiptReplayAndRecompute:
    """回执重放启动与验证入口复算。"""

    def test_replay_start_with_receipt(self, two_measures):
        east, west = two_measures
        sim_id = _register_simulation()
        accepted = client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east}).json()
        receipt = accepted["输入单"]["输入单编号"]
        client.post(f"/api/simulation/{sim_id}/start", json={})
        client.post(f"/api/current-measure/{east}/corrections", json={"speed": "0.40", "direction": "东偏北10°"})

        # 用该轮回执重放启动：幂等，仍是 v1 冻结读数
        replay = client.post(f"/api/simulation/{sim_id}/start", json={"receipt_no": receipt}).json()
        assert replay["ok"] is True and replay["replayed"] is True
        assert replay["回执编号"] == receipt
        assert replay["采用版本号"] == 1
        assert replay["输入单"]["流速数据"] == "0.45"
        assert replay["输入单"]["流向数据"] == "东流"

        # 回执编号对不上时必须回到选样，不得拿错输入单运行
        wrong = client.post(f"/api/simulation/{sim_id}/start", json={"receipt_no": "SI-9999"}).json()
        assert wrong["ok"] is False and wrong["must_reselect"] is True

    def test_recompute_uses_same_frozen_reading_before_and_after_correction(self, two_measures):
        east, west = two_measures
        # 第一轮：东流 0.45
        sim_id = _register_simulation(topic="第一轮模拟")
        client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east})
        client.post(f"/api/simulation/{sim_id}/start", json={})
        before = client.post(f"/api/simulation/{sim_id}/recompute").json()
        assert before["ok"] is True
        assert before["采用读数"]["流速数据"] == "0.45"
        assert before["采用读数"]["流向数据"] == "东流"
        assert before["采用读数"]["版本号"] == 1
        result_before = before["复算结果"]

        # 提交结果并验证，模拟进入已验证状态
        client.post(f"/api/model_simulation/{sim_id}/actions", json={"action": "提交结果"})
        verified = client.post(f"/api/model_simulation/{sim_id}/actions", json={"action": "验证结果"}).json()
        assert verified["entry"]["status"] == "已验证"

        # 测量迟到更正，再复算这轮更正前已验证的结果：读数不变、结果不变
        client.post(f"/api/current-measure/{east}/corrections", json={"speed": "0.40", "direction": "东偏北10°"})
        after = client.post(f"/api/simulation/{sim_id}/recompute").json()
        assert after["ok"] is True
        assert after["采用读数"]["流速数据"] == "0.45"
        assert after["采用读数"]["流向数据"] == "东流"
        assert after["采用读数"]["版本号"] == 1
        assert after["复算结果"] == result_before

        # 第二轮：西流 0.30，独立输入单，两组读数互不覆盖
        sim_id_2 = _register_simulation(topic="第二轮模拟")
        client.post(f"/api/simulation/{sim_id_2}/input", json={"measure_id": west})
        client.post(f"/api/simulation/{sim_id_2}/start", json={})
        second = client.post(f"/api/simulation/{sim_id_2}/recompute").json()
        assert second["采用读数"]["流速数据"] == "0.30"
        assert second["采用读数"]["流向数据"] == "西流"
        assert second["复算结果"] != result_before

        # 第一轮详情里的向量依旧是 v1 东流 0.45
        first_detail = client.get(f"/api/simulation/{sim_id}/input").json()
        assert first_detail["输入单"]["流速数据"] == "0.45"
        assert first_detail["输入单"]["流向数据"] == "东流"

    def test_completed_simulation_references_exactly_one_legal_input(self, two_measures):
        east, west = two_measures
        sim_id = _register_simulation()
        client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east})
        client.post(f"/api/simulation/{sim_id}/start", json={})
        client.post(f"/api/model_simulation/{sim_id}/actions", json={"action": "提交结果"})
        client.post(f"/api/model_simulation/{sim_id}/actions", json={"action": "验证结果"})
        client.post(f"/api/current-measure/{east}/corrections", json={"speed": "0.40", "direction": "东偏北10°"})

        entry = client.get(f"/api/model_simulation/{sim_id}").json()
        sheet = entry["海流输入单"]
        assert sheet is not None
        assert sheet["测量记录ID"] == east
        assert sheet["版本号"] == 1
        # 一份输入单只引用一条测量的一组流速/流向，且来自同一站点同一次测量
        assert sheet["流速数据"] == "0.45" and sheet["流向数据"] == "东流"
        assert sheet["测量站点"] == STATION

    def test_adopted_vector_visible_after_failed_or_interrupted_start(self, two_measures):
        """启动请求失败/响应中断后重开模型详情，仍能看到已采用的向量。"""
        east, _ = two_measures
        sim_id = _register_simulation()
        client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east})

        # 模拟启动请求失败：无受理单的另一条模拟启动被拒，不影响已受理数据
        other = _register_simulation(topic="启动失败模拟")
        failed = client.post(f"/api/simulation/{other}/start", json={}).json()
        assert failed["ok"] is False

        # 已受理模拟即使启动响应中断，输入单冻结向量仍随详情可读
        detail = client.get(f"/api/simulation/{sim_id}/input").json()
        assert detail["输入单"]["流速数据"] == "0.45"
        assert detail["输入单"]["流向数据"] == "东流"
        assert detail["输入单"]["版本号"] == 1
        entry = client.get(f"/api/model_simulation/{sim_id}").json()
        assert entry["输入参数"].startswith("海流输入单")
        assert "0.45" in entry["输入参数"] and "东流" in entry["输入参数"]

        # 中断后凭回执再次启动仍可成功（重试幂等）
        receipt = detail["输入单"]["输入单编号"]
        replay = client.post(f"/api/simulation/{sim_id}/start", json={"receipt_no": receipt}).json()
        assert replay["ok"] is True
        assert replay["输入单"]["流速数据"] == "0.45"

    def test_correction_then_reverify_allows_reselect_before_start(self, two_measures):
        east, _ = two_measures
        sim_id = _register_simulation()
        client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east})
        client.post(f"/api/current-measure/{east}/corrections", json={
            "speed": "0.40", "direction": "东偏北10°",
        })
        # v2 未校验前不能重选
        blocked = client.put(f"/api/simulation/{sim_id}/input", json={"measure_id": east}).json()
        assert blocked["ok"] is False
        # 模拟尚未启动（待模拟），海流值班员重新校验 v2 后可重选采用新版本
        client.post(f"/api/current_measure/{east}/actions", json={"action": "提交数据"})
        reselection = client.put(f"/api/simulation/{sim_id}/input", json={"measure_id": east}).json()
        assert reselection["ok"] is True
        assert reselection["输入单"]["版本号"] == 2
        assert reselection["输入单"]["流速数据"] == "0.40"
        detail = client.get(f"/api/simulation/{sim_id}/input").json()
        assert len(detail["输入单历史"]) == 1
        assert detail["输入单历史"][0]["版本号"] == 1

    def test_reselect_blocked_after_simulation_started(self, two_measures):
        east, west = two_measures
        sim_id = _register_simulation()
        client.post(f"/api/simulation/{sim_id}/input", json={"measure_id": east})
        client.post(f"/api/simulation/{sim_id}/start", json={})
        # 启动后输入冻结：即使目标是已校验测量也不能重选
        blocked = client.put(f"/api/simulation/{sim_id}/input", json={"measure_id": west}).json()
        assert blocked["ok"] is False
        assert "冻结" in blocked["message"]
        # 已采用输入保持不变，只能另开一轮模拟换读数
        entry = client.get(f"/api/model_simulation/{sim_id}").json()
        assert entry["海流输入单"]["测量记录ID"] == east
        new_round = _register_simulation(topic="换读数新一轮")
        picked = client.post(f"/api/simulation/{new_round}/input", json={"measure_id": west}).json()
        assert picked["ok"] is True
        assert picked["输入单"]["测量记录ID"] == west
