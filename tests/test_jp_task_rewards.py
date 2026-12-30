from PIL import Image
import pytest

from touken import jp_task_rewards as rewards
from touken.jp_sally import SallyStop


class Device:
    def __init__(self, image):
        self.image = image
        self.clicks = []

    def screenshot(self, force=False):
        return self.image

    def click(self, point):
        self.clicks.append(point)


@pytest.mark.parametrize("label,expected", [('日課', True), ('日果', False), ('主要', False)])
def test_daily_tab_requires_full_text_in_shifted_layout(monkeypatch, label, expected):
    host = rewards.JpTaskRewards(Device(object()))
    host.classify = lambda _: 'mission_list'
    monkeypatch.setattr(rewards, '_read_text', lambda _, box: label if box[0] == 69 else '日果')
    if expected:
        assert host._task_reward_tab_present('日常', rewards._TABS['日常'])
    else:
        with pytest.raises(SallyStop):
            host._task_reward_tab_present('日常', rewards._TABS['日常'])
    assert not host.device.clicks


@pytest.mark.parametrize("second,ok", [('目録', True), ('目', False), ('', False)])
def test_map_catalog_requires_two_frames(monkeypatch, second, ok):
    image = Image.new('RGB', (1508, 1003))
    host = rewards.JpNavigator(Device(image), poll=0)
    host.classify = lambda _: 'map'
    words = iter(['目録', second])
    monkeypatch.setattr(rewards.jp_ocr, 'read_tokens', lambda _: [(next(words), .86, 55, 38)])
    if ok:
        host._click_hit('home/catalog', '目録')
        assert host.device.clicks == [rewards.Point(1395, 123)]
    else:
        with pytest.raises(SallyStop):
            host._click_hit('home/catalog', '目録')
        assert not host.device.clicks


@pytest.mark.parametrize(('color', 'expected'), [
    ((211, 116, 8), 'active'),
    ((190, 190, 190), 'inactive'),
    ((73, 72, 73), None),
])
def test_claim_button_uses_color_after_matching_shape(monkeypatch, color, expected):
    image = Image.new('RGB', (1508, 1003), color)
    point = rewards.Point(1318, 752)
    host = rewards.JpTaskRewards(Device(image))
    host.classify = lambda _: 'mission_list'
    host._selected_tab = rewards._TABS['日常']
    monkeypatch.setattr(host, '_tab_label', lambda *_: '日課')
    monkeypatch.setattr(host, '_tab_selected', lambda *_: True)
    monkeypatch.setattr(rewards, '_find_button', lambda *_: point)

    assert host._claim_state(image) == (expected, point if expected == 'active' else None)


def test_will_not_click_if_main_tasks_replace_activity_tab(monkeypatch):
    host = rewards.JpTaskRewards(Device(object()))
    host.classify = lambda _: 'mission_list'
    monkeypatch.setattr(host, '_tab_label', lambda *_: '主要')
    tab = rewards._TABS['活动']

    assert host._task_reward_tab_present('活动', tab) is False
    with pytest.raises(SallyStop, match='标签发生变化'):
        host._task_reward_click_tab(tab)
    assert host.device.clicks == []


def test_reward_popup_closed_between_polls_remains_evidence():
    host = rewards.JpTaskRewards(Device(object()))
    host._receipt_seen = True

    assert host._task_reward_wait_confirmation({}, popup_seen=False) == (False, True)
    assert host._read_popup_guarded('活动') == (True, [])
