# -*- coding: utf-8 -*-
"""大阪城挖地主循环的回归测试。

2026-08-26 事故：层末结算页转场慢半拍，同一画面被记成两圈；
随后层末找不到行军按钮直接整单收工，游戏被晾在选阵形画面一整夜。
"""
import unittest
from unittest.mock import patch

import pytest

from touken.flow_control import FlowAborted
from touken.flows.osaka import OsakaMixin
from touken.flows.report_judge import Verdict
from touken.injury_recovery import RecoveryOutcome


class FakeMaa:
    def __init__(self):
        self.clicks = 0

    def screenshot(self, force=False):
        pass

    def click(self, point):
        self.clicks += 1


class OsakaFlow(OsakaMixin):
    """把主循环之外的所有依赖全部钉死，只留巡逻循环本身。"""

    def __init__(self, floor_done_seq):
        self.config = {
            "osaka": {"skip_tap": [775, 695]},
            "team_select": {"teams": {"3": [100, 100]}},
        }
        self.device = FakeMaa()
        self.current_location = "本丸"
        self._floor_done_seq = list(floor_done_seq)
        self.wait_march_result = None   # _wait_for_osaka_march 的返回值
        self.find_march_seq = []        # _find_osaka_march 的剧本，耗尽后恒 None
        self.formation_visible = False
        self.drop_evidence_without_name = False  # 掉刀证据在但名字没认出
        self.events = []

    def record_event(self, event_type, **payload):
        self.events.append({"event_type": event_type,
                            "payload": dict(payload)})

    # ---- 进场阶段：全部直通 ----
    def recover_game_update_stream(self):
        if False:
            yield
        return False

    def recover_network_stream(self):
        if False:
            yield
        return False

    def navigate_to_stream(self, dest):
        self.current_location = dest
        if False:
            yield

    def _open_osaka(self, cfg):
        return True

    def _wait_for_team_select(self, cfg, attempts=15, open_after=5):
        return True

    def _safe_depart_stream(self, cfg, team_no, tag, **kwargs):
        if False:
            yield
        return True, False

    def _confirm_departure(self, cfg):
        return True

    def _return_home_from_march(self, cfg):
        return True

    def _deny_heavy_injury_warning(self, cfg):
        return False

    def _expedition_takeover_requested(self, now=None):
        return False

    # ---- 巡逻循环里的感知/操作：按剧本走 ----
    def _osaka_floor_done(self, cfg):
        if self._floor_done_seq:
            return self._floor_done_seq.pop(0)
        return False

    def _team_injury_status(self, cfg):
        return None

    def _combined_injury_status(self, cfg, team_no, cache):
        return self._team_injury_status(cfg), None

    def _wait_for_osaka_march(self, cfg, attempts=8):
        return self.wait_march_result

    def _find_osaka_march(self, cfg):
        if self.find_march_seq:
            return self.find_march_seq.pop(0)
        return None

    def _formation_mode_state(self, allow_auto_without_title=False):
        return "manual" if self.formation_visible else None

    def choose_formation(self, **kwargs):
        self.formation_visible = False
        return "fixed"

    def _read_drop_sword(self):
        if self.drop_evidence_without_name:
            return {"status": "unrecognized", "sword": None}
        return {"status": "none", "sword": None}

    def _click_point(self, point):
        pass

    def quick_peek(self, tag=None, force=False):
        pass


class UnrecognizedDropFactTests(unittest.TestCase):
    """掉刀证据在、名字没认出：挖地没有圈事件可承载 drop_observation，
    必须留下可查询的结构化事实 sword.drop_unrecognized，绝不静默消失。"""

    def test_unrecognized_drop_recorded_once_per_screen(self):
        flow = OsakaFlow(floor_done_seq=[])
        flow.drop_evidence_without_name = True
        msgs = run_flow(flow, max_floors=1)

        facts = [e for e in flow.events
                 if e["event_type"] == "sword.drop_unrecognized"]
        self.assertEqual(len(facts), 1)   # 巡逻反复读到同一画面只记一次
        self.assertEqual(facts[0]["payload"],
                         {"source": "osaka.drop", "floor": 81})
        self.assertEqual([e for e in flow.events
                          if e["event_type"] == "sword.obtained"], [])
        # 空巡逻兜底照常收场，事实落账不影响任务收尾语义
        self.assertTrue(any("连续 300 次" in m for m in msgs))

    def test_no_evidence_leaves_no_fact(self):
        flow = OsakaFlow(floor_done_seq=[])
        msgs = run_flow(flow, max_floors=1)
        self.assertEqual([e for e in flow.events
                          if e["event_type"] == "sword.drop_unrecognized"], [])


def run_flow(flow, max_floors=90):
    with patch("touken.flows.osaka.time.sleep", lambda *_: None):
        return list(flow.osaka_stream(
            max_floors=max_floors, team_no=3, select_floor=False,
            auto_equip=False))


class FloorEndDebounceTests(unittest.TestCase):

    def test_same_floor_end_screen_counts_once(self):
        """层末结算页连续两拍都在（转场慢）：只记一圈，不出现幽灵圈。"""
        flow = OsakaFlow(floor_done_seq=[True, True])
        flow.wait_march_result = (1125, 592)   # 第一拍正常等到行军
        flow.find_march_seq = [(1125, 592)]    # 第二拍去重分支补点一次
        msgs = run_flow(flow)
        done = [m for m in msgs if "✓ 已完成" in m]
        self.assertEqual(len(done), 1, msgs)
        self.assertIn("1/90", done[0])

    def test_march_miss_at_floor_end_does_not_abort_run(self):
        """层末没等到行军按钮：回巡逻位继续观察，不再整单收工。"""
        flow = OsakaFlow(floor_done_seq=[True])
        flow.wait_march_result = None
        msgs = run_flow(flow)
        self.assertTrue(any("回巡逻位继续观察" in m for m in msgs), msgs)
        # 任务没有中止：一路巡逻到 idle 兜底才停
        self.assertTrue(any("连续 300 次没有识别到" in m for m in msgs), msgs)

    def test_stuck_floor_end_screen_eventually_stops(self):
        """结算页赖着不走（行军一直点不动）：去重补丁点，超时才真卡死停机。"""
        flow = OsakaFlow(floor_done_seq=[True] * 40)
        flow.wait_march_result = None
        flow.find_march_seq = []
        msgs = run_flow(flow)
        done = [m for m in msgs if "✓ 已完成" in m]
        self.assertEqual(len(done), 1, msgs)   # 也只记一圈
        self.assertTrue(any("30 秒没动静" in m for m in msgs), msgs)
        # 真卡死是终点，后面不再有巡逻兜底消息
        last = msgs[-1]
        self.assertIn("30 秒没动静", last)


class FloorDurationTests(unittest.TestCase):
    """osaka.floor_completed 带 duration_seconds：第一层从出阵确认起算
    （导航、选层、部队准备不塞进第一层），后续层按相邻完成事件口径；
    事件原有 completed/target/selected_floor 字段不变。"""

    def _run(self, flow, clock_values, max_floors):
        clock = iter(clock_values)
        # _open_osaka 吃掉第一拍，代表进场前准备耗时：谁要是从任务启动
        # 就起表，第一层时长会把这 500 秒算进去。
        flow._open_osaka = lambda cfg: (next(clock), True)[1]
        with patch("touken.flows.osaka.time.sleep", lambda *_: None), \
                patch("touken.flows.osaka.time.time", lambda: next(clock)):
            return list(flow.osaka_stream(
                max_floors=max_floors, team_no=3, select_floor=False,
                auto_equip=False))

    def test_first_floor_duration_starts_at_departure_confirmation(self):
        flow = OsakaFlow(floor_done_seq=[True])
        flow.wait_march_result = (1125, 592)
        self._run(flow, [500.0, 1000.0, 1600.0], max_floors=90)
        floors = [e for e in flow.events
                  if e["event_type"] == "osaka.floor_completed"]
        self.assertEqual(len(floors), 1)
        self.assertEqual(floors[0]["payload"]["duration_seconds"], 600.0)
        # 事件语义只增字段：原字段原样保留
        self.assertEqual(floors[0]["payload"]["completed"], 1)
        self.assertEqual(floors[0]["payload"]["target"], 90)
        self.assertEqual(floors[0]["payload"]["selected_floor"], None)

    def test_next_floor_duration_uses_previous_completion(self):
        flow = OsakaFlow(floor_done_seq=[True, False, True])
        flow.wait_march_result = (1125, 592)
        self._run(flow, [500.0, 1000.0, 1600.0, 1900.0], max_floors=2)
        floors = [e for e in flow.events
                  if e["event_type"] == "osaka.floor_completed"]
        self.assertEqual([f["payload"]["completed"] for f in floors], [1, 2])
        self.assertEqual([f["payload"]["duration_seconds"] for f in floors],
                         [600.0, 300.0])


# ========== Verdict 自报（成绩单治本：认自报不认话术）==========


def iter_return(value):
    if False:
        yield
    return value


def run_verdict(flow, **kwargs):
    kwargs.setdefault("team_no", 3)
    kwargs.setdefault("select_floor", False)
    kwargs.setdefault("auto_equip", False)
    gen = flow.osaka_stream(**kwargs)
    with patch("touken.flows.osaka.time.sleep", lambda *_: None):
        while True:
            try:
                next(gen)
            except StopIteration as stop:
                verdict = stop.value
                break
    assert isinstance(verdict, Verdict)
    return verdict


def test_verdict_config_missing_is_fail():
    flow = OsakaFlow([])
    flow.config["osaka"] = {}
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 未配置大阪城"


def test_verdict_team_missing_is_fail():
    flow = OsakaFlow([])
    flow.config["team_select"]["teams"] = {}
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 配置里没有部队3的坐标"


def test_verdict_startup_update_recovery_failure_is_fail():
    flow = OsakaFlow([])
    flow.recover_game_update_stream = lambda: iter_return(None)
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 更新恢复失败"


def test_verdict_navigation_failure_is_fail():
    flow = OsakaFlow([])

    def navigate(dest):
        if False:
            yield

    flow.navigate_to_stream = navigate
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 到达出阵失败"


def test_verdict_activity_entry_missing_is_fail():
    flow = OsakaFlow([])
    flow._open_osaka = lambda cfg: False
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 没找到大阪城活动入口"


def test_verdict_floor_read_failure_is_fail():
    flow = OsakaFlow([])
    flow._read_osaka_floor = lambda cfg: None
    verdict = run_verdict(flow, select_floor=True, target_floor=88)
    assert verdict.ok is False
    assert verdict.status == "✗ 没读到活动页左上角的当前层数"


def test_verdict_floor_switch_failure_is_fail():
    flow = OsakaFlow([])
    flow._read_osaka_floor = lambda cfg: 81
    flow._select_osaka_floor = lambda cfg, floor: 50
    verdict = run_verdict(flow, select_floor=True, target_floor=88)
    assert verdict.ok is False
    assert verdict.status == "✗ 层数没有成功切到目标（现在是第 50 层）"


def test_verdict_team_select_missing_is_fail():
    flow = OsakaFlow([])
    flow._wait_for_team_select = lambda cfg, attempts=15, open_after=5: False
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 部队选择界面没打开"


def test_verdict_safe_depart_failure_is_fail():
    flow = OsakaFlow([])
    flow._safe_depart_stream = lambda cfg, team_no, tag, **kwargs: iter_return(
        (False, False))
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 安全出阵检查未通过"


@pytest.mark.parametrize("message,status", [
    ("[挖地] ⚠️ 刀装未满警告；已取消出阵并返回部队选择，本次跳过",
     "⚠ 刀装未满，已取消出阵并跳过"),
    ("[挖地] ⚠️ 刀装未满警告；没能安全取消整备，本次出阵停止",
     "✗ 刀装未满，取消整备失败，出阵停止"),
])
def test_verdict_equip_warning_uses_daily_detail_status(message, status):
    flow = OsakaFlow([])

    def depart(cfg, team_no, tag, **kwargs):
        yield message
        return False, False

    flow._safe_depart_stream = depart
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == status


def test_verdict_departure_confirmation_missing_is_fail():
    flow = OsakaFlow([])
    flow._confirm_departure = lambda cfg: False
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 没看到出阵二次确认"


def test_verdict_update_recovery_failure_inside_patrol_is_fail():
    flow = OsakaFlow([])
    states = iter([False, None])
    flow.recover_game_update_stream = lambda: iter_return(next(states))
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 更新恢复失败"


def test_verdict_network_recovery_failure_inside_patrol_is_fail():
    flow = OsakaFlow([])
    flow.recover_network_stream = lambda: iter_return(None)
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 断网恢复失败"


def test_verdict_update_recovery_relays_recursive_result():
    flow = OsakaFlow([True])
    # 外层启动、外层巡逻、递归层启动、递归层巡逻各消费一次更新恢复。
    states = iter([False, True, False, False])
    flow.recover_game_update_stream = lambda: iter_return(next(states))
    verdict = run_verdict(flow, max_floors=1)
    assert verdict.ok is True
    assert verdict.status == "✓ 目标层数完成"


def test_verdict_goal_reached_is_green():
    flow = OsakaFlow([True])
    verdict = run_verdict(flow, max_floors=1)
    assert verdict.ok is True
    assert verdict.status == "✓ 目标层数完成"


def test_verdict_goal_return_failure_is_fail():
    flow = OsakaFlow([True])
    flow._return_home_from_march = lambda cfg: False
    verdict = run_verdict(flow, max_floors=1)
    assert verdict.ok is False
    assert verdict.status == "✗ 没能确认返回本丸"


def test_verdict_expedition_takeover_is_green_and_reports_remaining():
    flow = OsakaFlow([True])
    flow._expedition_takeover_requested = lambda now=None: True
    verdict = run_verdict(flow, max_floors=90)
    assert verdict.ok is True
    assert verdict.status == "✓ 远征排班请求接管：安全收工"
    assert flow._expedition_takeover_remaining == 89


def test_verdict_stuck_floor_end_screen_is_fail():
    flow = OsakaFlow([True] * 40)
    flow.wait_march_result = None
    flow.find_march_seq = []
    verdict = run_verdict(flow, max_floors=90)
    assert verdict.ok is False
    assert verdict.status == "✗ 层末结算页 30 秒没动静"


def test_verdict_idle_watchdog_is_fail():
    flow = OsakaFlow([])
    verdict = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 连续 300 次没有识别到阵形、行军或层末"


@pytest.mark.parametrize("reason,status", [
    ("policy_stop", "✓ 已达到停止条件，按设置收工"),
    ("repair_stop", "✓ 手入已安排，按设置收工"),
])
def test_verdict_injury_policy_stop_keeps_legacy_green(reason, status):
    flow = OsakaFlow([])

    def depart(cfg, team_no, tag, **kwargs):
        kwargs["departure_state"]["blocked_injury"] = "轻伤"
        return iter_return((False, False))

    def recover(agent, **kwargs):
        yield "[挖地] 已达到停止条件，按设置不进行手入，收工"
        return RecoveryOutcome(False, 3, reason,
                               attempted=True, repaired=1, speedups=0)

    flow._safe_depart_stream = depart
    with patch("touken.flows.osaka.recover_injury_stream", recover):
        verdict = run_verdict(flow, max_floors=3, injury_action="stop")
    assert verdict.ok is True
    assert verdict.status == status


def test_verdict_maintenance_resume_relays_final_result():
    flow = OsakaFlow([True, True])
    facts = iter([
        {"fatigue": None, "equipment": {"1": (True, True, True)}},
        {"fatigue": None, "equipment": {"1": (False, True, True)}},
        {"fatigue": None, "equipment": {"1": (True, True, True)}},
    ])
    flow._osaka_maintenance_facts = lambda team_no: next(facts)
    flow._safe_depart_stream = lambda cfg, team_no, tag, **kwargs: iter_return(
        (True, True))
    flow._return_home_from_march = lambda cfg: True
    verdict = run_verdict(flow, max_floors=2, auto_equip=True)
    assert verdict.ok is True
    assert verdict.status == "✓ 目标层数完成"
    assert flow._osaka_floors_total == 2


def test_verdict_heavy_injury_warning_aborts():
    flow = OsakaFlow([])
    flow._deny_heavy_injury_warning = lambda cfg: True
    with pytest.raises(FlowAborted, match="重伤警告已拦截"):
        run_verdict(flow, max_floors=3)


if __name__ == "__main__":
    unittest.main()
