from datetime import datetime, timezone
from PIL import Image, ImageDraw
import pytest

from touken import jp_inbox
from touken.jp_sally import SallyStop


@pytest.mark.parametrize('x,expected', [(1411, (1318, 603)), (1425, (1330, 616))])
def test_list_close_anchor_aligns_receive_point_and_rows(monkeypatch, x, expected):
    monkeypatch.setattr(jp_inbox.jp_vision, 'base_size', lambda: (1508, 1003))
    image = Image.new('RGB', (1508, 1003))
    close = jp_inbox.jp_vision.load_template('mission/close')
    image.paste(close, (x - close.width // 2, 110 - close.height // 2))
    host = jp_inbox.JpInboxSupplies(None)
    rect = (315, 335, 438, 367) if x == 1425 else (324, 329, 445, 359)
    ImageDraw.Draw(image).rectangle(rect, fill=(225, 107, 107))
    frame = host._list_frame(image)
    assert frame.getpixel((331, 344)) == (225, 107, 107)
    assert host._list_point(1318, 603) == jp_inbox.Point(*expected)


def test_clipped_selection_count_is_not_zero(monkeypatch):
    monkeypatch.setattr(jp_inbox, '_read', lambda *_: '0/10')
    assert jp_inbox._selection_count(None) is None


@pytest.mark.parametrize('badge', [(1111, 455), (1119, 463)])
def test_pending_count_tracks_directory_badge(monkeypatch, badge):
    image = Image.new('RGB', (1508, 1003))
    assert jp_inbox._pending_count(image) == 0
    image.putpixel(badge, (40, 155, 20))
    monkeypatch.setattr(jp_inbox, '_read', lambda _, box, enlarge: '51' if box[0] == badge[0]-19 else '')
    assert jp_inbox._pending_count(image) == 51
    monkeypatch.setattr(jp_inbox, '_read', lambda *args, **kwargs: '5I')
    with pytest.raises(SallyStop):
        jp_inbox._pending_count(image)


def test_jp_inbox_reads_the_displayed_deadline_in_japan_time():
    assert jp_inbox._deadline('2027年1月11日(月)02:00まで') == int(
        datetime(2027, 1, 10, 17, tzinfo=timezone.utc).timestamp())
    assert jp_inbox._deadline('2027年2月30日(火)02:00まで') is None
    assert jp_inbox._deadline('あと30日') is None


def test_check_stops_when_a_mail_is_selected(monkeypatch):
    monkeypatch.setattr(jp_inbox, '_read', lambda *args: '1/100')
    with pytest.raises(SallyStop, match='取消选中的邮件'):
        jp_inbox._require_no_selection(None)


def test_supplies_rejects_a_sword_even_after_filtering(monkeypatch):
    image = Image.new('RGB', (1508, 1003))
    image.putpixel((331, 344), (220, 90, 90))
    monkeypatch.setattr(jp_inbox, '_read', lambda *args: '浦島虎徹 × 1')
    with pytest.raises(SallyStop, match='杂物列表出现了刀剑'):
        jp_inbox.JpInboxSupplies._visible_items(image)


def test_supplies_detects_sword_all_setting_even_when_every_sword_type_is_dark():
    image = Image.new('RGB', (1508, 1003), (45, 45, 45))
    for x, y in [*jp_inbox._SUPPLIES, (916, 490)]:
        image.putpixel((x - 69, y - 14), (130, 174, 20))
    assert jp_inbox._active_filters(image) == {*jp_inbox._SUPPLIES, (916, 490)}


def test_inbox_filter_bottom_row_in_standalone_window():
    image = Image.new('RGB', (1508, 1003), (45, 45, 45))
    image.putpixel((847, 476), (130, 174, 20))
    image.putpixel((856, 654), (130, 170, 21))
    assert jp_inbox._active_filters(image) == {(916, 490), (916, 654)}


def test_empty_supplies_requires_blank_list_and_disabled_receive(monkeypatch):
    image = Image.new('RGB', (1508, 1003), (221, 220, 214))
    image.putpixel((165, 243), (226, 224, 217))
    monkeypatch.setattr(jp_inbox, '_read', lambda *args: '受取')
    assert jp_inbox.JpInboxSupplies._empty_supplies(image)
    image.putpixel((1260, 583), (130, 174, 20))
    assert not jp_inbox.JpInboxSupplies._empty_supplies(image)
    image.putpixel((1260, 583), (190, 190, 190))
    image.putpixel((331, 344), (220, 90, 90))
    assert not jp_inbox.JpInboxSupplies._empty_supplies(image)


def test_scrolled_rows_keep_their_absolute_positions_even_for_identical_mail(monkeypatch):
    image = Image.new('RGB', (1508, 1003), (120, 120, 120))
    painter = ImageDraw.Draw(image)
    painter.line((1209, 340, 1209, 455), fill=(240, 240, 240))
    for y in (294, 431, 569, 706):
        painter.line((331, y - 16, 331, y + 17), fill=(220, 90, 90))
    monkeypatch.setattr(jp_inbox, '_read', lambda image, box: (
        '2027年1月11日(月)02:00まで' if box[0] == 450 else '木炭×200'))

    rows = dict(jp_inbox._rows(image, 20, jp_inbox._thumb(image)))

    assert list(rows) == [4, 5, 6]
    assert all(row['label'] == '木炭×200' for row in rows.values())


def test_incomplete_scan_never_returns_a_partial_earliest(monkeypatch):
    image = Image.new('RGB', (1508, 1003))
    class Device:
        def screenshot(self, force=False):
            return image

    host = jp_inbox.JpInbox(Device(), poll=0, save_debug=lambda _: None)
    host.classify = lambda _: 'inbox_list'
    monkeypatch.setattr(jp_inbox, '_require_no_selection', lambda _: None)
    monkeypatch.setattr(jp_inbox, '_rows', lambda *_: iter([(0, {'expires_at': 100})]))

    with pytest.raises(SallyStop, match='有 1 封'):
        host._scan(2)
