from copy import deepcopy
from types import SimpleNamespace

import pytest

from panel import delegation, server, training_plan as training
from touken.flow_control import FlowAborted


@pytest.fixture
def state(monkeypatch, tmp_path):
    swords = {str(n): dict(sword_id=n, level=99 if n < 5 else 41, hp=33, hp_max=33,
                           fatigue=80, status="0") for n in range(1, 11)}
    slots = dict(zip("123456", "123456"))
    data = dict(swords=swords, formation={"teams": {"3": dict(home=True, slots=slots)}})
    monkeypatch.setattr(training.game_sword_archive, "read_archive", lambda _: data)
    monkeypatch.setattr(training.sword_db, "find_game_sword", lambda i:
                        (i, dict(name_zh=f"刀{i}", type="短刀"), "kiwame"))
    monkeypatch.setattr(training.scheduler, "managed_teams", lambda *args: set())
    monkeypatch.setattr(training.loan, "_PENDING", tmp_path / "loan.json")
    monkeypatch.setattr(delegation, "current_event", lambda: None)
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": {}})
    return data


def test_pick_by_instance_and_no_silent_fallback(state):
    state["swords"]["8"]["sword_id"] = 7
    copies = [r for r in training.targets() if r["label"] == "刀7·极"]
    assert {r["id"] for r in copies} == {"7", "8"}
    assert "8" in training.recommend(["8"], set())[0]["training_party"]["after"]
    for ids in [["7", "8"], ["7", "7"], ["1"], ["5", "6", "7", "9"], ["500"]]:
        plan, summary = delegation.build(dict(goals=["training"], trainIds=ids))
        assert not summary["ready"] and summary["warnings"]
        assert summary["trainingIssue"] in summary["warnings"]
        assert "sortie" not in [n["type"] for n in plan["nodes"]]


def test_same_team_map_selection_reservations_and_manual_override(state):
    original = deepcopy(state)
    opts = dict(goals=["training"], trainIds=["5", "6"], loops=3)
    plan, summary = delegation.build(opts)
    params = plan["nodes"][-2]["params"]
    assert params["team_no"] == 3 and (params["chapter"], params["map_no"]) == (5, 4)
    assert params["runs"] == 3 and not params["rotate_captain"]
    assert params["training_party"]["before"] == params["training_party"]["after"]
    assert state == original
    assert training.recommend(["5", "6", "7"], set())[0]["chapter"] == 3
    with pytest.raises(ValueError, match="占用"):
        training.recommend(["5"], {3})
    state["formation"]["teams"]["2"] = dict(home=True, slots={"1": "7"})
    with pytest.raises(ValueError, match="不同部队"):
        training.recommend(["5", "7"], set())
    state["formation"]["teams"]["3"]["slots"]["5"] = "9"
    with pytest.raises(ValueError):
        delegation.verified(dict(choices=opts, signature=summary["signature"], limits=summary["limits"]))
    assert "training_party" not in delegation.build(dict(goals=["training"]))[0]["nodes"][-2]["params"]


def test_reserve_recommended_team_for_expedition_and_unchanged_on_clear(state, monkeypatch):
    schedule = {"common_plan": [{"team_no": i, "enabled": True, "map_code": "x"} for i in (2, 3, 4)]}
    monkeypatch.setattr(training.scheduler, "load_config", lambda: schedule)
    monkeypatch.setattr(training.scheduler, "find_map", lambda _: {"name": "测试", "era": 1, "slot": 1})
    opts = dict(goals=["training", "expedition"], team=2, trainIds=["5"])
    for selected, routes in [(["5"], [2, 4]), ([], [3, 4])]:
        plan, _ = delegation.build(dict(opts, trainIds=selected))
        expedition = next(n for n in plan["nodes"] if n["type"] == "expedition")
        found = server._daily_plan_inputs({"expedition": expedition["params"]})[4]
        assert [route["team_no"] for route in found] == routes
    assert all(item["enabled"] for item in schedule["common_plan"])


def test_avoid_managed_away_or_injured(state, monkeypatch):
    monkeypatch.setattr(training.scheduler, "managed_teams", lambda: {3})
    with pytest.raises(ValueError):
        training.recommend(["5"], set())
    monkeypatch.setattr(training.scheduler, "managed_teams", lambda: set())
    state["formation"]["teams"]["3"]["home"] = False
    with pytest.raises(ValueError):
        training.recommend(["5"], set())
    state["swords"]["5"].update(hp=3)
    with pytest.raises(ValueError, match="重伤"):
        training.recommend(["5"], set())


@pytest.mark.parametrize("change", ["normal", "player", "before", "injured", "occupied", "mismatch"])
@pytest.mark.parametrize("guard", [False, True])
def test_dispatch_and_recovery(state, change, monkeypatch, guard):
    # 同练度时固定从末位借出，单测借还路径。
    for sid in ("5", "6"):
        state["swords"][sid]["level"] = 99
    loan = training.loan
    if guard:
        state["swords"]["8"].update(protect=1, level=99)
        choices = dict(goals=["training"], trainIds=["7"], trainChapter=1,
                       trainGuards=dict(team=3, pair=False, slots={"2": "8"}))
        _, preview = delegation.build(choices)
        plan = delegation.verified(dict(choices=choices, signature=preview["signature"], limits=preview["limits"]))
        params = plan["nodes"][-2]["params"]
    else:
        params, _ = training.recommend(["7"], set())
    slots = {k: dict(serial_id=v) for k, v in state["formation"]["teams"]["3"]["slots"].items()}
    body = {"sword": state["swords"], "party": {"3": dict(status="1", slot=slots)}}
    entries = [dict(serial_id=str(n), observation_id=f"youzu:{n}", form_status="kiwame",
                    name_zh=f"刀{n}", sword_catalog_id=n) for n in range(1, 11)]
    if change == "before":
        slots["1"]["serial_id"] = "9"
    if change == "injured":
        state["swords"]["7"]["hp"] = 3
    if change == "occupied":
        body["party"]["2"] = dict(status="1", slot={k: dict(serial_id="7" if k == "1" else None)
                                                     for k in "123456"})
    if change == "mismatch":
        entries[6]["sword_catalog_id"] = 100
    calls = []

    def fresh(*args):
        yield from ()
        return body

    def apply(agent, record, **kwargs):
        calls.append("swap")
        for slot, row in record["slots"].items():
            slots[slot]["serial_id"] = row["observation_id"].split(":")[1]
        yield from ()
        return True

    def dispatch(agent, path, settings):
        assert slots["6"]["serial_id"] == "7"
        assert slots["2"]["serial_id"] == ("8" if guard else "2")
        calls.append("battle")
        if change == "player":
            slots["6"]["serial_id"] = "9"
        yield from ()

    monkeypatch.setattr(training.sword_archive, "get_sword_archive", lambda: dict(entries=entries))
    monkeypatch.setattr(training, "fresh_body_stream", fresh)
    monkeypatch.setattr(loan, "fresh_body_stream", fresh)
    monkeypatch.setattr(loan, "_verify", lambda a, t, expected: loan._lineup(body, t) == expected)
    monkeypatch.setattr(loan.custom_formations, "apply_formation_preset_stream", apply)
    monkeypatch.setattr(server, "_run_sortie", dispatch)
    agent = SimpleNamespace(navigate_to_stream=lambda _: iter(()), current_location="本丸")
    job = server._build_sortie(agent, None, params)
    if change in ("normal", "player"):
        list(job)
        assert calls == (["swap", "battle", "swap"] if change == "normal" else ["swap", "battle"])
        assert slots["6"]["serial_id"] == ("6" if change == "normal" else "9")
        assert slots["2"]["serial_id"] == ("8" if guard and change == "player" else "2")
        assert not loan._pending()
    else:
        with pytest.raises(FlowAborted):
            list(job)
        assert not calls


def test_guard_unlocked_after_approval_aborts_before_changes(state, monkeypatch):
    state["swords"]["8"].update(protect=1, level=99)
    params, _ = training.recommend(["7"], set(), pinned_chapter=1,
                                   guard_pins=dict(team=3, pair=False, slots={"2": "8"}))
    state["swords"]["8"]["protect"] = 0
    slots = {k: dict(serial_id=v) for k, v in state["formation"]["teams"]["3"]["slots"].items()}

    def fresh(*args):
        yield from ()
        return dict(sword=state["swords"], party={"3": dict(status="1", slot=slots)})

    monkeypatch.setattr(training, "fresh_body_stream", fresh)
    with pytest.raises(FlowAborted, match="未确认锁定"):
        list(training.run(SimpleNamespace(), "", params, lambda *_: pytest.fail("不应出阵")))
    assert not training.loan._pending()


def test_release_only_when_needed_and_approved_for_exact_batch(state, monkeypatch):
    teams = state["formation"]["teams"]
    for n in "1245":
        teams[n] = dict(home=True, slots=dict.fromkeys("123456"))
    stock = []
    for sid, row in state["swords"].items():
        for i in range(1, 4):
            item = None
            if (int(sid) <= 6 and i <= 2 and (sid, i) != ("5", 2)) or (sid == "7" and i == 1):
                item = sid + str(i)
                stock.append(dict(serial_id=item, equip_id="30", soldier=6))
            row[f"equip_serial_id{i}"] = item
    monkeypatch.setattr(training.lineup_equipment, "archived_equipment", lambda _: stock)
    opts = dict(goals=["training"], trainIds=["5"])
    plan, preview = delegation.build(opts)
    impact = preview["releaseOption"]
    assert impact["swords"] == impact["count"] == 1
    assert plan["nodes"][-2]["params"]["training_party"]["release"] is None
    opts["releaseBench"] = impact["key"]
    def approved():
        return delegation.build(opts)[0]["nodes"][-2]["params"]["training_party"]["release"]
    assert approved() == impact["key"]
    swords = state["swords"]
    swords["8"]["equip_serial_id1"], swords["7"]["equip_serial_id1"] = "71", None
    assert approved() is None
    assert delegation.build(dict(opts, trainIds=["8"]))[1]["releaseOption"] is None
    stock.append(dict(serial_id="100", equip_id="12", soldier=8))
    assert delegation.build(opts)[1]["releaseOption"] is None
    stock.pop()
    teams.pop("5")
    assert delegation.build(opts)[1]["releaseOption"] is None


@pytest.mark.parametrize("case", ["normal", "leave", "changed", "ambiguous", "wilt", "shortage", "already"])
def test_two_member_training_and_restore(state, monkeypatch, case):
    loan = training.loan
    monkeypatch.setattr(training.sword_db, "find_game_sword", lambda n: (
        n, dict(name_zh=f"刀{n}", type="短刀", slots=1), "normal" if n == 7 else "kiwame"))
    swords = state["swords"]
    swords["7"]["level"] = 12
    gear = []
    for sid, row in swords.items():
        for i in (1, 2, 3):
            item = sid + str(i) if sid == "2" and i <= 2 else None
            row[f"equip_serial_id{i}"] = item
            if item:
                gear.append(dict(serial_id=item, equip_id=30, soldier=6))
    gear.append(dict(serial_id="99", equip_id=12, soldier=8))
    monkeypatch.setattr(training.lineup_equipment, "archived_equipment", lambda _: gear)
    if case == "already":
        state["formation"]["teams"]["3"]["slots"] = dict(zip("123456", ["7", "2", None, None, None, None]))
    original = state["formation"]["teams"]["3"]["slots"]
    params, notes = training.recommend(["7"], set(), mode="pair")
    assert params["map_no"] == 4 and params["chapter"] == 1
    assert params["training_party"]["after"] == ["7", "2", None, None, None, None]
    assert params["retreat_before_boss"] and not params["rotate_captain"] and not params["auto_march"]
    assert "争誉" in notes[0]
    if case == "wilt":
        swords["2"]["fatigue"] = 49
    if case == "shortage":
        gear.pop()
    slots = {k: dict(serial_id=v) for k, v in original.items()}
    body = dict(sword=swords, party={"3": dict(status="1", slot=slots)},
                equip={r["serial_id"]: r for r in gear})
    entries = [dict(serial_id=str(n), observation_id=f"youzu:{n}",
                    form_status="normal" if n == 7 else "kiwame", name_zh=f"刀{n}", sword_catalog_id=n)
               for n in range(1, 11)]
    calls = []

    def fresh(*args):
        yield from ()
        return body

    def clear(team):
        assert loan._pending() and team == 3
        calls.append("clear")
        for row in slots.values():
            row["serial_id"] = None
        yield from ()
        return True

    def apply(agent, record, **kwargs):
        calls.append(len(record["slots"]))
        for k, row in record["slots"].items():
            slots[k]["serial_id"] = row["observation_id"].split(":")[1]
        yield from ()
        return True

    def dispatch(agent, path, settings):
        assert agent._training_pair == ["7", "2"]
        assert list(loan._lineup(body, 3).values()) == params["training_party"]["after"]
        calls.append("battle")
        if case == "leave":
            slots["2"]["serial_id"] = None
        if case == "changed":
            slots["3"]["serial_id"] = "8"
        yield from ()

    monkeypatch.setattr(training.sword_archive, "get_sword_archive", lambda: dict(entries=entries))
    monkeypatch.setattr(training, "fresh_body_stream", fresh)
    monkeypatch.setattr(loan, "fresh_body_stream", fresh)
    monkeypatch.setattr(loan, "available_events", lambda _: [])
    monkeypatch.setattr("touken.selection_identity.identity_unique", lambda *_: case != "ambiguous")
    monkeypatch.setattr("touken.player_control.held", lambda: False)
    monkeypatch.setattr(loan, "_verify", lambda a, t, expected: loan._lineup(body, t) == expected)
    monkeypatch.setattr(loan.custom_formations, "apply_formation_preset_stream", apply)
    monkeypatch.setattr(training.lineup_equipment, "prepare", lambda *_a, **_k: iter(()))
    agent = SimpleNamespace(device=None, navigate_to_stream=lambda _: iter(()), current_location="本丸",
                            _prepare_sakura_team=clear)
    stream = training.run(agent, "", params, dispatch)
    if case in ("wilt", "shortage", "ambiguous"):
        with pytest.raises(FlowAborted):
            list(stream)
        assert not calls
        return
    list(stream)
    assert not loan._pending() and agent._training_pair is None
    if case == "already":
        assert calls == ["battle"]
    elif case in ("leave", "changed"):
        assert calls == ["clear", 2, "battle"]
    else:
        assert calls == ["clear", 2, "battle", 5]
        assert loan._lineup(body, 3) == original


def test_run_relays_verdict_from_execute_lineup(state, monkeypatch):
    # wrapper 接力：training_plan.run 把 execute_lineup 的返回值原样上交。
    # （生产 execute_lineup 目前不透传内层 dispatch 的 Verdict——
    #   那个中间层不在本批范围，见批次汇报；这里验证本层接力语义。）
    from touken.flows.report_judge import Verdict
    loan = training.loan
    params, _ = training.recommend(["7"], set())
    slots = {k: dict(serial_id=v) for k, v in state["formation"]["teams"]["3"]["slots"].items()}
    body = {"sword": state["swords"], "party": {"3": dict(status="1", slot=slots)}}
    entries = [dict(serial_id=str(n), observation_id=f"youzu:{n}", form_status="kiwame",
                    name_zh=f"刀{n}", sword_catalog_id=n) for n in range(1, 11)]
    expected = Verdict(True, "✓ 接力成功")

    def fresh(*args):
        yield from ()
        return body

    def execute_lineup(a, p, call, script, settings, path):
        yield "lineup"
        return expected

    monkeypatch.setattr(training.sword_archive, "get_sword_archive",
                        lambda: dict(entries=entries))
    monkeypatch.setattr(training, "fresh_body_stream", fresh)
    monkeypatch.setattr(loan, "fresh_body_stream", fresh)
    monkeypatch.setattr(loan, "execute_lineup", execute_lineup)
    agent = SimpleNamespace(navigate_to_stream=lambda _: iter(()),
                            current_location="本丸")
    gen = server._build_sortie(agent, None, params)
    messages = []
    while True:
        try:
            messages.append(next(gen))
        except StopIteration as stop:
            value = stop.value
            break
    assert "lineup" in messages
    assert value is expected


def test_pin_map_and_team_independently_and_verify_exact_plan(state):
    choices = dict(goals=["training"], trainIds=["5"], trainChapter=1)
    _, preview = delegation.build(choices)
    assert preview["ready"] and 1 in preview["trainingMaps"]
    assert "1-4 · 部队3" in preview["review"][0]["lines"][0]
    assert preview["advice"]["training"] == []
    request = dict(choices=choices, signature=preview["signature"], limits=preview["limits"])
    assert delegation.verified(request)["nodes"][-2]["params"]["chapter"] == 1
    choices["trainTeam"] = 2
    with pytest.raises(ValueError):
        delegation.verified(request)
    _, conflict = delegation.build(choices)
    assert not conflict["ready"] and "不能跨队" in conflict["warnings"][0]
    choices.update(trainTeam=3, trainChapter=None)
    automatic = training.recommend(["5"], set())[0]
    assert delegation.build(choices)[0]["nodes"][-2]["params"]["chapter"] == automatic["chapter"]
    for bad in [True, "1", 6]:
        for key in ("trainTeam", "trainChapter"):
            assert not delegation.build({**choices, key: bad})[1]["ready"]


def test_pin_cannot_force_unfit_map_or_reserved_team(state):
    state["swords"]["5"]["level"] = 1
    with pytest.raises(ValueError, match="指定条件"):
        training.recommend(["5"], set(), pinned_chapter=5)
    with pytest.raises(ValueError, match="占用"):
        training.recommend(["7"], {3}, pinned_team=3)


def test_guard_menu_and_individual_pins(state):
    swords = state["swords"]
    for sid in ("7", "8", "9", "10"):
        swords[sid].update(protect=1, level=99)
    del swords["7"]["status"]  # 同步刀帐没有开工时的状态字段
    swords["8"]["protect"] = 0
    swords["9"]["hp"] = 1
    opts = dict(goals=["training"], trainIds=["5"], trainChapter=1)
    _, preview = delegation.build(opts)
    rows = preview["guardMenu"]["rows"]
    assert [r["slot"] for r in rows] == [1, 2, 3, 4, 6]
    assert {m["id"] for m in rows[1]["candidates"]} == {"7", "10"}
    opts["trainGuards"] = dict(team=3, pair=False, slots={"2": "7", "3": "10"})
    _, report = delegation.build(opts)
    assert report["ready"] and not report["guardMenu"]["rows"][0]["candidates"]
    request = dict(choices=opts, signature=report["signature"], limits=report["limits"])
    params = delegation.verified(request)["nodes"][-2]["params"]
    assert params["training_party"]["after"] == ["1", "7", "10", "4", "5", "6"]
    assert params["chapter"] == 1
    assert "2位刀7" in str(report["review"])
    assert not delegation.build(dict(opts, trainTeam=4))[1]["ready"]
    state["formation"]["teams"]["2"] = dict(home=True, slots={"1": "7"})
    with pytest.raises(ValueError):
        delegation.verified(request)
    assert not delegation.build(opts)[1]["ready"]
    del opts["trainGuards"]["slots"]["2"]
    assert delegation.build(opts)[0]["nodes"][-2]["params"]["training_party"]["after"][1:3] == ["2", "10"]


@pytest.mark.parametrize("slots", [{"5": "7"}, {"2": "5"}, {"1": "7", "2": "7"},
                                  {"2": "3"}, {"2": "9"}, {"7": "7"}, {}, {"1": True}])
def test_invalid_guard_does_not_fall_back(state, slots):
    state["swords"]["7"].update(protect=1, level=99)
    opts = dict(goals=["training"], trainIds=["5"], trainGuards=dict(team=3, pair=False, slots=slots))
    plan, preview = delegation.build(opts)
    assert not preview["ready"]
    assert not any(n["type"] == "sortie" for n in plan["nodes"])


def test_pair_guard_switch_only_uses_confirmed_escort(state, monkeypatch):
    monkeypatch.setattr(training.sword_db, "find_game_sword", lambda n: (
        n, dict(name_zh=f"刀{n}", type="短刀", slots=1), "normal" if n == 7 else "kiwame"))
    state["swords"]["7"]["level"] = 12
    gear = [dict(serial_id="99", equip_id=12, soldier=8)]
    for row in state["swords"].values():
        row.update(equip_serial_id1=None, equip_serial_id2=None, equip_serial_id3=None)
    for sid in ("2", "3"):
        for i in (1, 2):
            item = sid + str(i)
            state["swords"][sid][f"equip_serial_id{i}"] = item
            gear.append(dict(serial_id=item, equip_id=30, soldier=6))
    monkeypatch.setattr(training.lineup_equipment, "archived_equipment", lambda _: gear)
    opts = dict(goals=["training"], trainIds=["7"])
    assert not delegation.build(opts)[1]["guardMenu"]["pair"]
    opts["trainMode"] = "pair"
    menu = delegation.build(opts)[1]["guardMenu"]
    assert menu["pair"] and menu["rows"][0]["current"]["id"] == "2"
    assert [m["id"] for m in menu["rows"][0]["candidates"]] == ["3"]
    opts["trainGuards"] = dict(team=3, pair=True, slots={"2": "3"})
    params = delegation.build(opts)[0]["nodes"][-2]["params"]
    assert params["training_party"]["after"][:2] == ["7", "3"]
    state["swords"]["3"]["fatigue"] = 49
    assert not delegation.build(opts)[1]["ready"]


def test_full_party_keeps_growing_guards_and_honors_route(state, monkeypatch):
    saved = {"sortie": {"retreat_before_boss": True}}
    monkeypatch.setattr(server, "_load_panel_settings", lambda: {"params": saved})
    opts = dict(goals=["training"], trainIds=["7"])
    plan, report = delegation.build(opts)
    params = plan["nodes"][-2]["params"]
    assert params["retreat_before_boss"]
    assert params["training_party"]["after"] == ["1", "2", "3", "7", "5", "6"]
    assert "3 振未满级" in str(report["review"]) and "王点前撤退" in str(report["review"])
    opts.update(trainRetreat=False, trainChapter=2)
    _, preview = delegation.build(opts)
    approved = delegation.verified(dict(choices=opts, signature=preview["signature"], limits=preview["limits"]))
    assert not approved["nodes"][-2]["params"]["retreat_before_boss"]
    assert "允许进王" in str(preview["review"])
    assert saved["sortie"]["retreat_before_boss"] is True


def test_party_mode_never_silently_switches(state):
    opts = dict(goals=["training"], trainIds=["7"], trainMode="pair")
    assert not delegation.build(opts)[1]["ready"]
    assert not delegation.build(dict(opts, trainIds=["5", "6"]))[1]["ready"]
    assert not delegation.build(dict(opts, trainMode="other"))[1]["ready"]
    state["formation"]["teams"]["3"]["slots"]["6"] = None
    assert not delegation.build(dict(opts, trainMode="full"))[1]["ready"]


def test_loot_priority_within_eligible_maps(state, monkeypatch):
    def priority(state, maps, retreat):
        return {m["chapter"]: ({1: 2, 4: 1}.get(m["chapter"], 0), "参考") for m in maps}
    monkeypatch.setattr(training.training_drops, "compare", priority)
    assert training.recommend(["5"], set())[0]["chapter"] == 1
    assert training.recommend(["5"], set(), pinned_chapter=5)[0]["chapter"] == 5
