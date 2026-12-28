from types import SimpleNamespace

import pytest

from panel import activity_automation as loan, delegation, flower_party, server, workflow
from touken import player_control
from touken.flows.report_judge import Verdict


def finish(stream):
    while True:
        try:
            next(stream)
        except StopIteration as done:
            return done.value


def slots(order):
    return {str(i): dict(serial_id=s) for i, s in enumerate(order, 1)}


@pytest.fixture
def party(monkeypatch, tmp_path):
    ids = list("1234567")
    expected = dict(team=3, before=ids[:6], after=ids[1:], swords={k: k for k in ids})
    body = dict(party={"3": dict(status=1, slot=slots(ids[:6]))}, equip={},
                sword={s: dict(sword_id=s, status=0, hp=40, hp_max=40, protect=1,
                               fatigue=85, level=55, equip_serial_id1=1, equip_serial_id2=2) for s in ids})
    entries = [dict(serial_id=s, observation_id=f"youzu:{s}", form_status="kiwame",
                    sword_catalog_id=int(s), name_zh=f"刀{s}", level=55) for s in ids]
    monkeypatch.setattr(loan.sword_archive, "get_sword_archive", lambda: dict(entries=entries, done=True))
    monkeypatch.setattr(loan.sword_db, "find_game_sword",
                        lambda i: (i, dict(name_zh=f"刀{i}", type="短刀", rarity=1), "kiwame"))
    monkeypatch.setattr(loan, "_PENDING", tmp_path / "pending.json")
    monkeypatch.setattr(player_control, "PATH", tmp_path / "held")
    monkeypatch.setattr(flower_party.scheduler, "managed_teams", lambda: set())
    calls = []

    def fresh(agent, team):
        yield "核对"
        return body

    def apply(agent, record, *, preserve_unselected):
        assert not preserve_unselected
        order = [record["slots"][k]["observation_id"][6:] for k in "123456"]
        body["party"]["3"]["slot"] = slots(order)
        calls.append("".join(order))
        yield "换人"
        return True

    def navigate(place):
        agent.current_location = place
        yield place

    monkeypatch.setattr(loan, "fresh_body_stream", fresh)
    monkeypatch.setattr(loan.custom_formations, "apply_formation_preset_stream", apply)
    monkeypatch.setattr(loan, "_verify", lambda a, team, order: loan._lineup(body, team) == order)
    agent = SimpleNamespace(navigate_to_stream=navigate)
    return agent, expected, body, calls


@pytest.mark.parametrize("ending", ["normal", "tickets", "exception", "manual", "hold", "expedition"])
def test_whole_batch_and_restore_after_verified_rotation(party, ending):
    agent, expected, body, calls = party
    def dispatch(host, params, path):
        assert host is agent and params["runs"] == 6
        calls.append("六圈")
        body["party"]["3"]["slot"] = slots("432567")
        agent._flower_party_swap(3, 3, {i: dict(serial_id=int(s)) for i, s in enumerate("432567", 1)})
        assert loan._pending()["after"]["1"] == "4"
        yield "第二圈"
        if ending == "exception":
            raise RuntimeError("测试中断")
        if ending == "manual":
            body["party"]["3"]["slot"] = slots("342567")
        if ending == "hold":
            player_control.set_held(True)
        if ending == "expedition":
            agent._workflow_takeover_requested = True
        return Verdict(True, "⏭ 令牌已用完" if ending == "tickets" else "✓")

    stream = flower_party.run(agent, dict(team_no=3, runs=6), "", expected, dispatch)
    if ending == "exception":
        with pytest.raises(RuntimeError):
            finish(stream)
        assert finish(loan.recover_current(agent))
    else:
        result = finish(stream)
        assert result.ok
        if ending == "tickets":
            assert "令牌" in result.status
    assert agent._flower_party_swap is None
    if ending == "hold":
        assert calls == ["234567", "六圈"]
        player_control.set_held(False)
        assert finish(loan.recover_pending(agent, loan._pending()))
    assert not loan._pending()
    assert calls == ["234567", "六圈"] + ([] if ending == "manual" else ["123456"])


@pytest.mark.parametrize("location, message", [("本丸", "未能打开编队页"), ("编队", "未能核对部队3")])
def test_unavailable_formation_is_not_a_roster_change(party, monkeypatch, location, message):
    agent, expected, _, calls = party

    def unavailable(agent, team):
        agent.current_location = location
        yield "核对"
        return None

    monkeypatch.setattr(loan, "fresh_body_stream", unavailable)
    result = finish(flower_party.run(agent, {}, "", expected, None))
    assert not result.ok and message in result.status and "有变化" not in result.status
    assert not calls and not loan._pending()


@pytest.mark.parametrize("change", ["injury", "busy", "unlock", "empty", "changed", "different"])
def test_changed_conditions_do_not_dispatch_or_edit(party, change):
    agent, expected, body, calls = party
    if change == "busy":
        body["party"]["2"] = dict(status=1, slot=slots(["7"] + [None]*5))
    elif change == "changed":
        body["party"]["3"]["slot"] = slots("213456")
    else:
        field, value = dict(injury=("hp", 1), unlock=("protect", 0), empty=("equip_serial_id1", 0),
                            different=("sword_id", "9"))[change]
        body["sword"]["7"][field] = value
    result = finish(flower_party.run(agent, {}, "", expected, None))
    assert not result.ok and not calls and not loan._pending()
    if change == "changed":
        assert "有变化" in result.status


def test_only_opt_in_and_preserve_preview_during_verification(party, monkeypatch):
    _, expected, _, _ = party
    from touken import advisor
    monkeypatch.setattr(delegation, "current_event", lambda: ("hanafuda", "test"))
    monkeypatch.setattr(advisor, "load_event_cards", lambda _: {"秘宝之里": {"reward_steps": [1]}})
    monkeypatch.setattr("panel.hanafuda_goal.preview", lambda *_: None)
    monkeypatch.setattr("panel.hanafuda_goal.settings", lambda *_: dict(tickets=0, target=10000))
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {}})
    monkeypatch.setattr(flower_party, "preview", lambda t: (expected, list("234567"), "整批归还"))
    options = dict(goals=["event"])
    assert "flowerParty" not in delegation.build(options)[1]["limits"]
    options["flowerLineup"] = True
    plan, review = delegation.build(options)
    assert "整批归还" in str(review["review"])
    monkeypatch.setattr(flower_party, "preview", lambda t: pytest.fail("不能重新选人"))
    params = dict(choices=options, limits=review["limits"], signature=review["signature"])
    assert delegation.verified(params) == plan
    review["limits"]["flowerParty"]["after"].reverse()
    with pytest.raises(ValueError):
        delegation.verified(params)


def test_real_workflow_dispatch_and_return(party, monkeypatch, tmp_path):
    agent, expected, body, calls = party
    monkeypatch.setattr(workflow, "STATUS_DIR", tmp_path)
    monkeypatch.setattr(delegation, "current_event", lambda: ("hanafuda", "week"))
    def play(**kwargs):
        assert loan._lineup(body, 3) == dict(zip("123456", expected["after"]))
        assert kwargs["max_runs"] == 2 and kwargs["team_no"] == 3
        assert kwargs["rotate_captain"] and kwargs["rotate_captain_margin"] == 10
        assert not kwargs["auto_refill"]
        calls.append("两圈")
        yield "已收工"
        return Verdict(True, "✓")
    agent.hanafuda_stream = play
    nodes = [dict(type="hanafuda", params=dict(team_no=3, difficulty=4, runs=2,
                  rotate_captain=True, rotate_captain_margin=10, use_koban_refill=False))]
    limits = dict(flowerParty=expected, event=["hanafuda", "week"], extra=2)
    assert finish(workflow.run_workflow("qa", nodes, lambda _: agent, delegation_limits=limits,
                                        report_partial=True, notify_report=False))
    assert calls == ["234567", "两圈", "123456"]


def test_ambiguous_original_stays_in_place(party):
    agent, expected, body, calls = party
    body["sword"]["8"] = body["sword"]["1"].copy()
    assert not finish(flower_party.run(agent, {}, "", expected, None)).ok
    assert not calls


def test_only_empty_slot_is_filled_before_departure(party, monkeypatch):
    from touken.client_equipment import EQUIPMENT_NAMES
    from touken.flows import formation_troops
    agent, expected, body, calls = party
    body["sword"]["7"]["equip_serial_id2"] = None
    number = next(k for k, (_, name) in EQUIPMENT_NAMES.items() if name == "铳兵·特上")
    body["equip"]["90"] = dict(serial_id=90, equip_id=number, sword_serial_id=None)
    monkeypatch.setattr(flower_party.lineup_equipment, "fresh_body_stream", loan.fresh_body_stream)

    def select(team):
        yield "选择部队"
        return team == 3

    def equip(host, slot, pos, name, team, *, empty_only):
        assert (slot, pos, team, empty_only) == (6, 2, 3, True)
        body["sword"]["7"]["equip_serial_id2"] = 90
        calls.append(name)
        yield "补装"
        return True

    def dispatch(*args):
        calls.append("出阵")
        yield "收工"
        return Verdict(True)

    agent._select_team_confirmed = select
    monkeypatch.setattr(formation_troops, "equip_preset_troop_stream", equip)
    assert finish(flower_party.run(agent, {}, "", expected, dispatch)).ok
    assert calls == ["234567", "铳兵·特上", "出阵", "123456"]
    assert body["sword"]["7"]["equip_serial_id1"] == 1
    assert body["sword"]["7"]["equip_serial_id2"] == 90


def test_partial_swaps_only_recover_known_path():
    def order(s):
        return dict(zip("123456", s))
    plan = dict(team=3, before=order("123456"), after=order("231457"))
    assert loan._known_order(plan, order("123457"))
    assert not loan._known_order(plan, order("123475"))
    plan["assembled"] = True
    assert not loan._known_order(plan, order("123457"))
    plan.update(assembled=False, returning=True)
    assert loan._known_order(plan, order("231456"))
