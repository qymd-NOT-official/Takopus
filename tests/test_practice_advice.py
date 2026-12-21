from touken import practice_advice as advice
from touken.practice_advice import Team, recommend
from test_practice_split import PracticeHost, _member, _opponent, run, run_verdict


def enemies(kind="打刀", level=50, n=6, extreme=True):
    return [dict(_member(type=kind, level=level), extreme=extreme) for _ in range(n)]


def test_matchup_is_about_actual_members_not_previous_role():
    teams = [Team(2, (99,)*6, ("太刀", "打刀", "短刀", "", "", ""), 0),
             Team(3, (91,)*6, ("太刀",)*6, 0),
             Team(4, (94,)*6, ("短刀",)*6, 0)]
    assert "部队3" in recommend(teams, enemies("短刀"))
    assert "部队4" in recommend(teams, enemies("太刀"))
    assert "部队4" in recommend(teams, enemies("太刀", n=3)+enemies("短刀", n=3))
    assert "避开" in recommend(teams, enemies("短刀", level=99))
    assert "未确认" in recommend(teams, [_member()])


def test_guard_and_learner_do_not_challenge_full_team():
    pair = Team(4, (22, 99), ("", "短刀"), 0)
    assert "顺带练级" in recommend([pair], enemies(extreme=False, n=1))
    assert "暂无" in recommend([pair], enemies(extreme=False))
    assert "暂无" in recommend([Team(3, (99,)*6, ("短刀",)*6, 1)], enemies())


def test_preview_checks_members_slots_and_injuries(monkeypatch):
    monkeypatch.setattr(advice.sword_db, "find_game_sword",
                        lambda _: ("known", {"type": "太刀"}, "kiwame"))
    slots = dict.fromkeys("123456")
    slots["1"] = 1
    party = dict(home=True, slots=slots)
    row = dict(hp=44, hp_max=100, level=99, equip_serial_id1=1,
               equip_serial_id2=2, equip_serial_id3=None)
    state = dict(formation=dict(teams={"2": party}), swords={"1": row})
    monkeypatch.setattr(advice.game_sword_archive, "read_archive", lambda _: state)
    assert "空 1 格" in advice.preview(2)
    row["equip_serial_id3"] = 3
    assert "1极太" in advice.preview(2) and "刀装已满" in advice.preview(2)
    row["hp"] = 1
    assert "重伤" in advice.preview(2)
    party["home"] = False
    assert "未确认在本丸" in advice.preview(2)


def test_commission_rechecks_full_short_team_and_does_not_force_battle():
    hard = _opponent(enemies("短刀", level=99))
    easy = _opponent(enemies(extreme=False))
    host = PracticeHost({0: hard, 1: [easy, hard]})
    result = run_verdict(host, dry_run=False, confirmed_wins=0)
    assert result.ok and result.status.startswith("⚠") and "还差 3" in result.status
    assert not host.fight_calls and host.inspects == [0, 1, 1]
    manual = PracticeHost({0: hard})
    run(manual, dry_run=False, team_no=4)
    assert manual.fight_calls[0][0]["team_no"] == 4


def test_same_period_stamps_and_records_never_stack():
    host = PracticeHost({1: _opponent(enemies()), 2: _opponent(enemies())}, existing={0: "win"})
    run(host, dry_run=False, max_wins=2, confirmed_wins=1)
    assert len(host.fight_calls) == 1


def test_dry_run_shows_suggestion_without_fighting():
    host = PracticeHost({0: _opponent(enemies()), 1: _opponent(enemies("短刀", 99))})
    host._practice_adviser = lambda team: lambda members: advice.Match(4, "可考虑部队4")
    messages = run(host, dry_run=True)
    assert sum("可考虑部队4" in line for line in messages) == 1
    assert any("满级六极短" in line for line in messages)
    assert not host.fight_calls


def test_five_high_short_swords_never_enter_candidate_list():
    party = Team(2, (53, 94, 95, 87, 52, 52), ("脇差", "太刀", "太刀", "打刀", "太刀", "短刀"), 0)
    hard = _opponent(enemies("脇差", 54, 1) + [
        enemies("短刀", lv, 1)[0] for lv in (91, 88, 93, 90, 99)])
    soft = _opponent(enemies("短刀", 4, 1, False))
    for preview in (True, False):
        host = PracticeHost({0: hard, 1: soft})
        host._practice_adviser = lambda number: lambda members: advice.match([party], members)
        messages = run(host, dry_run=preview, confirmed_wins=None if preview else 0)
        assert any("对手1" in m and "躲" in m and "暂无" in m for m in messages)
        order = next(m for m in messages if "推荐挑战顺序" in m)
        assert "对手1" not in order and "对手2" in order
        assert [i for _, i in host.fight_calls] == ([] if preview else [1])


def test_commission_reassesses_both_sides_and_rejects_another_teams_advice():
    team = Team(2, (60,)*6, ("短刀",)*6, 0)
    easy = _opponent(enemies("太刀", 50))
    for current, replacement in [
        (_opponent(enemies("太刀", 90)), team),
        (easy, Team(2, team.levels, team.types, 1)),
        (easy, Team(4, team.levels, team.types, 0)),
    ]:
        host = PracticeHost({0: [easy, current]})
        snapshots = iter([[team], [replacement]])

        def adviser(number):
            assert number == 2
            teams = next(snapshots)
            return lambda members: advice.match(teams, members)

        host._practice_adviser = adviser
        run(host, dry_run=False, confirmed_wins=0, team_no=2)
        assert host.inspects == [0, 0] and not host.fight_calls


def test_manual_script_does_not_consult_commission_adviser():
    host = PracticeHost({0: _opponent(enemies())})
    def unexpected(number):
        raise AssertionError("单跑不应调用委托选队")

    host._practice_adviser = unexpected
    run(host, dry_run=False, team_no=4)
    assert host.fight_calls[0][0]["team_no"] == 4


def test_live_formation_uses_current_login_and_partial_equipment(monkeypatch):
    from test_training_history import event
    monkeypatch.setattr(advice.sword_db, "find_game_sword",
                        lambda _: ("known", {"type": "短刀"}, "kiwame"))
    slots = {n: {"serial_id": 1 if n == "1" else None} for n in "123456"}
    rows = {"1": dict(serial_id=1, sword_id=1, level=90, hp=30, hp_max=30,
                      equip_serial_id1=1, equip_serial_id2=2)}
    events = [event("/party/list", 100, party={"1": dict(slot=slots, status=1)}, sword=rows)]
    assert advice.current_formation(events, 701) is None
    assert advice.read_team(advice.current_formation(events, 101), 1)[0].gaps == 0
    events.append(event("/equip/remove", 102, sword={"serial_id": 1, "equip_serial_id1": None}))
    assert advice.read_team(advice.current_formation(events, 103), 1)[0].gaps == 1
    events.append(event("/login/start", 104))
    assert advice.current_formation(events, 105) is None


def test_cn_commission_cannot_use_archive_or_another_ready_team(monkeypatch):
    from touken.flows.practice_cn import CnPracticeViewMixin

    host = PracticeHost({0: _opponent(enemies())})
    host.device = None
    host._practice_adviser = CnPracticeViewMixin._practice_adviser.__get__(host)
    ready = Team(4, (99,)*6, ("短刀",)*6, 0)
    monkeypatch.setattr(advice.game_sword_archive, "read_archive", lambda _: {"old": True})

    def read(state, number):
        if state and number == 4:
            return ready, ""
        return None, "未确认在本丸待命"

    monkeypatch.setattr(advice, "read_team", read)
    assert host._practice_adviser()(enemies()).team == 4
    assert host._practice_adviser(4)(enemies()).team is None
    monkeypatch.setattr(advice, "current_formation", lambda events, now: {"fresh": True})
    assert host._practice_adviser(4)(enemies()).team == 4
    run(host, dry_run=False, confirmed_wins=0, team_no=2)
    assert host.inspects == [0] and not host.fight_calls


def test_auto_reselects_per_opponent_and_does_not_change_saved_team():
    short = Team(4, (94,)*6, ("短刀",)*6, 0)
    tachi = Team(3, (91,)*6, ("太刀",)*6, 0)
    teams = [tachi, short]
    snapshots = iter([teams, [tachi], [short]])
    host = PracticeHost({0: _opponent(enemies("太刀")), 1: _opponent(enemies("短刀"))},
                        vcfg={"team_no": 2, "formation": "逆行阵"})

    def adviser(*, pool):
        assert pool == (3, 4)
        current = next(snapshots)
        return lambda members: advice.match(current, members)

    host._practice_adviser = adviser
    run(host, dry_run=False, max_wins=2, confirmed_wins=0, practice_pool=(3, 4))
    assert [cfg["team_no"] for cfg, _ in host.fight_calls] == [3, 4]
    assert all(cfg["practice_auto"] and cfg["formation"] == "逆行阵" for cfg, _ in host.fight_calls)
    assert host.vcfg == {"team_no": 2, "formation": "逆行阵"}


def test_auto_rejects_unavailable_teams_and_never_defaults_to_team_two():
    host = PracticeHost({0: _opponent(enemies())})
    host._practice_adviser = lambda **kw: lambda members: advice.Match(2, "队外")
    for pool in [(), (1,), (6,), (3, 4)]:
        run(host, dry_run=False, confirmed_wins=0, practice_pool=pool)
    assert not host.fight_calls


def test_auto_cannot_start_if_team_tab_unconfirmed(monkeypatch):
    from types import SimpleNamespace
    from touken.flows import practice_cn

    clicks = []
    monkeypatch.setattr(practice_cn, "begin_operation", lambda device: {})
    monkeypatch.setattr(practice_cn.time, "sleep", lambda seconds: None)
    host = practice_cn.CnPracticeViewMixin()
    host.device = SimpleNamespace(click=clicks.append, screenshot=lambda **kw: None,
                                  ocr=lambda *args: True)
    host._formation_name = str

    def select(team):
        assert team == 4
        yield "未确认"
        return False

    host._select_team_confirmed = select
    lines = list(host._fight_one(dict(team_no=4, practice_auto=True), 0))
    assert len(clicks) == 1 and "未开战" in lines[-1]


def test_matchup_identifies_equipped_shields_by_serial_not_soldier_count(monkeypatch):
    from test_training_history import event
    monkeypatch.setattr(advice.sword_db, "find_game_sword",
                        lambda _: ("known", {"type": "太刀"}, "kiwame"))
    slots = {n: {"serial_id": 1 if n == "1" else None} for n in "123456"}
    sword = dict(serial_id=1, sword_id=1, level=95, hp=40, hp_max=90,
                 equip_serial_id1=11, equip_serial_id2=12, equip_serial_id3=13)
    gear = {str(i): dict(serial_id=i, equip_id="15", soldier=i-3) for i in (11, 12, 13)}
    events = [event("/party/list", 100, party={"1": dict(slot=slots, status=1)},
                    sword={"1": sword}, equip=gear)]

    def count():
        return advice.read_team(advice.current_formation(events, 105), 1)[0].shield_tachi

    assert count() == 1
    gear["13"]["equip_id"] = "999"
    assert count() == 0
    gear["13"]["equip_id"] = "15"
    events.append(event("/equip/change", 102, sword=dict(serial_id=1, equip_serial_id3=14),
                        equip={"14": dict(serial_id=14, equip_id=30, soldier=10)}))
    assert count() == 0


def test_matchup_prefers_three_shields_and_respects_other_modes():
    short = Team(4, (94,)*6, ("短刀",)*6, 0)
    plain = Team(3, (99,)*6, ("太刀",)*6, 0)
    shields = Team(2, (90,)*6, ("太刀",)*6, 0, shield_tachi=6)
    teams = [plain, short, shields]
    assert advice.match(teams, enemies("短刀")).team == 2
    assert advice.match(teams, enemies("短刀")).formation == "横队阵"
    assert not advice.match([plain], enemies("短刀")).formation
    assert not advice.match(teams, enemies(extreme=False)).formation
    assert advice.match(teams, enemies("太刀")).formation == "逆行阵"
    assert not advice.match(teams, enemies("短刀", 99)).team
    for enabled in (True, False):
        host = PracticeHost({0: _opponent(enemies("短刀")), 1: _opponent(enemies("太刀"))},
                            vcfg={"formation": "方阵", "formation_mode": "auto"})
        host._practice_adviser = lambda **kw: lambda members: advice.match(teams, members)
        run(host, dry_run=False, max_wins=2, confirmed_wins=0, practice_pool=(2, 3, 4),
            practice_matchup=enabled)
        configs = [(cfg["team_no"], cfg["formation"], cfg["formation_mode"])
                   for cfg, _ in host.fight_calls]
        assert configs == ([(4, "逆行阵", "manual"), (2, "横队阵", "manual")] if enabled
                           else [(4, "方阵", "auto"), (2, "方阵", "auto")])
        assert host.vcfg["formation"] == "方阵"
