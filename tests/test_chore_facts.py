"""K21 日课杂务「玩家手动做过没有」检测：三态口径与三处接入。"""
import time

import pytest

from touken.flows import chore_facts
from touken import game_state as gs


def event(endpoint, body, at=None, direction="S->C"):
    return {"endpoint": endpoint, "direction": direction, "status": 200,
            "payload": {"now_time": at if at is not None else time.time(), **body},
            "ts": "2026-12-24 12:00:00"}


@pytest.fixture
def with_events(monkeypatch):
    holder = {"events": []}
    monkeypatch.setattr(gs, "available_events", lambda device: holder["events"])
    return holder


def test_no_records_returns_none(with_events):
    with_events["events"] = []
    assert chore_facts.today_actioned(object(), "/composition/compose") is None
    assert chore_facts.today_forge_count(object()) is None
    assert chore_facts.free_gift_claimed_today(object()) is None


def test_synthesize_detection(with_events):
    with_events["events"] = [event("/home", {"status": 0})]  # 有记录但无关 → False
    assert chore_facts.synthesize_done_today(object()) is False
    with_events["events"] = [event("/home", {"status": 0}),
                             event("/composition/compose", {"status": 1})]  # 失败不算
    assert chore_facts.synthesize_done_today(object()) is False
    with_events["events"] = [event("/composition/compose", {"status": 0, "sword": {}})]
    assert chore_facts.synthesize_done_today(object()) is True
    # 昨天的记录不认
    with_events["events"] = [event("/composition/compose", {"status": 0},
                                   at=time.time() - 90000)]
    assert chore_facts.synthesize_done_today(object()) is False


def test_free_gift_requires_matching_request_and_not_lack(with_events):
    # 只有成功响应、没有 shop_id==1 的请求（买的是别的东西）→ 不算领过鸡蛋
    with_events["events"] = [event("/shop/buy", {"status": 0})]
    assert chore_facts.free_gift_claimed_today(object()) is False
    # 有请求但缺货（is_lack=1）→ 不算领到
    with_events["events"] = [
        event("/shop/buy", {"shop_id": "1", "num": "1"}, direction="C->S"),
        event("/shop/buy", {"status": 0, "is_lack": 1})]
    assert chore_facts.free_gift_claimed_today(object()) is False
    # 请求 + 成功响应 → 领过了
    with_events["events"] = [
        event("/shop/buy", {"shop_id": "1", "num": "1"}, direction="C->S"),
        event("/shop/buy", {"status": 0})]
    assert chore_facts.free_gift_claimed_today(object()) is True


def test_forge_count(with_events):
    with_events["events"] = [event("/home", {"status": 0})]  # 有记录但没锻过 → 0
    assert chore_facts.today_forge_count(object()) == 0
    with_events["events"] = [
        event("/forge/start", {"status": 0}),
        event("/forge/startmultiple", {"status": 0, "multiple": [2, 3]}),
        event("/forge/startmultiple", {"status": 1, "multiple": [1]}),  # 失败不算
        event("/forge/fastmultiple", {"status": 0, "finish_count": 1}),  # 加速不算点火
    ]
    assert chore_facts.today_forge_count(object()) == 3


class _DailyHost:
    """最小宿主：只装日课包装步需要的东西。"""

    def __init__(self, events):
        self.device = object()
        self._events = events
        self.forge_calls = []
        self.gift_called = False
        self.synth_called = False

    # 包装步挂在 DailyMixin 上，这里直接绑定未绑定方法太绕，用子类组合代替
    from touken.flows.daily import DailyMixin  # noqa: F401 只是确认 import 路径


def _daily_host(monkeypatch, events):
    from touken.flows.daily import DailyMixin

    class Host(DailyMixin):
        def __init__(self):
            self.device = object()
            self.calls = []

        def forge_stream(self, times=None, recipe=None, prefer_event_recipe=False):
            self.calls.append(("forge", times))
            yield "[锻刀] 点火"
            from touken.flows.report_judge import Verdict
            return Verdict(True, "✓")

        def claim_free_gift_stream(self):
            self.calls.append(("gift",))
            yield "[SHOP] 领取"
            from touken.flows.report_judge import Verdict
            return Verdict(True, "✓")

        def synthesize_stream(self):
            self.calls.append(("synth",))
            yield "[合成] 喂刀"
            from touken.flows.report_judge import Verdict
            return Verdict(True, "✓")

    monkeypatch.setattr(gs, "available_events", lambda device: events)
    return Host()


def test_daily_forge_step_deduction(monkeypatch):
    events = [event("/forge/start", {"status": 0}),
              event("/forge/startmultiple", {"status": 0, "multiple": [2]})]
    host = _daily_host(monkeypatch, events)
    msgs = list(host._daily_forge_step(times=3, recipe=None))
    assert host.calls == [("forge", 1)]
    assert any("只补 1 次" in m for m in msgs)


def test_daily_forge_step_skips_when_done(monkeypatch):
    events = [event("/forge/startmultiple", {"status": 0, "multiple": [1, 2, 3]})]
    host = _daily_host(monkeypatch, events)
    msgs = list(host._daily_forge_step(times=3, recipe=None))
    assert host.calls == []
    assert any("达标跳过" in m for m in msgs)


def test_daily_forge_step_no_records_keeps_plan(monkeypatch):
    host = _daily_host(monkeypatch, [])
    list(host._daily_forge_step(times=3, recipe=None))
    assert host.calls == [("forge", 3)]


def test_daily_gift_and_synth_skip(monkeypatch):
    events = [
        event("/shop/buy", {"shop_id": "1"}, direction="C->S"),
        event("/shop/buy", {"status": 0}),
        event("/composition/compose", {"status": 0, "sword": {}})]
    host = _daily_host(monkeypatch, events)
    list(host._daily_free_gift_step())
    list(host._daily_synthesize_step())
    assert host.calls == []

    host = _daily_host(monkeypatch, [])
    list(host._daily_free_gift_step())
    list(host._daily_synthesize_step())
    assert host.calls == [("gift",), ("synth",)]
