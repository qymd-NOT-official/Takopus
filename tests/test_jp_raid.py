from unittest.mock import Mock

import pytest
from PIL import Image

from touken import jp_raid as raid


@pytest.mark.parametrize("params", [
    {"rounds": 0}, {"rounds": 7}, {"rounds": True},
    {"difficulty": 5}, {"team_no": "0"},
])
def test_invalid_settings_before_browser(params):
    with pytest.raises(ValueError):
        next(raid.run_script(params=params))


def test_multipliers_must_all_be_unchecked(monkeypatch):
    frame = Image.new("RGB", (1508, 1003), "white")
    monkeypatch.setattr(raid, "_has_pass", lambda *_: True)
    text = {115: "出陣", 235: "通行手形を消費して出陣してもよろしいですか？",
            763: "決定", 329: "二十倍枡", 471: "十倍枡", 614: "三倍枡"}
    monkeypatch.setattr(raid, "_read", lambda _, box: text[box[1]])
    assert raid._prompt(frame)
    for y in (398, 540, 683):
        checked = frame.copy()
        checked.putpixel((330, y), (212, 0, 0))
        assert not raid._prompt(checked)


def test_no_pass_no_team_click(monkeypatch):
    device = Mock()
    monkeypatch.setattr(raid, "_winter", lambda _: True)
    monkeypatch.setattr(raid, "_has_pass", lambda *_: False)
    with pytest.raises(raid.SallyStop, match="手形"):
        raid.JpRaid(device).open_team(1)
    device.click.assert_not_called()


@pytest.mark.parametrize("allow,warning,clicks", [
    (False, True, 0), (True, False, 0), (True, True, 1),
])
def test_only_acknowledge_explicit_empty_warning_once(monkeypatch, allow, warning, clicks):
    nav = Mock()
    nav.device.screenshot.return_value.size = (1508, 1003)
    nav.classify.return_value = "dialog"
    runner = raid.RaidDeparture(nav, Mock(), 2, allow)
    monkeypatch.setattr(raid.time, "sleep", lambda _: None)
    monkeypatch.setattr(raid, "_guide", lambda _: False)
    monkeypatch.setattr(raid, "_read", lambda *_: "")
    monkeypatch.setattr(raid, "_empty_warning", lambda _: warning)
    with pytest.raises(raid.SallyStop):
        list(runner._raid_watch_round_stream(True))
    assert nav.device.click.call_count == clicks


@pytest.mark.parametrize("title,completed", [
    ("難易度・易クリア！", True), ("難易度・超難クリア！", False), ("", False),
])
def test_completion_needs_selected_clear_and_return(monkeypatch, title, completed):
    nav = Mock()
    runner = raid.RaidDeparture(nav, Mock(), 2)
    runner.difficulty = 1
    result, event = Mock(size=(1508, 1003)), Mock(size=(1508, 1003))
    nav.device.screenshot.side_effect = [result, event]
    monkeypatch.setattr(raid.time, "sleep", lambda _: None)
    monkeypatch.setattr(raid, "_guide", lambda _: False)
    monkeypatch.setattr(raid, "_winter", lambda image: image is event)
    monkeypatch.setattr(raid, "_read", lambda image, box: (
        {146: "自動行軍中", 305: title}.get(box[1], "") if image is result else ""))
    stream = runner._raid_watch_round_stream(True)
    if completed:
        with pytest.raises(StopIteration) as stop:
            next(stream)
        assert stop.value.value == (True, 0)
    else:
        with pytest.raises(raid.SallyStop, match="未确认通关"):
            next(stream)
    nav.device.click.assert_not_called()


def test_shared_loop_one_confirmation_and_receipt(monkeypatch):
    nav = Mock(_last_departure_at=None)
    nav.device.screenshot.return_value = Image.new("RGB", (1508, 1003))
    runner = raid.RaidDeparture(nav, Mock(), 2)
    monkeypatch.setattr(raid, "_has_pass", lambda *_: True)
    monkeypatch.setattr(runner, "_read_shells_total", Mock(side_effect=[0, 240]))
    monkeypatch.setattr(runner, "_pick_team", Mock())
    monkeypatch.setattr(runner, "_combined_injury_status", Mock(return_value=(None, None)))
    monkeypatch.setattr(runner, "_click_depart", Mock(return_value=True))

    def watch(delegated):
        assert delegated
        yield "行军"
        return True, 0

    monkeypatch.setattr(runner, "_raid_watch_round_stream", watch)
    list(runner.raid_stream(team_no=2, use_triple=False, difficulty_no=1))
    runner._pick_team.assert_called_once_with(2)
    nav.device.click.assert_called_once()
    nav.record_event.assert_called_once_with(
        "raid.round_completed", difficulty=1, sequence=1, battle_taps=0,
        triple=False, shells=240, shells_total=240)
