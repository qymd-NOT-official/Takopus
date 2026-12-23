from types import SimpleNamespace

import pytest

from panel import activity_automation as activity


def party(members):
    return {
        "party": {"1": {"status": "1", "slot": {
            str(i): {"serial_id": serial} for i, serial in enumerate(members, 1)
        }}},
    }


def test_plan_accepts_live_numeric_strings_and_avoids_other_teams(monkeypatch):
    body = party("123456")
    body["party"]["2"] = party(["8", None, None, None, None, None])["party"]["1"]
    body["sword"] = {str(i): {"status": "0", "hp": "33", "hp_max": "33",
                             "level": "99", "sword_id": str(i), "fatigue": "49"}
                     for i in range(1, 9)}
    body["sword"]["6"]["hp"] = "30"
    entries = [{"serial_id": str(i), "observation_id": f"youzu:{i}", "level": 99,
                "name_zh": f"刀{i}", "form_status": "normal", "sword_catalog_id": i}
               for i in range(1, 9)]
    monkeypatch.setattr(activity.sword_db, "find_game_sword",
                        lambda i: (i, {"name_zh": f"刀{i}"}, "normal"))
    monkeypatch.setattr(activity, "archive_to_roster", lambda archive: archive["entries"])

    def recommend(event, rows):
        assert [row["serial_id"] for row in rows] == list("123457")
        return {"formation": {"candidates": [
            {"name": row["name_zh"], "level": row["level"], "form": row["form_status"]}
            for row in rows
        ]}}

    monkeypatch.setattr(activity.event_briefing, "build_briefing", recommend)
    plan, reason = activity._plan(body, 1, {"recommended_level": 50},
                                  {"done": True, "entries": entries}, True)
    assert reason is None
    assert plan["after"]["6"] == "7"
    assert plan["original"]["6"]["observation_id"] == "youzu:6"


@pytest.mark.parametrize(("script", "restore", "tickets", "expected_team", "missing"), [
    ("hyakki", True, 3, 1, False), ("hyakki", False, None, 1, False),
    ("edocastle", True, None, 4, False), ("edocastle", False, None, 4, False),
    ("hyakki", True, 3, 1, True), ("hyakki", True, 2, 1, False),
])
def test_run_selects_correct_team_and_only_restores_when_enabled(
        monkeypatch, tmp_path, script, restore, tickets, expected_team, missing):
    monkeypatch.setattr(activity, "_PENDING", tmp_path / "restore.json")
    selection = (script, "open")
    monkeypatch.setattr(activity, "_select_activity", lambda _: selection)
    monkeypatch.setattr(activity.sword_archive, "get_sword_archive", dict)
    before, after = dict(zip("123456", "123456")), dict(zip("123456", "123457"))
    calls, observed = [], before.copy()
    agent = SimpleNamespace(current_location="本丸", config={"edocastle": {"configured": True}})

    def navigate(location):
        agent.current_location = location
        yield location

    def tokens():
        yield "查令牌"
        return tickets

    def enter(config):
        yield "查江户城入口"
        return True

    def fresh(host, team):
        yield "读编队"
        return {"party": {str(team): party(list(observed.values()))["party"]["1"]},
                "sword": {"7": {"sword_id": "3", "equip_serial_id1": None if missing else "21"}}}

    def plan(body, team, event, archive, should_restore):
        assert team == expected_team
        return {"team": team, "before": before, "after": after,
                "changes": {"6": "7"}, "original": {"6": "6"}}, None

    def apply(host, record, *, preserve_unselected):
        assert preserve_unselected
        calls.append(("apply", record["target_team"], record["slots"]))
        observed.update(record["slots"])
        yield "换好了"
        return True

    def dispatch(script, agent, params, path):
        calls.append((script, params["team_no"]))
        assert params["runs"] == 1
        if script == "hyakki":
            assert params["auto_equip"] and not params["auto_refill"]
        if tickets == 2:
            raise RuntimeError("断线")
        yield "打完了"

    agent.navigate_to_stream = navigate
    agent.hyakki_available_tokens_stream = tokens
    agent._open_edocastle_entry = enter
    monkeypatch.setattr(activity, "fresh_body_stream", fresh)
    monkeypatch.setattr(activity, "_plan", plan)
    monkeypatch.setattr(activity, "_verify", lambda host, team, expected: observed == expected)
    monkeypatch.setattr(activity.custom_formations, "apply_formation_preset_stream", apply)
    records = []
    agent.record_event = lambda kind, **payload: records.append(payload)
    stream = activity.run(agent, {"team_no": "4", "restore_formation": restore}, "", dispatch, None)
    if tickets == 2:
        with pytest.raises(RuntimeError, match="断线"):
            list(stream)
        assert activity._pending() and observed == after
        messages = list(activity.recover_current(agent))
        assert [r["status"] for r in records] == ["planned", "verified", "interrupted", "restored"]
        assert len({r["decision_id"] for r in records}) == 1
    else:
        messages = list(stream)
    if missing:
        assert any("三日月宗近刀装有空位" in line for line in messages)
    if script == "hyakki" and tickets is None:
        assert not calls
        return
    assert calls[:2] == [("apply", expected_team, {"6": "7"}), (script, expected_team)]
    assert observed == (before if restore else after)
    assert activity._pending() is None


@pytest.mark.parametrize("moved_to_other_team", [False, True])
def test_recovery_respects_manual_changes(monkeypatch, tmp_path, moved_to_other_team):
    before, after = dict(zip("123456", "123456")), dict(zip("123456", "123457"))
    checkpoint = {"team": 1, "before": before, "after": after,
                  "original": {"6": "6"}, "status": "pending"}
    monkeypatch.setattr(activity, "_PENDING", tmp_path / "restore.json")
    activity._save_pending(checkpoint)

    def fresh(agent, team):
        yield "读编队"
        body = party("123457" if moved_to_other_team else "123459")
        if moved_to_other_team:
            body["party"]["2"] = party(["6", None, None, None, None, None])["party"]["1"]
        return body

    monkeypatch.setattr(activity, "fresh_body_stream", fresh)
    step = activity._restore(None, activity._pending())
    assert next(step) == "读编队"
    assert "保留游戏里的现状" in next(step)
    with pytest.raises(StopIteration) as done:
        next(step)
    assert done.value.value is True
    assert activity._pending() is None



def _run(gen):
    """生成器函数的返回值在 StopIteration.value 里。"""
    try:
        while True:
            next(gen)
    except StopIteration as stop:
        return stop.value

def _pending_checkpoint(tmp_path, monkeypatch, with_decision=True):
    """写一份待归还断点，返回 record。"""
    record = {"team": 1, "before": dict(zip("123456", "123456")),
              "after": dict(zip("123456", "123457")), "original": {"6": "6"},
              "status": "pending"}
    if with_decision:
        record["decision_id"] = "tok-1"
    monkeypatch.setattr(activity, "_PENDING", tmp_path / "restore.json")
    activity._save_pending(record)
    return record


def _agent():
    agent = SimpleNamespace(current_location="本丸", _activity_loan=None)
    agent.records = []
    agent.record_event = lambda kind, **payload: agent.records.append(payload)

    def navigate(location):
        agent.current_location = location
        yield location

    agent.navigate_to_stream = navigate
    return agent


def test_recover_pending_after_restart(monkeypatch, tmp_path):
    """重启后：本地进程标记丢光，按 pending 文件接手归还，成功则清账。"""
    record = _pending_checkpoint(tmp_path, monkeypatch, with_decision=False)
    agent = _agent()
    monkeypatch.setattr("touken.player_control.held", lambda: False)

    def restore(host, plan):
        yield "还原中"
        activity._save_pending({**plan, "status": "restored"})  # 真 _restore 的收尾动作
        return True

    monkeypatch.setattr(activity, "_restore", restore)
    stream = activity.recover_pending(agent, activity._pending())
    assert "核对上次借用的部队1" in next(stream)
    assert _run(stream) is True
    # decision_id 重启后补发并持久化，归还成功后断点清空、标记归还
    assert activity._pending() is None
    assert agent._activity_loan is None


def test_recover_pending_respects_player_control(monkeypatch, tmp_path):
    """玩家接管中：recover_pending 直接不动，断点原样保留。"""
    _pending_checkpoint(tmp_path, monkeypatch)
    agent = _agent()
    monkeypatch.setattr("touken.player_control.held", lambda: True)
    assert _run(activity.recover_pending(agent, activity._pending())) is False
    assert agent._activity_loan is None
    assert activity._pending()["status"] == "pending"


def test_recover_interrupted_keeps_pending(monkeypatch, tmp_path):
    """归还途中翻车：断点保留待归还，记录中断事实，标记不丢。"""
    record = _pending_checkpoint(tmp_path, monkeypatch)
    agent = _agent()
    agent._activity_loan = record["decision_id"]

    def restore(host, plan):
        yield "还原中"
        raise RuntimeError("画面卡死")

    monkeypatch.setattr(activity, "_restore", restore)
    assert _run(activity.recover_current(agent)) is False
    assert agent._activity_loan == "tok-1"
    assert activity._pending()["status"] == "pending"
    assert any(r.get("reason") == "归还时中断" and r.get("status") == "pending"
               for r in agent.records)


def test_recover_restore_failed_reports_pending(monkeypatch, tmp_path):
    """归还核对没通过（非异常）：同样保留断点并记「暂未核对原阵容」。"""
    record = _pending_checkpoint(tmp_path, monkeypatch)
    agent = _agent()
    agent._activity_loan = record["decision_id"]

    def restore(host, plan):
        yield "还原中"
        return False

    monkeypatch.setattr(activity, "_restore", restore)
    assert _run(activity.recover_current(agent)) is False
    assert activity._pending()["status"] == "pending"
    assert any(r.get("reason") == "暂未核对原阵容" for r in agent.records)
