from copy import deepcopy
from datetime import datetime, timedelta
import json
from unittest.mock import Mock

import pytest
from PIL import Image

from touken import jp_composition as flow, jp_daily, jp_ledger, sword_db
from touken.netlog import Transaction
from touken.telemetry import TelemetryStore


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    store = TelemetryStore(tmp_path / 'jp.db')
    monkeypatch.setattr(flow, 'get_jp_telemetry_store', lambda: store)
    yield store
    store.close()


def roster():
    row = dict(serial_id=11, sword_id=3, protect=0, status=0, role_id=0,
               level=1, ranbu_level=1, exp=0, ranbu_exp=0, evol_num=0,
               hp=50, hp_max=50, horse_serial_id=None, item_id=None, artifact_serial_id1=None,
               artifact_serial_id2=None, atk=20, mobile=20, back=20, **{'def': 20},
               **{f'equip_serial_id{i}': None for i in range(1, 5)})
    return {'party': {'1': {'slot': {'1': {'serial_id': 12}}}},
            'sword': {'11': row, '12': dict(row, serial_id=12, level=30, protect=1)}}


@pytest.mark.parametrize('change,reason', [
    ({'sword_id': 98765}, '游戏编号 98765'),
    ({'sword_id': None}, '刀剑编号'),
    ({'protect': None}, '锁定状态'),
    ({'serial_id': None}, '个体编号'),
])
def test_forge_union_identifies_unsafe_member_before_selection(change, reason):
    data = roster()
    data['sword']['11'].update(change)
    with pytest.raises(flow.SallyStop, match=reason):
        flow.plans(data, 'union', None)


@pytest.mark.parametrize('extra', [
    {}, {'sword_id': 98765}, {'sword_id': 5, 'protect': None},
    {'sword_id': 5, 'serial_id': None, 'protect': 0},
])
def test_ordinary_union_skips_unrelated_unknown_through_receipts(extra):
    data = roster()
    data['sword']['13'] = {'serial_id': 13, **extra}
    plan, = flow.plans(data, 'union', None, ordinary_union=True)
    after = deepcopy(data)
    del after['sword']['11']
    after['sword']['12']['ranbu_exp'] += 1
    flow.verify(data, after, plan, 'union')
    flow.verify_mail(after, data, [plan.material.name])
    with pytest.raises(flow.SallyStop):
        flow.plans(data, 'union', None)
    del after['sword']['13']
    with pytest.raises(flow.SallyStop):
        flow.verify(data, after, plan, 'union')


@pytest.mark.parametrize('change', [
    {'protect': None}, {'serial_id': None}, {'level': 2}, {'item_id': 1},
])
def test_ordinary_union_excludes_whole_ambiguous_group(change):
    data = roster()
    data['sword']['13'] = {**data['sword']['11'], 'serial_id': 13, **change}
    assert not flow.plans(data, 'union', None, ordinary_union=True)


@pytest.mark.parametrize('dx,dy', [(0, 0), (-11, 5)])
def test_union_filter_requires_clear_state(monkeypatch, dx, dy):
    off = Image.new('RGB', (1508, 1003), 'white')
    assert flow.union_filter(off) is None
    off.paste('black', (191+dx, 196+dy, 220+dx, 197+dy))
    assert flow.union_filter(off) is False
    on = off.copy()
    on.paste('red', (201+dx, 175+dy, 212+dx, 185+dy))
    assert flow.union_filter(on) is True
    nav = Mock()
    monkeypatch.setattr(flow.time, 'sleep', lambda _: None)
    monkeypatch.setattr(flow, 'screen', Mock(side_effect=[off, on, on]))
    monkeypatch.setattr(flow, 'check_list', Mock())
    monkeypatch.setattr(flow, 'locate', Mock(return_value=('base', 294)))
    monkeypatch.setattr(flow, 'row_matches', Mock(return_value=True))
    assert flow.scan(nav, 'union', [], ordinary_union=True) == ('base', 294)
    nav.device.click.assert_called_once_with(flow.Point(200, 185))


@pytest.mark.parametrize('multiple', [False, True])
def test_ordinary_union_never_confirms_extra_selection(monkeypatch, multiple):
    data = roster()
    if multiple:
        data['sword']['13'] = dict(data['sword']['11'], serial_id=13)
    plan, = flow.plans(data, 'union', None, ordinary_union=True)
    nav = Mock()
    monkeypatch.setattr(flow.time, 'sleep', lambda _: None)
    for name in ('check_list', 'screen', 'row_matches', 'union_filter', 'matches'):
        monkeypatch.setattr(flow, name, Mock(return_value=True))
    monkeypatch.setattr(flow, 'selected_matches', Mock(return_value=False))
    with pytest.raises(flow.SallyStop, match='唯一素材'):
        flow.submit(nav, 'union', data, plan, 294, None)
    nav.device.click.assert_called_once_with(
        flow.Point(1210, 260) if multiple else flow.Point(1354, 540))


def test_union_level_preview_only_accepts_blue_single_level_after_selection(monkeypatch):
    base = flow.Member('前田藤四郎', '前田藤四郎', '12', 15, 5, '29/29', True)
    im = Image.new('RGB', (1508, 1003), 'white')
    im.paste('black', (180, 201, 210, 202))
    labels = {(293, 333, 580, 375): base.name, (470, 378, 570, 412): 'Lv.15',
              (470, 411, 570, 445): 'Lv.6'}
    monkeypatch.setattr(flow, 'matches', lambda im, box, text, *_: labels.get(box) == text)
    assert not flow.base_matches(im, 'union', base, selected=True)
    im.paste('blue', (535, 418, 546, 434))
    assert not flow.base_matches(im, 'union', base)
    assert flow.base_matches(im, 'union', base, selected=True)
    labels[470, 411, 570, 445] = 'Lv.7'
    assert not flow.base_matches(im, 'union', base, selected=True)


def test_close_ranbu_result_requires_title_and_button(monkeypatch):
    nav, im = Mock(), Mock()
    monkeypatch.setattr(flow, 'matches', Mock(side_effect=[False, True, True]))
    monkeypatch.setattr(flow.jp_vision, 'find', Mock(side_effect=[None, True]))
    assert not flow.close_ranbu_result(nav, im)
    with pytest.raises(flow.SallyStop):
        flow.close_ranbu_result(nav, im)
    nav._click_hit.assert_not_called()
    assert flow.close_ranbu_result(nav, im)
    nav._click_hit.assert_called_once_with('notice/close', '关闭乱舞等级提示', image=im)


def test_confirm_both_levels_in_same_layout(monkeypatch):
    plan, = flow.plans(roster(), 'union', None, ordinary_union=True)
    rows = {330, 345}
    monkeypatch.setattr(flow, 'matches', lambda im, box, label, *_:
                        label != 'Lv.1' or box[1] in rows)
    assert not flow.confirm_matches(None, 'union', plan)
    rows.add(354)
    assert flow.confirm_matches(None, 'union', plan)


def test_compose_requires_whitelist_and_locked_spare(monkeypatch):
    data = roster()
    data['sword']['13'] = dict(data['sword']['12'], serial_id=13, sword_id=35)
    monkeypatch.setattr(flow.guard, 'whitelist', lambda _: set())
    assert not flow.plans(data, 'compose', None)
    monkeypatch.setattr(flow.guard, 'whitelist', lambda _: {sword_db.find_game_sword(3)[0]})
    plan, = flow.plans(data, 'compose', None)
    assert plan.base.serial == '13' and plan.pool == {'11'}
    after = deepcopy(data)
    del after['sword']['11']
    with pytest.raises(flow.SallyStop):
        flow.verify(data, after, plan, 'compose')
    after['sword']['13']['def'] += 1
    flow.verify(data, after, plan, 'compose')
    data['sword']['12']['protect'] = 0
    assert not flow.plans(data, 'compose', None)


@pytest.mark.parametrize('change', [
    {'evol_num': 1}, {'status': 1}, {'protect': 1}, {'level': 2}, {'ranbu_level': 2},
    {'ranbu_exp': 1}, {'exp': 1}, {'equip_serial_id1': 5}, {'item_id': 2},
    {'horse_serial_id': 1}, {'hp': 3}, {'artifact_serial_id2': 5}, {'role_id': 1},
])
def test_unsafe_copy_excludes_group(change):
    data = roster()
    data['sword']['13'] = dict(data['sword']['11'], serial_id=13, **change)
    assert not flow.plans(data, 'union', None)


def test_assigned_and_missing_equipment_are_not_materials():
    data = roster()
    data['party']['1']['slot']['2'] = {'serial_id': 11}
    assert not flow.plans(data, 'union', None)
    data = roster()
    del data['sword']['11']['item_id']
    assert not flow.plans(data, 'union', None)


def test_unlocked_seven_and_ambiguous_base():
    data = roster()
    base = data['sword']['12']
    base.update(ranbu_level=7)
    assert flow.plans(data, 'union', None)
    base.update(protect=0)
    assert not flow.plans(data, 'union', None)
    base.update(ranbu_level=6)
    assert flow.plans(data, 'union', None)
    base.update(ranbu_level=1, level=1)
    assert not flow.plans(data, 'union', None)


def test_union_verifies_one_copy_and_progress():
    data = roster()
    data['sword']['13'] = dict(data['sword']['11'], serial_id=13)
    plan, = flow.plans(data, 'union', None)
    assert plan.pool == {'11', '13'}
    after = deepcopy(data)
    del after['sword']['13']
    with pytest.raises(flow.SallyStop):
        flow.verify(data, after, plan, 'union')
    after['sword']['12']['ranbu_exp'] += 100
    flow.verify(data, after, plan, 'union')
    del after['sword']['11']
    with pytest.raises(flow.SallyStop):
        flow.verify(data, after, plan, 'union')


def tx(kind, when, **changes):
    payload = dict(now=when.astimezone(jp_ledger.JST).strftime('%Y-%m-%d %H:%M:%S'),
                   success=1, status=0, sword=roster()['sword']['12'])
    payload.update(changes)
    return Transaction('', 'POST', '/composition/' + kind + '?x=1', None,
                       json.dumps(payload).encode())


def test_manual_receipts_local_day_and_partial_roster(ledger, monkeypatch):
    feed = jp_ledger.JpLedgerSession(ledger).feed
    start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    feed(tx('compose', start-timedelta(seconds=1)))
    feed(tx('union', start))
    assert not flow.done_today()
    assert len(ledger.recent_events(event_type='union.completed')) == 1
    feed(tx('compose', start))
    feed(tx('compose', start))
    assert len(ledger.recent_events(event_type='compose.completed')) == 2
    snap = ledger.recent_events(event_type='training.captured')[0]['payload']
    assert snap['roster_scope'] == 'partial' and snap['swords'][0]['serial_id'] == 12
    browser = Mock()
    monkeypatch.setattr(flow.jp_browser, 'JpBrowser', browser)
    assert '跳过' in next(flow.run_script('compose', params={'action': 'one'}))
    browser.assert_not_called()


@pytest.mark.parametrize('bad', [{'status': 1}, {'success': 0}, {'sword': {}}, {'error': 2}])
def test_bad_receipt_never_counts_success(ledger, bad):
    jp_ledger.JpLedgerSession(ledger).feed(tx('compose', datetime.now(), **bad))
    assert not ledger.recent_events(event_type='compose.completed')
    with pytest.raises(flow.SallyStop):
        flow.done_today()


def test_preview_never_selects_material(monkeypatch):
    nav = Mock()
    data = roster()
    plan, = flow.plans(data, 'union', None)
    data['sword']['13'] = dict(serial_id=13, sword_id=98765)
    for name in ('enter', 'leave', 'wait'):
        monkeypatch.setattr(flow, name, Mock())
    monkeypatch.setattr(flow, 'scan', Mock(side_effect=[(plan.base, 294), (plan.material, 294)]))
    _, detail = flow.strengthen(nav, None, data, 'union', None, True)
    assert '仅预览' in detail
    assert nav.device.click.call_count == 1


def test_final_frame_mismatch_or_late_receipt_stops(monkeypatch, ledger):
    nav = Mock()
    data = roster()
    plan, = flow.plans(data, 'union', None)
    monkeypatch.setattr(flow.time, 'sleep', lambda _: None)
    for name in ('check_list', 'screen', 'row_matches', 'selected_matches', 'wait'):
        monkeypatch.setattr(flow, name, Mock(return_value=True))
    monkeypatch.setattr(flow, 'plans', lambda *_, **kwargs: [plan])
    monkeypatch.setattr(flow, 'confirm_matches', Mock(side_effect=[True, False, True, True]))
    for attempt in range(2):
        if attempt:
            ledger.record_event('compose.pending')
        with pytest.raises(flow.SallyStop):
            flow.submit(nav, 'compose', data, plan, 294, None)
        assert nav.device.click.call_count == 2
        nav.reset_mock()


def test_sugar_full_then_receive_then_finish(monkeypatch):
    data = roster()
    after = deepcopy(data)
    del after['sword']['11']
    inbox = Mock()
    inbox.swords.return_value = [sword_db.find_game_sword(3)[1]['name']]
    monkeypatch.setattr(flow, 'SwordInbox', lambda _: inbox)
    monkeypatch.setattr(flow, 'slots', lambda *_: 0)
    monkeypatch.setattr(flow.jp_formation_preset, '_refresh', lambda *_: data)
    monkeypatch.setattr(flow, 'strengthen', Mock(side_effect=[(after, '习合'), None, None]))
    logs = list(flow.sugar(Mock(), None, data, False, None))
    inbox.swords.assert_called_once_with(1, False)
    assert '已领 1 振，习合 1 振' in logs[-1]
    with pytest.raises(flow.SallyStop):
        flow.verify_mail(after, data, ['其他刀'])


def test_sugar_preview_no_receive_or_refresh(monkeypatch):
    inbox = Mock()
    inbox.swords.return_value = ['加州清光']
    monkeypatch.setattr(flow, 'SwordInbox', lambda _: inbox)
    monkeypatch.setattr(flow, 'slots', lambda *_: 2)
    refresh = Mock()
    monkeypatch.setattr(flow.jp_formation_preset, '_refresh', refresh)
    monkeypatch.setattr(flow, 'strengthen', Mock(return_value=None))
    list(flow.sugar(Mock(), None, roster(), True, None))
    inbox.swords.assert_called_once_with(2, True)
    refresh.assert_not_called()


def test_daily_explicit_only(monkeypatch):
    monkeypatch.setattr(jp_daily, '_record', Mock())
    monkeypatch.setattr(jp_daily, '_home', Mock())
    dispatch = Mock(return_value=[])
    assert not {'合成', '炼糖'}.intersection(jp_daily.DEFAULT_STEPS)
    list(jp_daily.run(None, {'steps': ['合成', '炼糖']}, dispatch))
    assert [call.args[2] for call in dispatch.call_args_list] == [{'action': 'preview'}] * 2
    with pytest.raises(flow.FlowAborted):
        list(flow.run_script('sugar', None, {'action': 'one'}))
