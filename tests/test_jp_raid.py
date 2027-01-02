from unittest.mock import ANY, Mock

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
    monkeypatch.setattr(raid, "_passes", lambda _: 0)
    with pytest.raises(raid.NoPasses):
        raid.JpRaid(device).open_team(1)
    device.click.assert_not_called()


@pytest.mark.parametrize('slot', range(1, 5))
def test_same_map_slot_even_when_label_changes(monkeypatch, slot):
    nav = raid.JpRaid(Mock())
    nav._wait = Mock()
    before = Image.new('RGB', (1508, 1003))
    selected = before.copy()
    x = 125 + 332 * (slot - 1)
    selected.paste('lime', (x+20, 537, x+260, 547))
    nav.device.screenshot.side_effect = [before, selected]
    monkeypatch.setattr(raid.time, 'sleep', lambda _: None)
    monkeypatch.setattr(raid, '_passes', lambda _: 1)
    nav.open_team(slot)
    assert [call.args[0].x for call in nav.device.click.call_args_list] == [x+152, 1360]
    nav.device.screenshot.side_effect = [before, before]
    nav.device.click.reset_mock()
    with pytest.raises(raid.SallyStop, match='没有核实'):
        nav.open_team(slot)
    assert nav.device.click.call_count == 1


def test_loop_needs_both_left_knob_and_off_label():
    frame = Image.new('RGB', (1508, 1003), 'white')
    switch = raid.jp_vision.load_template('jp-raid/loop-locked')
    frame.paste(switch, (724, 253))
    assert raid._loop_off(frame)
    frame.paste('white', (724, 253, 791, 333))
    assert raid._loop_off(frame)
    assert raid._loop_off(frame.resize((1138, 750)).resize(frame.size))
    for box in [(794, 276, 855, 330), (867, 282, 912, 322)]:
        partial = frame.copy()
        partial.paste('white', box)
        assert not raid._loop_off(partial)
    frame.paste(switch.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (724, 253))
    assert not raid._loop_off(frame)


def test_unknown_loop_never_requests_march(monkeypatch):
    nav = raid.JpRaid(Mock(), save_debug=Mock())
    nav.device.screenshot.return_value = Image.new('RGB', (1508, 1003))
    nav.classify = Mock(side_effect=['team'] + ['automarch_dialog'] * 5)
    nav._automarch_active = Mock(return_value=False)
    nav._click_hit = nav._wait = Mock()
    nav._click_near = Mock()
    monkeypatch.setattr(raid.time, 'sleep', lambda _: None)
    with pytest.raises(raid.SallyStop, match='自動周回'):
        nav._configure_march(True)
    nav._click_near.assert_not_called()


@pytest.mark.parametrize('changed', [True, False])
def test_recheck_loop_after_march_request(monkeypatch, changed):
    nav = raid.JpRaid(Mock(), save_debug=Mock())
    nav.classify = Mock(side_effect=['team'] + ['automarch_dialog'] * 3)
    nav._automarch_active = Mock(return_value=False)
    nav._click_hit = Mock()
    nav._wait = Mock()
    nav._click_near = Mock()
    monkeypatch.setattr(raid.time, 'sleep', lambda _: None)
    monkeypatch.setattr(raid, '_loop_off', Mock(side_effect=[True, True, not changed]))
    monkeypatch.setattr(raid, '_read', lambda *_: '依頼する')
    if changed:
        with pytest.raises(raid.SallyStop, match='委托后'):
            nav._configure_march(True)
        assert nav._click_near.call_count == 1
    else:
        nav._configure_march(True)
        assert nav._click_near.call_count == 2


def test_pass_slots_require_positive_empty_evidence(monkeypatch):
    monkeypatch.setattr(raid, "_winter", lambda _: True)
    frame = Image.new("RGB", (1508, 1003))
    for count in range(7):
        for i in range(6):
            name = "pass" if i < count else "empty-pass"
            frame.paste(raid.jp_vision.load_template("jp-raid/" + name), (293 + round(i * 61.3), 311))
        assert raid._passes(frame) == count
    frame.paste("gray", (285, 304, 345, 356))
    with pytest.raises(raid.SallyStop, match="看不清"):
        raid._passes(frame)
    frame.paste(raid.jp_vision.load_template("jp-raid/empty-pass"), (293, 311))
    with pytest.raises(raid.SallyStop, match="不完整"):
        raid._passes(frame)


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
    ("難易度・乱クリア！", True), ("昼戦の乱 クリア！", True),
    ("難易度・超難 堅牢の乱クリア！", False), ("乱藤四郎", False),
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


@pytest.mark.parametrize("banner", ["自動行軍中", ""])
def test_clear_title_survives_counter_noise_or_missing_banner(monkeypatch, banner):
    nav = Mock()
    runner = raid.RaidDeparture(nav, Mock(), 2)
    runner.difficulty = 1
    frames = [Mock(size=(1508, 1003), tokens=t) for t in (
        {146: "自動行軍中", 118: "144"},
        {146: banner, 118: "1", 305: "難易度 · 易 クリア！"},
        {},
    )]
    nav.device.screenshot.side_effect = frames
    monkeypatch.setattr(raid.time, "sleep", lambda _: None)
    monkeypatch.setattr(raid, "_guide", lambda _: False)
    monkeypatch.setattr(raid, "_winter", lambda image: image is frames[-1])
    monkeypatch.setattr(raid, "_read", lambda image, box: image.tokens.get(box[1], ""))
    assert list(runner._raid_watch_round_stream(True)) == []
    assert runner.completed == 1
    nav.device.click.assert_not_called()


def test_short_clear_after_drop_without_extra_story_taps(monkeypatch):
    nav = Mock()
    runner = raid.RaidDeparture(nav, Mock(), 2)
    runner.difficulty = 1
    battle, story, title, event = [Mock(size=(1508, 1003)) for _ in range(4)]
    nav.device.screenshot.side_effect = [battle, story, story, title, event]
    nav.classify.side_effect = ["story", "story", "event"]
    clock = Mock()
    clock.monotonic.return_value = 0

    def sleep(seconds):
        clock.monotonic.return_value += seconds

    clock.sleep.side_effect = sleep
    monkeypatch.setattr(raid, "time", clock)
    monkeypatch.setattr(raid, "_guide", lambda _: False)
    monkeypatch.setattr(raid, "_winter", lambda image: image is event)
    monkeypatch.setattr(raid, "_read", lambda image, box: {
        (battle, 146): "自動行軍中", (title, 305): "難易度・易クリア！",
    }.get((image, box[1]), ""))
    monkeypatch.setattr("touken.first_get.jp_story_name", lambda _: "药研藤四郎")
    list(runner._raid_watch_round_stream(True))
    nav._tap_story.assert_called_once_with(1)
    assert runner.completed == 1
    assert runner.story_names == ["药研藤四郎"]


@pytest.mark.parametrize("requested,available", [(1, 6), (2, 5), (6, 2), (2, 0)])
def test_shared_loop_confirmation_and_receipt(monkeypatch, requested, available):
    nav = Mock(_last_departure_at=None)
    nav.device.screenshot.return_value = Image.new("RGB", (1508, 1003))
    runner = raid.RaidDeparture(nav, Mock(), 2)
    monkeypatch.setattr(raid, "_passes", lambda _: available - runner.completed)
    monkeypatch.setattr(runner, "_read_shells_total", lambda _: runner.completed * 240)
    monkeypatch.setattr(runner, "_pick_team", Mock())
    monkeypatch.setattr(runner, "_combined_injury_status", Mock(return_value=(None, None)))
    monkeypatch.setattr(runner, "_click_depart", Mock(return_value=True))

    def watch(delegated):
        assert delegated
        yield "行军"
        runner.completed += 1
        return True, 0

    monkeypatch.setattr(runner, "_raid_watch_round_stream", watch)
    messages = list(runner.run(requested, 1))
    done = min(requested, available)
    assert runner._pick_team.call_count == runner._combined_injury_status.call_count == done
    assert nav.device.click.call_count == nav.record_event.call_count == done
    assert nav._go_home.call_count == max(1, done) + 1
    assert ("手形用完" in messages[-1]) == (done < requested)
    if done:
        nav.log.assert_any_call(f"[联队战] 御岁魂 本圈 +240，累计 {done * 240:,}")
        nav.record_event.assert_called_with(
            "raid.round_completed", difficulty=1, sequence=done, battle_taps=0,
            triple=False, shells=240, shells_total=done * 240,
            team_no=2, first_get=[], story_names=[], elapsed=ANY)


def test_second_round_does_not_reuse_last_battle(monkeypatch):
    nav = Mock(_last_departure_at=1)
    nav._await_party_data.return_value = None
    runner = raid.RaidDeparture(nav, Mock(), 2)
    runner.completed = 1
    monkeypatch.setattr(raid, "_passes", lambda _: 4)
    monkeypatch.setattr(raid.time, "time", lambda: 20)
    with pytest.raises(raid.SallyStop, match="本圈部队状态"):
        list(runner._raid_open_team_stream({}, 1))
    nav._await_party_data.assert_called_once_with(runner.watch, after=20)
    nav.device.click.assert_not_called()


def test_second_round_tired_member_stops_before_confirmation(monkeypatch):
    nav = raid.JpRaid(Mock())
    runner = raid.RaidDeparture(nav, Mock(), 2)
    runner.completed = 1
    payload = {
        "party": {"2": {"status": 1, "slot": {"1": {"serial_id": 100}}}},
        "sword": {"100": {"serial_id": 100, "sword_id": 12345,
                          "hp": 40, "hp_max": 40, "fatigue": 19}},
    }
    monkeypatch.setattr(raid, "_passes", lambda _: 4)
    for name in ("_go_home", "open_event", "open_team"):
        monkeypatch.setattr(nav, name, Mock())
    runner.watch.latest.side_effect = lambda: (raid.time.time(), payload)
    list(runner._raid_open_team_stream({}, 1))
    with pytest.raises(raid.SallyStop, match="气力"):
        runner._combined_injury_status({}, 2, {})
    nav.device.click.assert_not_called()


def test_missing_baseline_only_reports_total():
    nav = Mock()
    runner = raid.RaidDeparture(nav, Mock(), 2)
    runner.record_event("raid.round_completed", shells_total=1234)
    nav.log.assert_called_once_with("[联队战] 御岁魂 累计 1,234")


def test_progress_ignores_transient_extra_digit(monkeypatch):
    nav = Mock()
    runner = raid.RaidDeparture(nav, Mock(), 2)
    runner.difficulty = 1
    frames = [Mock(size=(1508, 1003), points=p) for p in ("841", "84", "84", "84", "", None)]
    nav.device.screenshot.side_effect = frames
    monkeypatch.setattr(raid.time, "sleep", lambda _: None)
    monkeypatch.setattr(raid, "_guide", lambda _: False)
    monkeypatch.setattr(raid, "_winter", lambda image: image is frames[-1])
    monkeypatch.setattr(raid, "_read", lambda image, box: (
        {146: "自動行軍中", 118: image.points, 305: "" if image.points else "難易度・易クリア！"}[box[1]]
        if image.points is not None else ""))
    assert list(runner._raid_watch_round_stream(True)) == ["[联队战] 行军中，本圈御岁魂 84"]
