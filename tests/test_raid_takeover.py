from unittest.mock import Mock

import pytest

from touken.flows.raid import RaidMixin
from touken.flows.raid_loop import RaidLoopMixin


@pytest.mark.parametrize("completed", [0, 2, 8])
def test_takeover_counts_only_confirmed_rounds(completed, monkeypatch):
    from touken.flows import raid
    monkeypatch.setattr(raid.time, "sleep", lambda _: None)
    agent = RaidMixin()
    agent.config = {"raid": {"ui_title": {"template": "title"},
        "difficulty_target": [1, 1]}, "team_select": {"teams": {"3": {}}}}
    agent.device = Mock()
    agent.device.template_match.return_value = (1, 1)
    agent.current_location = "出阵"
    agent.navigate_to_stream = lambda _: iter(())
    agent.set_progress = Mock()
    rounds = []
    agent._expedition_takeover_requested = lambda: len(rounds) >= completed
    agent._read_shells_total = lambda _: None
    agent._click_point = Mock()
    agent._find_deploy_button = lambda _: (1, 1)
    agent._wait_for_team_select = lambda *args, **kwargs: True
    def depart(*args, **kwargs):
        yield "safe departure"
        return True, None
    agent._safe_depart_stream = depart
    agent._confirm_departure = lambda _: True
    def battle():
        rounds.append(True)
        agent._battle_loop_result = (True, 10)
        yield "round complete"
    agent.battle_loop_stream = battle
    messages = list(agent.raid_stream(max_rounds=8, use_triple=False))
    assert len(rounds) == completed
    assert agent._raid_takeover_remaining == (8 - completed if completed < 8 else None)
    assert any("请求接管" in message for message in messages) == (completed < 8)


def test_shared_raid_loop_runs_with_only_separate_view_and_safety_hooks():
    def result(value):
        yield from ()
        return value

    run = RaidLoopMixin()
    run.config = {"raid": {"team_no": 2}}
    run._raid_team_error = Mock(return_value=None)
    run._raid_enter_stream = lambda _: result("winter")
    run.set_progress = Mock()
    run._raid_march_config = lambda *_: None
    run._expedition_takeover_requested = lambda: False
    run._read_shells_total = Mock(side_effect=[100, 120, 120, 150])
    run._raid_open_team_stream = lambda *_: result(True)
    departure_cfg = {"confirm_ui": {"template": "winter-confirm"}}
    run._raid_departure_config_stream = lambda *_: result(departure_cfg)
    run._confirm_departure = Mock(return_value=True)
    run._raid_watch_round_stream = lambda _: result((True, 4))
    run.record_event = Mock()
    refill_permissions = []

    def safe_depart(cfg, team_no, _tag, *, auto_refill, refill_state, **_kwargs):
        assert cfg is departure_cfg
        assert team_no == 2
        refill_permissions.append(auto_refill)
        refill_state["used"] = auto_refill
        yield from ()
        return True, False

    run._safe_depart_stream = safe_depart
    messages = list(run.raid_stream(max_rounds=2, use_triple=False,
                                    auto_buy_ticket=True, max_buys=1))

    run.set_progress.assert_called_once_with("raid:winter")
    assert refill_permissions == [True, False]
    assert run._confirm_departure.call_count == 2
    assert [call.kwargs["shells"] for call in run.record_event.call_args_list] == [20, 30]
    assert messages[-1] == "[RAID] 全部圈数跑完，收工"


# ---- K5 成绩单治本：raid_stream 全出口自报 Verdict ----

def run_verdict(gen):
    from touken.flows.report_judge import Verdict
    while True:
        try:
            next(gen)
        except StopIteration as stop:
            verdict = stop.value
            break
    assert isinstance(verdict, Verdict)
    return verdict


def _step(value):
    yield from ()
    return value


def _full_loop_host(monkeypatch):
    from touken.flows import raid
    monkeypatch.setattr(raid.time, "sleep", lambda _: None)
    host = RaidLoopMixin()
    host.config = {"raid": {"team_no": 2}}
    host._raid_team_error = Mock(return_value=None)
    host._raid_enter_stream = lambda _: _step("winter")
    host.set_progress = Mock()
    host._raid_march_config = lambda *_: None
    host._expedition_takeover_requested = lambda: False
    host._read_shells_total = Mock(return_value=None)
    host._raid_open_team_stream = lambda *_: _step(True)
    host._raid_departure_config_stream = lambda *_: _step({"confirm_ui": {}})
    host._confirm_departure = Mock(return_value=True)
    host._safe_depart_stream = lambda *a, **k: _step((True, False))
    host._raid_watch_round_stream = lambda _: _step((True, 4))
    host.record_event = Mock()
    return host


def test_verdict_unconfigured_is_red():
    host = RaidLoopMixin()
    host.config = {}
    verdict = run_verdict(host.raid_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 未配置联队战"


def test_verdict_team_missing_is_red():
    host = RaidMixin()
    host.config = {"raid": {"team_no": 3}, "team_select": {"teams": {}}}
    verdict = run_verdict(host.raid_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 配置里没有部队3的坐标"


def test_verdict_enter_nav_failure_is_red(monkeypatch):
    from touken.flows import raid
    monkeypatch.setattr(raid.time, "sleep", lambda _: None)
    host = RaidMixin()
    host.config = {"raid": {"ui_title": {"template": "title"}},
                   "team_select": {"teams": {"3": {}}}}
    host.device = Mock()
    host.current_location = "本丸"  # 导航没到出阵
    host.navigate_to_stream = lambda _: iter(())
    host.set_progress = Mock()
    verdict = run_verdict(host.raid_stream())
    assert verdict.ok is False
    assert verdict.status == "✗ 到达联队战失败"


def test_verdict_enter_title_miss_keeps_legacy_green(monkeypatch):
    # 口径存疑：「进不去联队战界面」不在翻车词表，迁移前词表判绿（假绿）。
    # 本批照旧口径自报 True 不改色；是否改红由老大定夺。
    from touken.flows import raid
    monkeypatch.setattr(raid.time, "sleep", lambda _: None)
    host = RaidMixin()
    host.config = {"raid": {"ui_title": {"template": "title"},
                            "activity_entry": {"template": "entry"}},
                   "team_select": {"teams": {"3": {}}}}
    host.device = Mock()
    host.device.template_match.return_value = None
    host.current_location = "出阵"
    host.navigate_to_stream = lambda _: iter(())
    host.set_progress = Mock()
    verdict = run_verdict(host.raid_stream())
    assert verdict.ok is True
    assert verdict.status is None


def test_verdict_takeover_is_green(monkeypatch):
    host = _full_loop_host(monkeypatch)
    host._expedition_takeover_requested = lambda: True
    verdict = run_verdict(host.raid_stream(max_rounds=8, use_triple=False))
    assert verdict.ok is True
    assert verdict.status == "✓ 远征排班接管，安全收工"


def test_verdict_hailian_config_gap_keeps_legacy_green(monkeypatch):
    # 口径存疑：「配置不全/配置缺失」不在翻车词表，迁移前词表判绿（假绿）。
    # 本批照旧口径自报 True 不改色；是否改红由老大定夺。
    host = _full_loop_host(monkeypatch)
    host._raid_departure_config_stream = lambda *_: _step(None)
    verdict = run_verdict(host.raid_stream(max_rounds=1, use_triple=False))
    assert verdict.ok is True
    assert verdict.status is None


def test_verdict_open_team_failure_is_red(monkeypatch):
    host = _full_loop_host(monkeypatch)
    host._raid_open_team_stream = lambda *_: _step(None)
    verdict = run_verdict(host.raid_stream(max_rounds=1, use_triple=False))
    assert verdict.ok is False
    assert verdict.status == "✗ 联队战出阵准备没完成"


def test_verdict_depart_safety_block_is_red(monkeypatch):
    host = _full_loop_host(monkeypatch)
    host._safe_depart_stream = lambda *a, **k: _step((False, False))
    verdict = run_verdict(host.raid_stream(max_rounds=1, use_triple=False))
    assert verdict.ok is False
    assert verdict.status == "✗ 出阵安全检查没通过"


def test_verdict_confirm_missing_is_red(monkeypatch):
    host = _full_loop_host(monkeypatch)
    host._confirm_departure = Mock(return_value=False)
    host._save_raid_failure_frame = Mock()
    verdict = run_verdict(host.raid_stream(max_rounds=1, use_triple=False))
    assert verdict.ok is False
    assert verdict.status == "✗ 找不到出阵确认"


def test_verdict_battle_cap_is_red(monkeypatch):
    host = _full_loop_host(monkeypatch)
    host._raid_watch_round_stream = lambda _: _step((False, 9))
    verdict = run_verdict(host.raid_stream(max_rounds=1, use_triple=False))
    assert verdict.ok is False
    assert verdict.status == "✗ 战斗循环超过安全上限"


def test_verdict_full_run_is_green(monkeypatch):
    host = _full_loop_host(monkeypatch)
    verdict = run_verdict(host.raid_stream(max_rounds=2, use_triple=False))
    assert verdict.ok is True
    assert verdict.status == "✓ 全部 2 圈跑完"
