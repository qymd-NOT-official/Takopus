"""K17 小判续派离线回归：末趟过线照收、预留队避让、接管当轮不收不派。"""
import copy
import time
from datetime import datetime
from types import SimpleNamespace

import pytest

from panel import (
    delegation,
    hanafuda_goal,
    koban_outlook,
    koban_returns as returns,
    scheduler,
    server,
    workflow,
    workflow_waits as waits,
)
from touken import advisor, expedition_sakura, game_state, player_control, practice_advice, telemetry
from touken.flows import expedition
from touken.flows.daily import DailyMixin

END = 1_900_000_000


def stamp(at):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at))


def drain(gen):
    logs = []
    try:
        for line in gen:
            logs.append(line)
    except workflow.WorkflowPaused as pause:
        return logs, pause
    return logs, None


def dispatched(calls):
    return [c[1] for c in calls if isinstance(c, tuple) and c[0] == "dispatch"]


class FakeAgent(DailyMixin):
    def __init__(self, ns, slot_codes):
        self.device = SimpleNamespace(screenshot=lambda **kw: None)
        self.config = {}
        self.current_location = "本丸"
        self.ns = ns
        self.slot_codes = slot_codes
        self.on_collect_at_home = None

    def _collect_at_home(self):
        if self.on_collect_at_home is not None:
            self.on_collect_at_home()
        return True

    def collect_expedition_stream(self, redispatch):
        assert redispatch is None
        self.ns.calls.append("collect")
        yield "已收取"
        return True

    def navigate_to_stream(self, where):
        self.current_location = where
        yield "返回本丸"

    def expedition_stream(self, team_no, era=None, map_slot=None, **kw):
        code = self.slot_codes[map_slot]
        minutes = 90 if code == "B1" else 60
        self.ns.calls.append(("dispatch", team_no))
        self.ns.records[str(team_no)] = dict(
            dispatched_at=stamp(self.ns.clock[0]), map_code=code, duration_min=minutes)
        self.current_location = "远征"
        yield "已出发"
        return True


@pytest.fixture
def ns(tmp_path, monkeypatch):
    clock = [END - 10000]
    data = SimpleNamespace(
        clock=clock,
        held=[False],
        records={},
        calls=[],
        goal=dict(end=END, reserve=30000, team=3, preset=False, difficulty=4, repeats=1),
    )
    monkeypatch.setattr(time, "time", lambda: clock[0])
    monkeypatch.setattr(waits, "PATH", tmp_path / "workflow_waits.json")
    monkeypatch.setattr(player_control, "held", lambda: data.held[0])
    monkeypatch.setattr(scheduler, "expedition_records", lambda: copy.deepcopy(data.records))
    monkeypatch.setattr(scheduler, "managed_teams", lambda *a: set())
    monkeypatch.setattr(waits, "waiting_teams", lambda: set())
    slot_codes = {1: "B1", 4: "D4"}
    monkeypatch.setattr(scheduler, "find_map", lambda code: {
        "B1": {"name": "B1", "era": 1, "slot": 1},
        "D4": {"name": "D4", "era": 1, "slot": 4},
    }.get(code))
    monkeypatch.setattr(scheduler, "has_pending_dispatch", lambda *a: False)
    monkeypatch.setattr(scheduler, "load_config", lambda: {})
    monkeypatch.setattr(advisor, "load_event_cards", lambda *_: {"秘宝之里": {"name": "秘宝之里"}})
    monkeypatch.setattr(hanafuda_goal, "window", lambda card: (None, datetime.fromtimestamp(END)))
    monkeypatch.setattr(hanafuda_goal, "preview", lambda *a, **kw: dict(cost=1000, days=10))
    monkeypatch.setattr(telemetry, "get_telemetry_store", lambda: object())
    monkeypatch.setattr(game_state, "available_events", lambda *_: [])
    monkeypatch.setattr(expedition, "reconcile_records_with_game", lambda *_: [])
    monkeypatch.setattr(expedition, "_load_exp_record", lambda: copy.deepcopy(data.records))

    def recover(agent):
        data.calls.append("recover")
        yield "已核对"
        return True

    monkeypatch.setattr(expedition_sakura, "recover_stream", recover)
    monkeypatch.setattr(koban_outlook, "forecast",
                        lambda *a, **kw: {"departures": {2: "D4", 4: "B1"}})

    def make_trip(team, code, started, minutes, left):
        data.records[str(team)] = dict(
            dispatched_at=stamp(started), map_code=code, duration_min=minutes)
        return dict(team=team, code=code, stamp=stamp(started),
                    due=started + minutes * 60 + 5, left=left)

    data.make_trip = make_trip
    data.agent = FakeAgent(data, slot_codes)
    data.path = tmp_path / "workflow_waits.json"
    return data


def test_departures_keeps_trips_crossing_event_end(ns):
    routes = [
        dict(team_no=4, map_code="B1"),
        dict(team_no=2, map_code="D4"),
        dict(team_no=3, map_code="D4"),
    ]
    ns.make_trip(4, "B1", END - 1800, 30, 1)
    ns.make_trip(2, "D4", END - 1205, 20, 1)
    ns.make_trip(3, "D4", END - 2000, 30, 1)

    pending = returns.departures(routes, {}, {4: 1, 2: 1, 3: 2}, END)

    by_team = {row["team"]: row for row in pending}
    assert set(by_team) == {2, 3, 4}
    assert by_team[4]["due"] == END + 5 and by_team[4]["left"] == 0
    assert by_team[2]["due"] == END and by_team[2]["left"] == 0
    assert by_team[3]["due"] < END and by_team[3]["left"] == 2

    ns.clock[0] = END + 10
    only_cross = [by_team[4]]
    logs, pause = drain(returns.wait(ns.goal, only_cross))
    assert logs and pause is not None
    assert pause.wake_at == END + 5
    assert pause.resume["pending"] == only_cross


def test_resume_after_end_collects_due_and_keeps_later_without_dispatch(ns):
    ns.clock[0] = END + 3600
    due_item = ns.make_trip(4, "B1", END - 1800, 30, 2)
    later_item = ns.make_trip(2, "D4", ns.clock[0] - 1800, 90, 0)
    params = {"workflow_resume": dict(reason="koban", goal=ns.goal, pending=[due_item, later_item])}

    logs, pause = drain(returns.resume("qa", params, lambda _: ns.agent))

    assert pause is not None
    assert ns.calls.count("collect") == 1
    assert dispatched(ns.calls) == []
    assert "[小判远征] 秘宝已结束，只收取已派出的归来奖励，不再续派" in logs
    assert pause.wake_at == later_item["due"]
    assert pause.resume["pending"] == [later_item]


def test_resume_after_end_last_trip_collects_and_finishes(ns):
    ns.clock[0] = END + 60
    item = ns.make_trip(4, "B1", END - 1800, 30, 0)

    logs, pause = drain(returns.resume(
        "qa", {"workflow_resume": dict(reason="koban", goal=ns.goal, pending=[item])},
        lambda _: ns.agent))

    assert pause is None
    assert ns.calls.count("collect") == 1
    assert dispatched(ns.calls) == []
    assert logs[-1] == "[小判远征] 本次收派结束"


def test_resume_due_after_end_launches_collection_until_completed(ns):
    ns.clock[0] = END + 600
    item = ns.make_trip(4, "B1", END - 1800, 30, 0)
    root = "koban-end"
    assert waits.park(root, "qa", {}, END + 5,
                      dict(reason="koban", goal=ns.goal, pending=[item]), "委托", path=ns.path)
    assert "只收取" in waits.public_records(ns.path)[0]["reason"]
    launched = []
    runner = SimpleNamespace(is_running=False,
                             start=lambda *args: launched.append(args) or "run-k")

    waits.resume_due(ns.clock[0], runner, ns.path)

    assert len(launched) == 1
    assert waits.load(ns.path)[root]["status"] == "launching"
    waits.segment_started(root, "run-k", ns.path)
    params = waits.load(ns.path)[root]["params"]

    logs, pause = drain(returns.resume("qa", params, lambda _: ns.agent))
    waits.finish("run-k", "completed", ns.path)

    assert pause is None
    assert logs[-1] == "[小判远征] 本次收派结束"
    assert ns.calls.count("collect") == 1
    assert dispatched(ns.calls) == []
    assert waits.load(ns.path)[root]["status"] == "completed"
    assert waits.public_records(ns.path) == []
    waits.resume_due(ns.clock[0] + 60, runner, ns.path)
    assert len(launched) == 1


@pytest.mark.parametrize("reservations,managed,expected_dispatched", [
    ([4, 3], set(), [2]),
    ([], {4}, [2]),
    ([2, 4], set(), []),
])
def test_resume_filters_reservations_in_addition_to_managed_and_waiting(
        ns, monkeypatch, reservations, managed, expected_dispatched):
    ns.goal["reservations"] = reservations
    monkeypatch.setattr(scheduler, "managed_teams", lambda *a: set(managed))
    monkeypatch.setattr(waits, "waiting_teams", lambda: {5})
    now = ns.clock[0]
    item4 = ns.make_trip(4, "B1", now - 7200, 30, 1)
    item2 = ns.make_trip(2, "D4", now - 7200, 60, 1)
    params = {"workflow_resume": dict(reason="koban", goal=ns.goal, pending=[item4, item2])}

    logs, pause = drain(returns.resume("qa", params, lambda _: ns.agent))

    assert dispatched(ns.calls) == expected_dispatched
    assert ns.calls.count("collect") == 1
    if expected_dispatched:
        assert pause is not None
        assert [row["team"] for row in pause.resume["pending"]] == [2]
        assert pause.resume["pending"][0]["left"] == 0
    else:
        assert pause is None
        assert logs[-1] == "[小判远征] 本次收派结束"


@pytest.mark.parametrize("moment", ["entry", "before_collect", "at_collect_start"])
def test_resume_held_player_never_collects_or_dispatches(ns, monkeypatch, moment):
    item = ns.make_trip(4, "B1", ns.clock[0] - 3600, 30, 1)
    pending = [item]
    params = {"workflow_resume": dict(reason="koban", goal=ns.goal, pending=pending)}
    made = []

    def factory(path):
        made.append(path)
        return ns.agent

    if moment == "entry":
        ns.held[0] = True
    elif moment == "before_collect":
        ns.agent.on_collect_at_home = lambda: ns.held.__setitem__(0, True)
    else:
        real_dispatch = koban_outlook.dispatch_stream
        original_collect = ns.agent.collect_expedition_stream

        def flip_then_dispatch(agent, routes, goal, **kwargs):
            ns.held[0] = True
            yield from real_dispatch(agent, routes, goal, **kwargs)

        monkeypatch.setattr(koban_outlook, "dispatch_stream", flip_then_dispatch)

    logs, pause = drain(returns.resume("qa", params, factory))

    assert pause is not None
    assert pause.resume["pending"] == pending
    assert ns.calls == []
    if moment == "entry":
        assert made == []
    else:
        assert made == ["qa"]
    if moment == "at_collect_start":
        assert ns.agent.collect_expedition_stream == original_collect


def test_delegation_persists_reservations_into_koban_goal(ns, monkeypatch):
    card = dict(start_at=datetime.fromtimestamp(END - 86400).isoformat(),
                end_at=datetime.fromtimestamp(END).isoformat(), reward_steps=[100])
    monkeypatch.setattr(advisor, "load_event_cards", lambda *_: {"秘宝之里": card})
    monkeypatch.setattr(workflow, "find_preset", lambda _: {
        "nodes": [{"type": "practice", "params": {"team_no": 2}},
                  {"type": "yosari", "params": {"team_no": 4, "map_no": 2}}],
        "after": "none",
    })
    monkeypatch.setattr(delegation, "current_event", lambda: None)
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {"sakura": {}}})
    monkeypatch.setattr(practice_advice, "preview", lambda team: "演练")
    monkeypatch.setattr(scheduler, "load_config",
                        lambda: {"common_plan": [], "automation": {"enabled": False}})
    monkeypatch.setattr(koban_outlook, "forecast", lambda *a, **kw: {"departures": {5: "B1"}})

    preset, _ = delegation.build(dict(
        goals=["daily", "expedition"], kobanDispatch=True, kobanRepeats=1, reserveCash=30000))

    params = next(n["params"] for n in preset["nodes"] if n["type"] == "expedition")
    assert params["koban_goal"]["reservations"] == [2, 4]
    assert params["koban_goal"]["repeats"] == 1
    assert params["map_5"] == "B1"
    assert not params.get("enabled_2")


def evidence(now, endpoint="/conquest/complete", **fields):
    return dict(direction="S->C", endpoint=endpoint, status=200,
                payload=dict(status=0, now_time=now, **fields))


def test_daily_keeps_working_and_stops_after_two_home_rechecks(ns, monkeypatch, tmp_path):
    from panel import activity_automation
    from touken.flows.report_judge import Verdict

    def first(agent, params, config):
        item = ns.make_trip(4, "B1", ns.clock[0] - 5500, 90, 1)
        agent._koban_watch = dict(goal=ns.goal, pending=[item])
        yield "已派遣"
        return Verdict(True)

    def chore(agent, params, config):
        ns.calls.append("chore")
        yield "完成"
        return Verdict(True)

    def unknown(*args, **kwargs):
        ns.calls.append("check")
        return None

    monkeypatch.setattr(workflow, "STATUS_DIR", tmp_path)
    monkeypatch.setattr(workflow, "_finale", lambda *a, **kw: iter(()))
    monkeypatch.setattr(activity_automation, "_pending", lambda: None)
    monkeypatch.setattr(koban_outlook, "forecast", unknown)
    monkeypatch.setitem(workflow.NODE_REGISTRY["expedition"], "run", first)
    monkeypatch.setitem(workflow.NODE_REGISTRY["task_rewards"], "run", chore)
    plan = [{"type": "expedition"}] + [{"type": "task_rewards"} for _ in range(5)]
    logs, pause = drain(workflow.run_workflow(
        "qa", plan, lambda _: ns.agent, defer_wait=True, defer_expedition=True, delegation_limits={}))
    assert pause is None and "已顺路核对两次" in str(logs)
    assert ns.calls == ["chore", "collect", "recover", "check", "chore", "check",
                        "chore", "check", "chore", "chore"]


def test_only_real_trip_wakes_and_recheck_keeps_original_allowance(ns, monkeypatch):
    now = ns.clock[0]
    due = ns.make_trip(4, "B1", now - 5500, 90, 2)
    other = ns.make_trip(2, "D4", now - 3000, 60, 0)
    state = dict(goal=ns.goal, pending=[due, other], partial=["领奖"])
    monkeypatch.setattr(koban_outlook, "forecast", lambda *a, **kw: None)
    _, pause = drain(returns.resume("qa", {"workflow_resume": state}, lambda _: ns.agent))
    assert pause.wake_at == other["due"] and pause.resume["pending"] == [other]
    assert pause.resume["deferred"] == [dict(due, retries=2)]
    assert pause.resume["partial"] == ["领奖"]
    ns.clock[0] = pause.wake_at
    monkeypatch.setattr(game_state, "available_events", lambda _: [
        evidence(ns.clock[0], "/party/list", party={"4": dict(status=1)})])
    monkeypatch.setattr(koban_outlook, "forecast", lambda *a, **kw: {"departures": {4: "B1"}})
    _, again = drain(returns.resume("qa", {"workflow_resume": pause.resume}, lambda _: ns.agent))
    assert ns.calls.count("collect") == 2 and dispatched(ns.calls) == [4]
    assert again.resume["pending"][0]["left"] == 1 and "deferred" not in again.resume


@pytest.mark.parametrize("case", ["enough", "missing", "manual", "away", "home", "expired", "reserved"])
def test_recheck_does_not_collect_again_or_blindly_dispatch(ns, monkeypatch, case):
    now = ns.clock[0]
    item = ns.make_trip(4, "B1", now - 5500, 90, 1)
    ns.records.clear()
    events = [evidence(now - 1, "/party/list", party={"4": dict(status=2)}),
              evidence(now, party_no=4)]
    if case == "enough":
        monkeypatch.setattr(koban_outlook, "forecast", lambda *a, **kw: {"departures": {}})
    elif case == "missing":
        events.clear()
    elif case == "manual":
        ns.make_trip(4, "B1", now, 90, 1)
    elif case == "away":
        events.append(evidence(now, "/conquest/start", summary={"1": dict(party_no=4)}))
    elif case == "expired":
        ns.clock[0] = END
    elif case == "reserved":
        ns.goal["reservations"] = [4]
    monkeypatch.setattr(game_state, "available_events", lambda _: events)
    state = dict(goal=ns.goal, pending=[dict(item, retries=2)])
    logs, pause = drain(returns.resume("qa", {"workflow_resume": state}, lambda _: ns.agent))
    assert "collect" not in ns.calls and "recover" not in ns.calls
    assert dispatched(ns.calls) == ([4] if case == "home" else [])
    assert (pause is not None) == (case == "home")
    assert ("不另等" in str(logs)) == (case == "missing")


def test_missing_record_requires_game_confirmation_even_on_first_collection(ns):
    item = ns.make_trip(4, "B1", ns.clock[0] - 5500, 90, 1)
    ns.records.clear()
    state = dict(goal=ns.goal, pending=[item])
    logs, pause = drain(returns.resume("qa", {"workflow_resume": state}, lambda _: ns.agent))
    assert ns.calls == ["collect", "recover"]
    assert pause is None and "不另等" in str(logs)
