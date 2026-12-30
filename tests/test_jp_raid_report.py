from unittest.mock import Mock

import pytest

from touken import jp_raid, jp_raid_report


def panel(exp, level=8, mood=49):
    return {"party": {"2": {"slot": {"1": {"serial_id": 10}, "2": {"serial_id": 11}}, "status": 1}},
            "sword": {"10": {"sword_id": 57, "level": level, "exp": exp, "fatigue": mood,
                             "equip_serial_id1": 12, "equip_serial_id2": None},
                      "11": {"sword_id": 57, "level": 99, "exp": exp + 2000000}},
            "equip": {"12": {"equip_id": 15}}}


def test_same_sword_different_copies_virtual_damage_and_newcomer():
    after = panel(8640, 10, 40)
    after["sword"]["12"] = {"sword_id": 43}
    after["sword"]["10"]["equip_serial_id1"] = None
    result = jp_raid_report.training(panel(5040), after, 2)
    assert result["status"] == "confirmed" and result["effective"] == 3600
    a, b = result["members"]
    assert a["gain"] == b["gain"] == 3600
    assert a["gear"] == [15, 0, None]
    assert a["fatigue_delta"] == -9 and b["fatigue_delta"] is None
    assert b["effective"] == 0
    assert "serial_id" not in a and "troops_lost" not in a
    assert result["newly_seen"][0]["sword_id"] == 43
    assert "升至10级" in jp_raid_report.describe(result)


@pytest.mark.parametrize("issue", ["swapped", "replaced", "stale", "missing", "away"])
def test_no_guessing(issue):
    after = panel(8640)
    team = after["party"]["2"]
    if issue == "swapped":
        team["slot"]["1"], team["slot"]["2"] = team["slot"]["2"], team["slot"]["1"]
    elif issue == "replaced":
        after["sword"]["11"]["sword_id"] = 49
    elif issue == "stale":
        after["sword"]["10"]["exp"] = 1
    elif issue == "missing":
        after = None
    else:
        team["status"] = 3
    data = jp_raid_report.training(panel(5040), after, 2)
    assert "effective" not in data and "gain" not in data["members"][0]


def test_two_rounds_include_last_return_and_reset_first_get():
    nav = Mock()
    runner = jp_raid.RaidDeparture(nav, Mock(), 2)
    nav._await_party_data.side_effect = [(12, panel(8640)), (22, panel(12240))]
    for i in (1, 2):
        runner.expected_payload = panel(5040 + (i - 1) * 3600)
        runner._match_departure_button({})
        runner.return_after = i * 10
        if i == 1:
            runner.device.raid_first_get.append("明石国行")
        runner.record_event("raid.round_completed", sequence=i, difficulty=1, shells=240)
    one, two = [c.kwargs for c in nav.record_event.call_args_list]
    assert one["first_get"] == ["明石国行"] and two["first_get"] == []
    assert one["training"]["effective"] == two["training"]["effective"] == 3600
    assert two["team_no"] == 2 and two["elapsed"] >= 0
    assert nav._await_party_data.call_args.kwargs == {"after": 20}


def test_interrupted_is_not_a_clear():
    nav = Mock()
    runner = jp_raid.RaidDeparture(nav, Mock(), 2)
    runner.expected_payload = panel(5040)
    runner._match_departure_button({})
    runner.raid_stream = Mock(side_effect=jp_raid.SallyStop("未确认通关"))
    with pytest.raises(jp_raid.SallyStop):
        list(runner.run(1, 2))
    event, = nav.record_event.call_args_list
    assert event.args == ("raid.round_interrupted",)
    assert event.kwargs["reason"] == "未确认通关"
    assert "effective" not in event.kwargs["training"]
    nav._await_party_data.assert_not_called()


def test_story_frames_are_observations_not_first_get(monkeypatch):
    nav = Mock()
    runner = jp_raid.RaidDeparture(nav, Mock(), 2)
    runner.difficulty = 1
    result, story, event = [Mock(size=(1508, 1003)) for _ in range(3)]
    nav.device.screenshot.side_effect = [result, story, story, event]
    nav.classify.side_effect = ["story", "story", "event"]
    monkeypatch.setattr(jp_raid.time, "sleep", lambda _: None)
    monkeypatch.setattr(jp_raid, "_guide", lambda _: False)
    monkeypatch.setattr(jp_raid, "_winter", lambda image: image is event)
    monkeypatch.setattr(jp_raid, "_read", lambda image, box: (
        {146: "自動行軍中", 305: "難易度・易クリア！"}.get(box[1], "") if image is result else ""))
    monkeypatch.setattr(jp_raid.jp_ocr, "read_tokens", lambda _: [("大太刀 祢々切丸", .99)])
    list(runner._raid_watch_round_stream(True))
    assert runner.story_names == ["祢祢切丸"] and not runner.device.raid_first_get
    assert nav._tap_story.call_count == 2
    nav.device.screenshot.side_effect = None
    runner._match_departure_button({})
    assert not runner.story_names


def test_late_or_missing_data_does_not_lose_clear():
    nav = Mock()
    runner = jp_raid.RaidDeparture(nav, Mock(), 2)
    runner.expected_payload = panel(5040)
    nav._await_party_data.side_effect = [(10, panel(8640)), TimeoutError()]
    for i in (1, 2):
        runner._match_departure_button({})
        runner.return_after = 10
        runner.record_event("raid.round_completed", sequence=i, shells=240)
        data = nav.record_event.call_args.kwargs
        assert data["shells"] == 240 and data["elapsed"] >= 0
        assert data["training"]["status"] == "missing_return"
        assert len(data["training"]["members"]) == 2
        assert "effective" not in data["training"]
