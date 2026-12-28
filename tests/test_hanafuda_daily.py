from types import SimpleNamespace

import pytest

from panel import daily_history, daily_progress, delegation, delegation_limits, scheduled_gameplay, server, workflow
from test_training_history import event
from touken import advisor, telemetry
from touken.sword_receipts import build_receipts, hanafuda_rounds, write_receipts


def flower(start, *, defeat=False):
    return [
        event("/sally/eventsally", start, True, event_id=15),
        event("/sally/eventsally", start+1),
        event("/battle/battle", start+2, koikoi={"point": 3}, result={"rank": 3}),
        event("/battle/battle", start+3, koikoi={"point": 9}, result={"rank": 6 if defeat else 3},
              finish={"is_finish": not defeat, "square_category": 3}),
    ]


def test_only_one_settlement_per_confirmed_entry():
    rows = flower(100)
    assert len(list(hanafuda_rounds(rows + rows[-1:]))) == 1
    assert not list(hanafuda_rounds(rows[:-1]))
    assert not list(hanafuda_rounds(rows[1:]))
    assert not list(hanafuda_rounds(rows[:-1] + [event("/sally/eventreturn", 102)] + rows[-1:]))
    rows[-1]["payload"].pop("koikoi")
    assert not list(hanafuda_rounds(rows))


@pytest.fixture
def session(tmp_path, monkeypatch):
    import time
    start = delegation_limits.day_start(time.time()) - 86400
    store = telemetry.TelemetryStore(tmp_path / "telemetry.db")
    monkeypatch.setattr(telemetry, "get_telemetry_store", lambda: store)
    monkeypatch.setattr(advisor, "load_event_cards", lambda _: {})
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {}})
    monkeypatch.setattr(workflow, "find_preset", lambda _: {"nodes": []})
    monkeypatch.setattr(delegation, "_event_sources", lambda: ({}, []))
    monkeypatch.setattr(delegation, "current_event", lambda: ("hanafuda", "test"))
    window = dict(event_key="test", start_at=start-100, end_at=start+90000)
    monkeypatch.setattr(scheduled_gameplay, "event_window", lambda *_: window)
    for mod in (daily_history, daily_progress):
        monkeypatch.setattr(mod, "LOG_DIR", tmp_path)
    for mod in (daily_progress, delegation, delegation_limits):
        monkeypatch.setattr(mod, "time", SimpleNamespace(time=lambda: start+600))
    login = event("/login/start", start+1, user_id=123, server_id=1, created_at="test", secretary=42)
    rows = [login] + flower(start+5) + flower(start+20, defeat=True)
    receipts = build_receipts(rows)
    write_receipts(store, receipts)
    assert write_receipts(store, receipts)["written"] == 0
    monkeypatch.setattr(delegation_limits, "available_events", lambda _: rows)
    return start, rows


@pytest.mark.parametrize("args,expected", [
    (dict(goals=["daily"]), 4),
    (dict(goals=["daily", "event"], eventRuns=5), 5),
    (dict(goals=["event"], eventRuns=3), 3),
    (dict(goals=["event"], eventRuns=5, eventMode="today"), 3),
])
def test_preview_and_execution(session, args, expected):
    plan, preview = delegation.build(args)
    assert preview["progress"][-1]["confirmed"] == 2
    assert delegation.verified(dict(choices=args, limits=preview["limits"], signature=preview["signature"])) == plan
    params = next(n["params"] for n in plan["nodes"] if n["type"] == "hanafuda")
    actual, _ = delegation_limits.adjust(None, "hanafuda", params, preview["limits"])
    assert actual["runs"] == expected
    assert not actual["use_koban_refill"]


def test_recheck_on_resume_and_isolate_other_accounts(session):
    start, rows = session
    _, preview = delegation.build(dict(goals=["daily"]))
    def remaining(runs):
        return delegation_limits.adjust(None, "hanafuda", {"runs": runs}, preview["limits"])
    rows[:] = [event("/login/start", start+40, user_id=123, server_id=1, created_at="test", secretary=42)]
    rows.extend(flower(start+50))
    assert remaining(5)[0]["runs"] == 3
    assert remaining(2)[0]["runs"] == 2
    for t in (60, 70, 80):
        rows.extend(flower(start+t))
    assert remaining(6)[1].startswith("✓")
    rows[:] = [event("/login/start", start+100, user_id=456, server_id=1, created_at="test", secretary=42)]
    assert remaining(6)[1].startswith("⚠")


@pytest.mark.parametrize("home", [True, False])
def test_daily_tail_requires_verified_return_after_full_inventory(session, monkeypatch, tmp_path, home):
    from touken.flows.report_judge import Verdict
    from panel import activity_automation

    calls = []
    def gate():
        yield "已检查"
        return True

    def navigate(place):
        assert place == "本丸"
        agent.current_location = place if home else "锻刀"
        yield place

    agent = SimpleNamespace(current_location="锻刀", navigate_to_stream=navigate, _daily_update_gate=gate)
    monkeypatch.setattr(activity_automation, "_pending", lambda: None)
    monkeypatch.setattr(workflow, "STATUS_DIR", tmp_path)
    tail = ["task_rewards", "inbox_scan", "snapshot", "ledger_sync"]
    def runner(kind):
        def step(agent, params, path):
            calls.append(kind)
            yield kind
            if kind == "forge":
                assert agent._workflow_forge_target
                return Verdict(False, "⚠ 刀位不足")
            if kind == "practice":
                return Verdict(True, "⚠ 演练还差 1 胜")
            if kind == "hanafuda":
                assert params["runs"] == 4
                return Verdict(True, "⏭ 令牌已用完")
            return Verdict(True, "✓")
        return step

    _, summary = delegation.build(dict(goals=["daily"]))
    nodes = []
    for kind in ["forge", "practice", "hanafuda", *tail]:
        nodes.append(dict(type=kind, params=dict(runs=6)))
        monkeypatch.setitem(workflow.NODE_REGISTRY, kind, dict(type=kind, label=kind, run=runner(kind)))
    original = delegation_limits.adjust
    def adjust(agent, kind, params, limits):
        return original(agent, kind, params, limits) if kind == "hanafuda" else (params, "")
    monkeypatch.setattr(delegation_limits, "adjust", adjust)
    messages = []
    with pytest.raises(workflow.WorkflowPartial if home else workflow.WorkflowFailed):
        messages.extend(workflow.run_workflow("qa", nodes, lambda _: agent, daily_mode=True,
                        delegation_limits=summary["limits"], notify_report=False, report_partial=True))
    if home:
        assert calls == ["forge", "practice", "hanafuda", *tail]
        assert any("未完成：forge、practice" in line and "已跳过：hanafuda" in line for line in messages)
    else:
        assert calls == ["forge"]
