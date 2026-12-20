# -*- coding: utf-8 -*-
"""南瓜公共循环的 Verdict 自报测试（成绩单治本）。"""
from unittest.mock import patch

import pytest

from touken.flows.pumpkin_loop import PumpkinLoopMixin
from touken.flows.report_judge import Verdict


class PumpkinFlow(PumpkinLoopMixin):
    """只实现公共循环契约钩子，按剧本驱动主循环。"""

    def __init__(self, cfg=None):
        self.cfg = {"team_no": 3, "max_skips": 4} if cfg is None else cfg
        self.team_error = None
        self.identify_supported = True
        self.takeover = False
        self.takeover_remaining = None
        self.goto_ok = True
        self.enter_ok = True
        self.on_board = True
        self.board_full_seq = []
        self.obtained = None
        self.identify_msgs = []
        self.identify_decision = None
        self.identify_name = None
        self.start_msgs = []
        self.start_battle = False
        self.abort = None
        self.battle_results = []
        self.refresh_msgs = []
        self.refresh_ok = True

    def _pumpkin_activity_config(self):
        return self.cfg

    def _pumpkin_team_error(self, cfg, team_no):
        return self.team_error

    def _pumpkin_identify_supported(self):
        return self.identify_supported

    def _pumpkin_takeover_requested(self, remaining):
        self.takeover_remaining = remaining
        return self.takeover

    def _pumpkin_goto_sally(self):
        if False:
            yield
        return self.goto_ok

    def _pumpkin_enter_event(self, cfg, difficulty):
        if False:
            yield
        return self.enter_ok

    def _ensure_on_board(self, cfg):
        return self.on_board

    def _pumpkin_board_full(self, cfg):
        if self.board_full_seq:
            return self.board_full_seq.pop(0)
        return False

    def _pumpkin_read_obtained(self, cfg):
        return self.obtained

    def _pumpkin_skip_safe(self, cfg, times):
        pass

    def _pumpkin_after_battle_debug(self, cfg, debug_dir, battles_total):
        pass

    def _identify_board_stream(self, cfg, watch_names):
        yield from self.identify_msgs
        self._identify_decision = self.identify_decision
        self._identify_name = self.identify_name

    def _start_battle_stream(self, cfg, team_no):
        yield from self.start_msgs
        self._battle_started = self.start_battle
        if self.abort:
            self._abort = self.abort

    def _pumpkin_battle_loop(self, cfg, battle_debug, fought):
        if False:
            yield
        if self.battle_results:
            return self.battle_results.pop(0)
        return True

    def _refresh_board_stream(self, cfg, auto_refill=False):
        yield from self.refresh_msgs
        self._refresh_ok = self.refresh_ok


def run_verdict(flow, *, time_values=None, **kwargs):
    messages = []
    gen = flow.pumpkin_stream(**kwargs)
    target = "touken.flows.pumpkin_loop.time.time"
    patcher = (patch(target, side_effect=time_values)
               if time_values is not None else patch(target, return_value=1000.0))
    with patcher:
        while True:
            try:
                messages.append(next(gen))
            except StopIteration as stop:
                verdict = stop.value
                break
    assert isinstance(verdict, Verdict)
    return verdict, messages


def test_verdict_config_missing_is_fail():
    flow = PumpkinFlow(cfg={})
    verdict, _ = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 未配置南瓜大作战"


def test_verdict_team_config_missing_is_fail():
    flow = PumpkinFlow()
    flow.team_error = "[南瓜] 配置里没有部队3的坐标"
    verdict, _ = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 配置里没有部队3的坐标"


def test_verdict_invalid_team_wording_keeps_legacy_green():
    # 旧词表认不出「部队编号应是」这类话术；K5 只迁移口径，不顺手改色。
    flow = PumpkinFlow()
    flow.team_error = "[南瓜] 部队编号应是 1-5（收到 9）"
    verdict, _ = run_verdict(flow)
    assert verdict.ok is True
    assert verdict.status == "✓ 部队检查完成"


def test_verdict_goto_sally_failure_is_fail():
    flow = PumpkinFlow()
    flow.goto_ok = False
    verdict, _ = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 到达出阵失败"


def test_verdict_enter_event_failure_keeps_legacy_green():
    # 「进不去活动界面」不在旧翻车词表里；迁移前词表判绿，Verdict 照报。
    flow = PumpkinFlow()
    flow.enter_ok = False
    verdict, _ = run_verdict(flow)
    assert verdict.ok is True
    assert verdict.status == "✓ 未进入活动界面"


def test_verdict_no_progress_watchdog_is_fail():
    flow = PumpkinFlow()
    # 初始化进度表、看门狗判断、组织状态文案各读一次墙钟。
    verdict, _ = run_verdict(flow, time_values=[1000.0, 2000.0, 2000.0])
    assert verdict.ok is False
    assert verdict.status == "✗ 已 1000 秒无进展，疑似卡死"


def test_verdict_expedition_takeover_is_green():
    flow = PumpkinFlow()
    flow.takeover = True
    verdict, _ = run_verdict(flow, max_skips=4)
    assert verdict.ok is True
    assert verdict.status == "✓ 刷了 0 块板子，共出阵 0 次，烧令牌 0/4 枚"
    assert flow.takeover_remaining == 4


def test_verdict_finished_board_with_empty_budget_is_green():
    flow = PumpkinFlow(cfg={"team_no": 3, "max_skips": 0})
    flow.board_full_seq = [True]
    flow.obtained = "小狐丸"
    verdict, messages = run_verdict(flow)
    assert verdict.ok is True
    assert verdict.status == "✓ 刷了 1 块板子，共出阵 0 次，烧令牌 0/0 枚，拿到 1 把刀：小狐丸"
    assert any("面板全解锁" in message for message in messages)


def test_verdict_refresh_failure_after_full_board_is_fail():
    flow = PumpkinFlow(cfg={"team_no": 3, "max_skips": 1})
    flow.board_full_seq = [True]
    flow.refresh_ok = False
    verdict, _ = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 剪影更新没生效"


def test_verdict_cannot_return_to_board_is_fail():
    flow = PumpkinFlow()
    flow.on_board = False
    verdict, _ = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 回不到活动界面"


def test_verdict_battle_loop_limit_is_fail():
    flow = PumpkinFlow()
    flow.start_battle = True
    flow.battle_results = [False]
    verdict, _ = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 战斗循环超过安全上限（共出阵 1 次）"


def test_verdict_repeated_start_failure_is_fail():
    flow = PumpkinFlow()
    flow.start_battle = False
    verdict, messages = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == "✗ 板子没满但战斗开不起来"
    assert sum("战斗没开起来" in message for message in messages) == 2


@pytest.mark.parametrize("message,status", [
    ("[南瓜] ⚠️ 刀装未满警告；已取消出阵并返回部队选择，本次跳过",
     "⚠ 刀装未满，已取消出阵并跳过"),
    ("[南瓜] ⚠️ 刀装未满警告；没能安全取消整备，本次出阵停止",
     "✗ 刀装未满，取消整备失败，出阵停止"),
])
def test_verdict_abort_equip_warning_uses_daily_detail_status(message, status):
    flow = PumpkinFlow()
    flow.start_battle = True
    flow.abort = message
    verdict, _ = run_verdict(flow)
    assert verdict.ok is False
    assert verdict.status == status


def test_verdict_rejected_departure_keeps_legacy_green():
    # 「被游戏拒了」不在旧翻车词表里；迁移前词表判绿，Verdict 照报。
    flow = PumpkinFlow()
    flow.start_battle = True
    flow.abort = ("[南瓜] ⚠️ 即刻出阵被游戏拒了，还停在部队选择界面"
                  "——编队不满足这个格子的任务条件，你去改下编队再来")
    verdict, _ = run_verdict(flow)
    assert verdict.ok is True
    assert verdict.status == "✓ 安全停止"


def _smart_skip_flow(max_skips):
    flow = PumpkinFlow(cfg={
        "team_no": 3, "max_skips": max_skips, "identify_min_battles": 1,
    })
    flow.identify_decision = "skip"
    flow.identify_name = "小狐丸"
    flow.start_battle = True
    flow.battle_results = [True]
    return flow


def test_verdict_skip_budget_exhausted_is_green():
    flow = _smart_skip_flow(max_skips=0)
    verdict, messages = run_verdict(flow, watch_names=["小狐丸"])
    assert verdict.ok is True
    assert verdict.status == "✓ 令牌预算用完了，收工"
    assert any("令牌预算用完了" in message for message in messages)


def test_verdict_skip_refresh_failure_is_fail():
    flow = _smart_skip_flow(max_skips=1)
    flow.refresh_ok = False
    verdict, _ = run_verdict(flow, watch_names=["小狐丸"])
    assert verdict.ok is False
    assert verdict.status == "✗ 剪影更新没生效"


def test_verdict_silhouette_library_fallback_stays_green():
    flow = PumpkinFlow(cfg={
        "team_no": 3, "max_skips": 0, "identify_min_battles": 0,
    })
    flow.identify_msgs = ["[南瓜] ⚠️ 剪影素材库加载失败，这局当死板版刷"]
    flow.identify_decision = "keep"
    flow.identify_name = None
    flow.start_battle = True
    flow.battle_results = [True]
    flow.board_full_seq = [False, True]
    verdict, messages = run_verdict(flow, watch_names=["小狐丸"])
    assert verdict.ok is True
    assert verdict.status == "✓ 刷了 1 块板子，共出阵 1 次，烧令牌 0/0 枚"
    assert any("这局当死板版刷" in message for message in messages)


def test_verdict_unsupported_identify_falls_back_to_plain_loop():
    flow = PumpkinFlow(cfg={"team_no": 3, "max_skips": 0})
    flow.identify_supported = False
    flow.start_battle = True
    flow.battle_results = [True]
    flow.board_full_seq = [False, True]
    verdict, messages = run_verdict(flow, watch_names=["小狐丸"])
    assert verdict.ok is True
    assert verdict.status == "✓ 刷了 1 块板子，共出阵 1 次，烧令牌 0/0 枚"
    assert any("按死板版全刷" in message for message in messages)
