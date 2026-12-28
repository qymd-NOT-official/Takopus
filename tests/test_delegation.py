import copy

import pytest

from panel import delegation, scheduler, server, workflow
from touken.flow_control import FlowAborted


@pytest.fixture(autouse=True)
def data(monkeypatch):
    nodes = [{"type": k, "params": {}} for k in
             ("login", "practice", "forge", "auto_activity", "task_rewards", "logout")]
    nodes.insert(3, {"type": "yosari", "params": {"team_no": 4, "auto_refill": True}})
    monkeypatch.setattr(workflow, "find_preset", lambda _: {"nodes": nodes, "after": "shutdown"})
    monkeypatch.setattr(delegation, "current_event", lambda: ("hyakki", "week1"))
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {
        "hyakki": {"auto_refill": True}, "sortie": {"repair_threshold": "medium"}}})
    monkeypatch.setattr(scheduler, "load_config", lambda: {
        "common_plan": [{"team_no": i, "enabled": True, "map_code": "x"} for i in range(2, 6)],
        "automation": {"enabled": True, "mode": "preset", "teams": [5]}})
    monkeypatch.setattr(scheduler, "find_map", lambda _: {"name": "测试", "era": 1, "slot": 1})
    return nodes


@pytest.mark.parametrize("goals,runs", [(["daily"], 0), (["daily", "event"], 2)])
def test_disabled_daily_battles_do_not_raise_explicit_event_target(monkeypatch, data, goals, runs):
    source = {"nodes": [n for n in data if n["type"] not in ("yosari", "auto_activity")],
              "daily_ui": {"rows": [{"id": k, "enabled": False} for k in ("yosari", "activity")]}}
    monkeypatch.setattr(workflow, "find_preset", lambda _: source)
    options = {"goals": goals, "eventRuns": 2, "yosariTeam": 3}
    plan, preview = delegation.build(options)
    assert not preview["dailyYosari"] and not preview["dailyEvent"]
    assert "yosari" not in preview["limits"]["recorded"]
    assert preview["limits"]["target"] is None
    assert not any(n["type"] == "yosari" for n in plan["nodes"])
    assert sum(n["params"]["runs"] for n in plan["nodes"] if n["type"] == "hyakki") == runs
    assert delegation.build(options, approved=preview["limits"])[0] == plan


def test_only_activity(data):
    original = copy.deepcopy(data)
    plan, summary = delegation.build({"goals": ["event"], "eventRuns": 2})
    assert [n["type"] for n in plan["nodes"]] == ["boot_emulator", "login", "hyakki", "task_rewards"]
    assert plan["nodes"][-2]["params"]["auto_equip"] is True
    assert "用库存补空位" in summary["details"]["event"][0]
    assert plan["nodes"][-2]["params"]["auto_refill"] is False
    assert plan["nodes"][-2]["params"]["runs"] == 2
    assert summary["ready"] and not plan["daily_mode"] and plan["after"] == "none"
    assert data == original


@pytest.mark.parametrize("requested,expected", [(1, 6), (12, 12)])
def test_merge_and_reserve(data, requested, expected):
    plan, summary = delegation.build({"goals": sorted(delegation.GOALS), "eventRuns": requested})
    assert [n["type"] for n in plan["nodes"]] == [
        "boot_emulator", "login", "expedition", "practice", "forge", "yosari", "hyakki",
        "sortie", "task_rewards"]
    p = {n["type"]: n["params"] for n in plan["nodes"]}
    assert p["hyakki"]["runs"] == expected
    assert p["yosari"]["runs"] == 3 and p["yosari"]["auto_refill"] is False
    assert data[3]["params"]["auto_refill"] is True
    assert p["sortie"]["repair_threshold"] == "medium"
    assert summary["details"]["expedition"] == ["收取归来奖励"]
    assert server._daily_plan_inputs({"expedition": p["expedition"]})[4] == []


def test_expedition_only():
    plan, _ = delegation.build({"goals": ["expedition"]})
    routes = server._daily_plan_inputs({"expedition": plan["nodes"][-2]["params"]})[4]
    assert [r["team_no"] for r in routes] == [2, 3, 4]


def test_today_merges_once_and_rechecks_before_start(tmp_path, monkeypatch):
    from panel import daily_progress
    from touken.sword_receipts import build_receipts, write_receipts
    from touken.telemetry import TelemetryStore
    from datetime import datetime
    now = datetime.fromisoformat("2026-12-19T09:00:00+08:00").timestamp()
    window = dict(start_at=now - 86400, end_at=now + 86400, event_key="week1")
    monkeypatch.setattr(delegation, "_event_sources", lambda: ({}, []))
    monkeypatch.setattr(delegation.scheduled_gameplay, "event_window", lambda *a: window)
    monkeypatch.setattr(daily_progress, "LOG_DIR", tmp_path)
    monkeypatch.setattr(daily_progress, "time", type("Clock", (), {"time": lambda: now}))
    store = TelemetryStore(tmp_path / "telemetry.db")

    def response(ep, offset, **data):
        return dict(direction="S->C", endpoint=ep, status=200,
                    payload=dict(now_time=now - 1000 + offset, status=0, **data))

    events = [response("/login/start", 0, secretary=1),
              response("/sally", 1, event={"5": dict(event_id=5, raid={"time": 2}, **window)})]
    def add_round(i):
        events.extend([response("/sally/raid_sally", i), response("/battle/battle", i + 1, result={"exp": 1}),
                       response("/sally/eventreturn", i + 2)])
        write_receipts(store, build_receipts(events))

    for i in (10, 110, 210, 310):
        add_round(i)
    choices = dict(goals=["daily", "event", "training"], eventMode="today", eventRuns=12, loops=7)
    plan, summary = delegation.build(choices)
    runs = {n["type"]: n["params"].get("runs") for n in plan["nodes"]}
    assert (runs["hyakki"], runs["sortie"], runs["yosari"]) == (8, 7, 3)
    assert summary["progress"][-1]["confirmed"] == 4
    assert summary["todayTarget"] == 12
    assert summary["estimatedEventRuns"] == 8
    merged = delegation.build(dict(choices, eventMode="extra", eventRuns=1))[1]
    assert merged["estimatedEventRuns"] == 2
    assert merged["limits"]["eventRuns"] == 6
    params = dict(choices=choices, signature=summary["signature"])
    assert delegation.verified(params) == plan
    assert delegation.build(dict(choices, eventRuns=2))[1]["progress"][-1]["remainingMax"] == 2
    add_round(410)
    # 新版预览携带原上限，交给执行时逐块缩减；无上限的旧请求仍需刷新。
    approved = dict(params, limits=summary["limits"])
    assert delegation.verified(approved) == plan
    with pytest.raises(ValueError):
        delegation.verified(dict(approved, limits=dict(approved["limits"], eventRuns=9)))
    with pytest.raises(ValueError, match="刷新"):
        delegation.verified(params)
    assert delegation.build(choices)[1]["progress"][-1]["remainingMax"] == 7
    only = dict(choices, goals=["event"], eventRuns=5)
    done, summary = delegation.build(only)
    assert summary["ready"] and [n["type"] for n in done["nodes"]] == ["boot_emulator", "login", "task_rewards"]
    write_receipts(store, build_receipts([response("/login/start", 500, secretary=1)]))
    assert not delegation.build(only)[1]["ready"]
    other, summary = delegation.build(choices)
    assert summary["ready"] and summary["progress"][-1]["confirmed"] is None
    assert "hyakki" not in [n["type"] for n in other["nodes"]]
    assert delegation.build(dict(only, eventMode="extra", eventRuns=2))[0]["nodes"][-2]["params"]["runs"] == 2


def test_today_does_not_fall_back_to_full_runs(monkeypatch):
    monkeypatch.setattr(delegation, "current_event", lambda: ("osaka", "week2"))
    choices = dict(goals=["event"], eventMode="today", eventRuns=12)
    assert not delegation.build(choices)[1]["ready"]
    with pytest.raises(ValueError):
        delegation.build(dict(choices, eventMode="unexpected"))


def test_unavailable(monkeypatch):
    monkeypatch.setattr(delegation, "current_event", lambda: None)
    assert not delegation.build({"goals": ["event"]})[1]["ready"]
    assert delegation.build({"goals": ["daily"]})[1]["ready"]
    assert not delegation.build({"goals": []})[1]["ready"]


def test_worker_rechecks_and_passes_floor(monkeypatch):
    monkeypatch.setattr(delegation, "current_event", lambda: ("osaka", "week1"))
    choices = {"goals": ["event"], "floor": 81}
    params = {"workflow_id": delegation.ID, "choices": choices,
              "signature": delegation.build(choices)[1]["signature"]}
    captured = []

    def run(path, plan, **kwargs):
        captured.extend(plan)
        yield "started"

    monkeypatch.setattr(workflow, "run_workflow", run)
    assert list(server._build_workflow("unused", params)) == ["started"]
    assert captured[-2]["params"]["target_floor"] == 81
    assert captured[-2]["params"]["select_floor"] is True
    monkeypatch.setattr(delegation, "current_event", lambda: ("osaka", "week2"))
    with pytest.raises(FlowAborted):
        list(server._build_workflow("unused", params))


@pytest.mark.parametrize("bad", [0, 100, True, "1", 1.5])
def test_reject_invalid_count(bad):
    with pytest.raises(ValueError):
        delegation.build({"goals": ["training"], "loops": bad})


def test_one_off_yosari_switch_releases_the_old_team(data):
    choices = {"goals": ["daily", "expedition"], "yosariTeam": 3}
    plan, _ = delegation.build(choices)
    p = {n["type"]: n["params"] for n in plan["nodes"]}
    assert p["yosari"]["team_no"] == 3
    assert data[3]["params"]["team_no"] == 4
    routes = server._daily_plan_inputs({"expedition": p["expedition"]})[4]
    assert [r["team_no"] for r in routes] == [4]


def test_preview_rejects_changed_plan_and_does_not_run_in_ledger(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setattr(server, "_jp_mode", lambda: False)
    monkeypatch.setattr(server, "_ledger_mode", lambda: False)
    client = TestClient(server.app)
    choices = {"goals": ["event"]}
    preview = client.post("/api/delegation/preview", json=choices).json()
    choices["eventRuns"] = 10
    response = client.post("/api/scripts/run", json={"script": "workflow", "params": {
        "workflow_id": delegation.ID, "signature": preview["signature"], "choices": choices,
        "limits": preview["limits"]}})
    assert response.status_code == 409
    monkeypatch.setattr(server, "_ledger_mode", lambda: True)
    assert client.post("/api/delegation/preview", json=choices).status_code == 403
    monkeypatch.setattr(server, "_jp_mode", lambda: True)
    monkeypatch.setattr(server, "_ledger_mode", lambda: False)
    assert client.post("/api/delegation/preview", json=choices).status_code == 403


@pytest.mark.parametrize("goals", [["daily"], ["event"], ["training"], ["expedition"], sorted(delegation.GOALS)])
def test_reward_check_once_after_all_goals(data, goals):
    data.extend([{"type": "task_rewards", "params": {}}, {"type": "snapshot", "params": {}}])
    nodes = delegation.build({"goals": goals})[0]["nodes"]
    kinds = [n["type"] for n in nodes]
    assert kinds.count("task_rewards") == 1
    assert kinds[kinds.index("task_rewards") + 1:] == (["snapshot"] if "daily" in goals else [])


def test_auto_practice_keeps_expedition_reservations_without_applying_presets(data):
    options = {"goals": ["daily", "expedition"], "autoPractice": True}
    original = copy.deepcopy(data)
    plan, summary = delegation.build(options)
    params = {n["type"]: n["params"] for n in plan["nodes"]}
    assert params["practice"]["practice_pool"] == [2, 4]
    assert "team_no" not in params["practice"]
    assert any("部队2、4" in line for line in summary["details"]["daily"])
    assert data == original
    data[1]["params"]["team_no"] = "preset:missing"
    plan, _ = delegation.build(dict(options, goals=["daily"]))
    practice = next(n["params"] for n in plan["nodes"] if n["type"] == "practice")
    assert practice["practice_pool"] == [2, 3, 4] and "team_no" not in practice
    assert data[1]["params"]["team_no"] == "preset:missing"
    with pytest.raises(ValueError):
        delegation.build(dict(options, autoPractice=False))


def test_formation_strategy_only_enabled_for_this_commission(data):
    original = copy.deepcopy(data)
    for choice in ("matchup", True, False):
        plan, summary = delegation.build({"goals": ["daily"], "autoPractice": choice})
        params = next(n["params"] for n in plan["nodes"] if n["type"] == "practice")
        assert bool(params.get("practice_matchup")) == (choice == "matchup")
        assert any("选队和阵形" in line for line in summary["details"]["daily"]) == (choice == "matchup")
    assert data == original


def test_manual_dispatch_exclusion_survives_replanning(data):
    choices = dict(goals=["daily", "expedition"], skipDispatch=[4], autoPractice=True)
    _, first = delegation.build(choices)
    assert {r["team"] for r in first["dispatchChoices"] if r["reason"]} == {2, 4, 5}
    choices["yosariTeam"] = 3
    _, preview = delegation.build(choices)
    assert [g["title"] for g in preview["review"]] == ["远征", "日课", "活动", "收尾"]
    assert preview["review"][0]["lines"] == ["收取归来奖励"]
    assert [row["reason"] for row in preview["dispatchBoard"]] == [
        "留给演练", "留给异去", "本次指定不派", "独立排班负责"]
    assert any("部队2、3、4" in line for line in preview["details"]["daily"])
    plan = delegation.verified(dict(choices=choices, signature=preview["signature"], limits=preview["limits"]))
    assert not plan["nodes"][2]["params"]["enabled_4"]
    assert "部队4" in delegation.build(dict(choices, skipDispatch=[]))[1]["details"]["expedition"][1]
    with pytest.raises(ValueError):
        delegation.build(dict(choices, skipDispatch=[1]))


def test_review_excludes_advisory_changes(data, monkeypatch):
    from panel import formation_preview
    monkeypatch.setattr(formation_preview, "training_advice", lambda _: ["建议换护卫"])
    _, preview = delegation.build(dict(goals=["training"]))
    assert preview["advice"]["training"] == ["建议换护卫"]
    assert "建议换护卫" not in str(preview["review"])


@pytest.fixture
def koban_plan(monkeypatch):
    from panel import hanafuda_goal, koban_outlook
    from touken import advisor, telemetry
    import time
    from datetime import datetime

    now = time.time()
    card = dict(start_at=datetime.fromtimestamp(now-60).isoformat(),
                end_at=datetime.fromtimestamp(now+864000).isoformat(), reward_steps=[100])
    monkeypatch.setattr(advisor, "load_event_cards", lambda _: {"秘宝之里": card})
    monkeypatch.setattr(hanafuda_goal, "preview", lambda *_: dict(cost=1000, days=10))
    monkeypatch.setattr(koban_outlook.game_sword_archive, "read_archive", lambda _: None)
    monkeypatch.setattr(koban_outlook, "members", lambda *_: [
        dict(sword_type="打刀", injury=None, level=90, fatigue=100)]*6)
    schedule = dict(common_plan=[dict(team_no=2, enabled=True, map_code="C1", formation_id="old")],
                    automation=dict(enabled=False, teams=[2, 3, 4], sakura_before_dispatch=True))
    monkeypatch.setattr(scheduler, "load_config", lambda: schedule)

    class Store:
        def client_item_inventory(self, at):
            return {"resources": {"小判": {"count": 1000, "observed_at": now-20}}}

        def recent_events(self, **kwargs):
            return []

    monkeypatch.setattr(telemetry, "get_telemetry_store", Store)
    return schedule


def test_koban_dispatch_is_opt_in_and_only_uses_spare_teams(koban_plan):
    opts = dict(goals=["expedition"], kobanDispatch=True, reserveCash=30000)
    original = copy.deepcopy(koban_plan)
    preset, preview = delegation.build(opts)
    assert delegation.verified(dict(choices=opts, limits=preview["limits"], signature=preview["signature"])) == preset
    params = next(n["params"] for n in preset["nodes"] if n["type"] == "expedition")
    assert params["map_2"] == "D4" and params["map_4"] == "B1"
    board = preview["dispatchBoard"]
    assert board[0]["destination"].startswith("D4 ") and not board[0]["preset"]
    assert board[1]["reason"] == "留给秘宝之里"
    assert board[2]["destination"].startswith("B1 ") and not board[2]["sakura"]
    assert not params.get("enabled_3") and not params.get("preset_2") and not params["sakura_before_dispatch"]
    assert "D4" in str(preview["review"]) and "B1" in str(preview["review"])
    assert koban_plan == original
    koban_plan["automation"].update(enabled=True, mode="custom")
    koban_plan["entries"] = [{"team_no": 2, "enabled": True}]
    _, preview = delegation.build(dict(opts, skipDispatch=[4]))
    assert not preview["flower"]["outlook"]["departures"]
    assert "不加派" in str(preview["review"])
    assert [row["team"] for row in preview["dispatchChoices"]] == [4]
    _, preview = delegation.build(dict(opts, goals=["daily", "expedition"]))
    assert not preview["flower"]["outlook"]["departures"]


@pytest.mark.parametrize("daily", [False, True])
@pytest.mark.parametrize("cash,change,expected", [
    (1000, "", [2, 4]), (30900, "", [4]), (31000, "", []),
    (1000, "owned", [4]), (1000, "failed", []), (1000, "expired", []),
])
def test_koban_dispatch_rechecks_after_collection(koban_plan, monkeypatch, daily, cash, change, expected):
    import time
    from touken import expedition_sakura, game_state
    from touken.flows import expedition
    from touken.flows.daily import DailyMixin

    opts = dict(goals=["expedition"], kobanDispatch=True, reserveCash=30000)
    preset, _ = delegation.build(opts)
    params = next(n["params"] for n in preset["nodes"] if n["type"] == "expedition")
    calls = []

    class Agent(DailyMixin):
        def collect_expedition_stream(self, redispatch):
            assert redispatch is None
            calls.append("collect")
            if change == "failed":
                yield "[远征] ✗ 收取失败"
                return
            if change == "owned":
                koban_plan["automation"].update(enabled=True, mode="custom")
                koban_plan["entries"] = [{"team_no": 2, "enabled": True}]
            if change == "expired":
                from touken import advisor
                monkeypatch.setattr(advisor, "load_event_cards", lambda _: {})
            yield "已收取"

        def expedition_stream(self, **kwargs):
            assert not kwargs.get("sakura_before_dispatch")
            calls.append(kwargs["team_no"])
            yield "已派遣"

    def recover(agent):
        yield "已核对"
        return True

    def events(device):
        assert calls == ["collect"]
        return [dict(direction="S->C", status=200, endpoint="/home",
                     payload=dict(status=0, now_time=time.time()-1, currency=dict(money=cash)))]

    monkeypatch.setattr(game_state, "available_events", events)
    monkeypatch.setattr(expedition_sakura, "recover_stream", recover)
    monkeypatch.setattr(expedition, "reconcile_records_with_game", lambda _: [])
    monkeypatch.setattr(expedition, "_load_exp_record", lambda: {})
    stream = (workflow.NODE_REGISTRY["expedition"]["daily_run"](Agent(), params, None) if daily else
              server._build_workflow_expedition(Agent(), None, params))
    list(stream)
    assert calls == ["collect", *expected]


def test_koban_wait_resume_keeps_completed_dispatch(koban_plan, monkeypatch):
    from panel import koban_outlook
    opts = dict(goals=["expedition"], kobanDispatch=True, kobanRepeats=2, reserveCash=30000)
    preset, preview = delegation.build(opts)
    assert "最多再派 2 趟" in str(preview["review"])
    params = dict(choices=opts, signature=preview["signature"], limits=preview["limits"])
    assert delegation.verified(params) == preset
    monkeypatch.setattr(koban_outlook, "members", lambda *_: [])
    with pytest.raises(ValueError):
        delegation.verified(params)
    params["workflow_resume"] = dict(nodes=preset["nodes"], next_index=3)
    assert delegation.verified(params) == preset
    for invalid in (True, -1, 4, 1.5):
        with pytest.raises(ValueError, match="最多续派"):
            delegation.build(dict(opts, kobanRepeats=invalid))


def test_koban_returns_end_to_end(koban_plan, tmp_path, monkeypatch):
    import time
    from types import SimpleNamespace
    from panel import activity_automation, koban_returns, workflow_waits as waits
    from touken import expedition_sakura, game_state, player_control
    from touken.flows import expedition
    from touken.flows.daily import DailyMixin

    clock = [int(time.time())]
    held = [False]
    calls, records = [], {}
    monkeypatch.setattr(time, "time", lambda: clock[0])
    monkeypatch.setattr(waits, "PATH", tmp_path / "waits.json")
    monkeypatch.setattr(workflow, "STATUS_DIR", tmp_path)
    monkeypatch.setattr(workflow, "_finale", lambda *a, **kw: iter(()))
    monkeypatch.setattr(activity_automation, "_pending", lambda: None)
    monkeypatch.setattr(player_control, "held", lambda: held[0])
    monkeypatch.setattr(scheduler, "expedition_records", lambda: copy.deepcopy(records))
    monkeypatch.setattr(scheduler, "has_pending_dispatch", lambda *_: False)
    monkeypatch.setattr(game_state, "available_events", lambda _: [])
    monkeypatch.setattr(expedition, "_load_exp_record", lambda: records)
    monkeypatch.setattr(expedition, "reconcile_records_with_game", lambda _: [])
    monkeypatch.setattr(waits, "waiting_teams", lambda: set())

    def recover(agent):
        yield "已核对"
        return True

    monkeypatch.setattr(expedition_sakura, "recover_stream", recover)

    class Agent(DailyMixin):
        device = SimpleNamespace(screenshot=lambda **kw: None)
        current_location = "本丸"

        def _collect_at_home(self):
            return True

        def navigate_to_stream(self, where):
            self.current_location = where
            yield "返回本丸"

        def collect_expedition_stream(self, redispatch):
            calls.append("collect")
            yield "已收取"
            return True

        def expedition_stream(self, team_no, **kw):
            calls.append(team_no)
            records[str(team_no)] = dict(dispatched_at=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(clock[0])),
                                         map_code="B1" if team_no == 4 else "D4",
                                         duration_min=90 if team_no == 4 else 360)
            self.current_location = "远征"
            yield "已出发"

    monkeypatch.setattr(server, "_make_agent", lambda _: Agent())
    opts = dict(goals=["expedition"], kobanDispatch=True, kobanRepeats=1, reserveCash=30000)
    preset, _ = delegation.build(opts)
    nodes = [n for n in preset["nodes"] if n["type"] == "expedition"]
    with pytest.raises(workflow.WorkflowPaused) as pause:
        list(workflow.run_workflow("qa", nodes, server._make_agent, defer_wait=True, delegation_limits={}))
    assert calls == ["collect", 2, 4]
    assert waits.park("start", "qa", {"choices": opts}, pause.value.wake_at, pause.value.resume, "委托")
    assert waits.public_records()[0]["name"] == koban_returns.NAME
    launched = []
    runner = SimpleNamespace(is_running=False, start=lambda *args: launched.append(args) or "child")
    for expected in ([4], [], [2], []):
        clock[0] = waits.load()["start"]["wake_at"]
        waits.recover()
        held[0] = True
        waits.resume_due(clock[0], runner)
        assert not launched
        held[0] = False
        waits.resume_due(clock[0], runner)
        script, path, params = launched.pop()
        assert "choices" not in params and script == "workflow"
        waits.segment_started("start", "child")
        calls.clear()
        try:
            list(server._build_workflow(path, params))
        except workflow.WorkflowPaused as paused:
            assert waits.park("child", path, params, paused.wake_at, paused.resume, "续派")
        else:
            waits.finish("child", "completed")
        assert calls == ["collect", *expected]
    assert waits.load()["start"]["status"] == "completed"
    assert not waits.public_records()
