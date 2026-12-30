from unittest.mock import Mock

from PIL import Image
import pytest

from touken import jp_practice
from touken.jp_sally import SallyStop


def _list_update():
    return {'status': 0, 'summary': {i: {'sword_id': 164, 'rank': 6 if i == '2' else 0}
                                   for i in '12345'}}


def _offer_update(captain=164):
    slots = {i: {'serial_id': 8 if i == '1' else None} for i in '123456'}
    return {'status': 0, 'enemy_party': {'1': {'slot': slots}},
            'enemy_sword': {'8': {'sword_id': captain, 'level': 71, 'mobile': 52}}}


def test_list_requires_available_row_and_active_button():
    host = jp_practice.JpPractice(Mock())
    host.watch = jp_practice.PracticeWatch()
    host.watch._accept_update(_list_update())
    host._practice_rows = host._practice_fetch_rows()
    host._list_frame = Mock()
    host._offer_button = lambda image, row: (object(), True) if row != 3 else None
    assert host._scan_list_order() == [0, 2, 4]


@pytest.mark.parametrize(('captain', 'expected'), [(164, '打'), (165, '躲')])
def test_sync_uses_shared_form_and_decision(monkeypatch, captain, expected):
    host = jp_practice.JpPractice(Mock())
    host.watch = jp_practice.PracticeWatch()
    host._list_frame = host._offer = host._wait = Mock()
    host._read_members = Mock(side_effect=AssertionError('不应切换能力页'))
    monkeypatch.setattr(jp_practice, '_text', lambda *_: '')
    host.device.click.side_effect = lambda _: host.watch._accept_update(_offer_update(captain))
    result = host._inspect_opponent(0)
    assert result['source'] == 'data'
    assert len(result['members']) == 1
    assert host._judge(result['members'])[0] == expected
    assert host.watch.members(0) is None


def test_stale_or_incomplete_offer_uses_screen(monkeypatch):
    host = jp_practice.JpPractice(Mock())
    host.watch = jp_practice.PracticeWatch()
    host.watch._accept_update(_offer_update())
    host._list_frame = host._offer = host._wait = Mock()
    host._read_members = Mock(return_value=[])
    monkeypatch.setattr(jp_practice, '_text', lambda *_: '')
    assert host._inspect_opponent(0)['source'] == 'screen'
    broken = _offer_update()
    broken['enemy_sword'] = {}
    host.device.click.side_effect = lambda _: host.watch._accept_update(broken)
    assert host._inspect_opponent(0)['source'] == 'screen'


def test_conflicting_or_duplicate_updates_stop():
    watch = jp_practice.PracticeWatch()
    watch._accept_update(_list_update())
    watch.begin_offer()
    watch._accept_update(_offer_update(165))
    with pytest.raises(SallyStop, match='队长'):
        watch.members(0)
    watch.begin_offer()
    watch._accept_update(_offer_update())
    watch._accept_update(_offer_update())
    with pytest.raises(SallyStop, match='无法核对'):
        watch.members(0)


@pytest.mark.parametrize('connected', [True, False])
def test_practice_session_releases_sync_even_when_closed(monkeypatch, connected):
    from unittest.mock import MagicMock
    watch = Mock()
    watch.start.return_value = watch
    if not connected:
        watch.start.side_effect = jp_practice.jp_party.PartyWatchError()
    monkeypatch.setattr(jp_practice, 'PracticeWatch', lambda: watch)
    monkeypatch.setattr(jp_practice.jp_browser, 'JpBrowser', Mock())
    monkeypatch.setattr(jp_practice.jp_game_device, 'JpGameDevice', MagicMock())

    def preview(nav, **kwargs):
        assert nav.watch is (watch if connected else None)
        assert kwargs['dry_run']
        yield 'preview'

    monkeypatch.setattr(jp_practice.JpPractice, 'practice_stream', preview)
    stream = jp_practice.run_script()
    if not connected:
        assert '画面' in next(stream)
    assert next(stream) == 'preview'
    stream.close()
    watch.stop.assert_called_once()


def test_list_defers_hovered_row_and_requires_active_color(monkeypatch):
    host = jp_practice.JpPractice(Mock())
    frame = Image.new('RGB', (1508, 1003), (43, 43, 43))
    frame.putpixel((1379, 498), (105, 105, 105))
    host._practice_rows = [(str(i), "0") for i in range(5)]
    host._list_frame = lambda: frame.copy()
    def find(image, template, roi):
        x, y, w, h = roi
        cy = round((y + h / 2) * image.height)
        assert x * image.width <= 1368 and (x + w) * image.width >= 1430
        return Mock(nx=1399 / image.width, ny=cy / image.height)
    monkeypatch.setattr(jp_practice.jp_vision, 'find', find)
    assert host._scan_list_order() == [0, 1, 3, 4, 2]
    assert host._inspect_opponent(2) is None
    frame.putpixel((1379, 498), (43, 43, 43))
    assert host._offer(frame, 2) == jp_practice.Point(1399, 528)
    host.device.click.assert_not_called()


def test_offer_checks_color_so_gray_button_cannot_be_clicked(monkeypatch):
    image = Image.new('RGB', (1508, 1003), (43, 43, 43))
    monkeypatch.setattr(jp_practice.jp_vision, 'find',
                        lambda *args, **kwargs: type('Hit', (), {'nx': 1387 / 1508, 'ny': 277 / 1003})())

    assert jp_practice.JpPractice._offer(image, 0) == jp_practice.Point(1387, 277)
    image.putpixel((1367, 247), (114, 114, 114))
    assert jp_practice.JpPractice._offer(image, 0) is None


@pytest.mark.parametrize(('stamp', 'expected'), [('勝利 A', 'win'), ('敗北 C', 'lose'), ('申込', 'unknown')])
def test_result_requires_a_readable_stamp(monkeypatch, stamp, expected):
    monkeypatch.setattr(jp_practice, '_text', lambda *args: stamp)
    assert jp_practice.JpPractice._result(None, 0) == expected


def test_combat_stops_on_confirmation_without_clicking():
    class Device:
        def screenshot(self, force=False):
            return object()

    host = jp_practice.JpPractice(Device())
    host.classify = lambda frame: 'confirm'

    with pytest.raises(SallyStop, match='确认弹窗'):
        host._wait_for_result(0)


def test_auto_formation_waits_for_result_and_reads_the_returned_row(monkeypatch):
    class Device:
        def __init__(self):
            self.clicks = []

        def screenshot(self, force=False):
            return Image.new('RGB', (1508, 1003))

        def click(self, point):
            self.clicks.append(point)

    device = Device()
    host = jp_practice.JpPractice(device, poll=0)
    scenes = iter(('unknown', 'result', 'practice_list'))
    host.classify = lambda frame: next(scenes)
    monkeypatch.setattr(jp_practice.jp_vision, 'find',
                        lambda image, template: template == 'formation/picker-title')
    monkeypatch.setattr(jp_practice, '_text', lambda *args: '敗北')

    assert host._wait_for_result(1) == 'lose'
    assert device.clicks == [jp_practice.Point(754, 470)]
