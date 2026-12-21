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
    host._practice_adviser = lambda: lambda members: "可考虑部队4"
    messages = run(host, dry_run=True)
    assert sum("可考虑部队4" in line for line in messages) == 1
    assert any("满级六极短" in line for line in messages)
    assert not host.fight_calls
