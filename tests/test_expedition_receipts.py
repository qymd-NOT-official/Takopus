import json

from touken.expedition_receipts import build_expedition_receipts
from touken.sword_receipts import write_receipts
from touken.telemetry import TelemetryStore


def test_link_current_execution_keeps_one_authoritative_receipt(tmp_path, monkeypatch):
    from touken.expedition_receipts import link_execution
    store = TelemetryStore(tmp_path / 'events.db')
    receipt, = build_expedition_receipts([response()])
    write_receipts(store, [receipt])
    monkeypatch.setenv('MAAMARU_RUN_ID', 'collection-now')
    monkeypatch.setenv('MAAMARU_SCRIPT', 'expedition_collect')
    link_execution([receipt], store)
    link_execution([receipt], store)
    rows = store._conn().execute("SELECT run_id, script, payload FROM events WHERE event_type='expedition.settled'").fetchall()
    assert len(rows) == 1
    assert rows[0]['run_id'] == 'collection-now'
    assert rows[0]['script'] == 'youzu_log'
    assert json.loads(rows[0]['payload'])['execution_script'] == 'expedition_collect'
    monkeypatch.setenv('MAAMARU_RUN_ID', 'another-run')
    link_execution([receipt], store)
    assert store._conn().execute("SELECT run_id FROM events WHERE event_type='expedition.settled'").fetchone()[0] == 'collection-now'
    store.close()


def response():
    return {'endpoint': '/conquest/complete', 'direction': 'S->C', 'status': 200,
            'ts': '2026-10-03 17:10:09', 'payload': {
                'status': 0, 'party_no': '5', 'field_id': '12',
                'party': {'5': {'slot': {'1': {'serial_id': '20222034'}}}},
                'sword': {'20222034': {'serial_id': '20222034', 'sword_id': '149'}},
                'reward': [{'item_type': '5', 'item_id': '3', 'item_num': 300},
                           {'item_type': '5', 'item_id': '5', 'item_num': 750}],
            }}


def test_captain_and_rewards_are_from_collection_response():
    receipt, = build_expedition_receipts([response()])
    p = receipt['payload']
    assert p['captain'] == {'serial_id': 20222034, 'sword_id': 149, 'name': '小豆长光·极'}
    assert p['map_code'] == 'C4'
    assert p['rewards'] == {'玉钢': 300, '砥石': 750}


def test_missing_identity_does_not_use_other_team_or_old_roster():
    event = response()
    event['payload']['party'] = {'4': event['payload']['party']['5']}
    assert build_expedition_receipts([event])[0]['payload']['captain'] is None
    event['payload']['party'] = []
    event['payload']['sword'] = []
    assert build_expedition_receipts([event])[0]['payload']['captain'] is None
    event['payload']['status'] = 1
    assert build_expedition_receipts([event]) == []


def test_duplicate_logs_and_ocr_reconciliation(tmp_path):
    receipt, = build_expedition_receipts([response()])
    store = TelemetryStore(tmp_path / 'events.db')
    old = {'team_no': 5, 'era': 3, 'slot': 4, 'rewards': {'砥石': 700}}
    conn = store._conn()
    conn.execute("INSERT INTO events(ts,run_id,script,event_type,payload) VALUES (?,NULL,'expedition','expedition.settled',?)",
                 (receipt['ts'] + 2, json.dumps(old)))
    conn.commit()
    assert write_receipts(store, [receipt]) == {'written': 0, 'reconciled': 1}
    assert write_receipts(store, [receipt, receipt]) == {'written': 0, 'reconciled': 0}
    rows = store.recent_events()
    assert len(rows) == 1
    assert rows[0]['payload']['ocr_evidence'] == old
    assert rows[0]['payload']['captain']['serial_id'] == 20222034


def b1(team=4, success=2):
    event = response()
    body = event['payload']
    body.update(party_no=team, field_id=5, success=success,
                party={str(team): body['party']['5']},
                reward=[dict(item_type=4, item_num=200)])
    return event


def test_result_is_independent_of_rewards():
    for code, result in [(2, '大成功'), ('1', '成功'), (0, 'unknown'),
                         (None, 'unknown'), (True, 'unknown'), (3, 'unknown')]:
        p = build_expedition_receipts([b1(success=code)])[0]['payload']
        assert p['result'] == result
        assert p['rewards'] == {'小判': 200}


def test_same_second_different_teams_and_seasonal_income(tmp_path):
    from touken.youzu_log import build_ledger, write_ledger
    from panel.koban_outlook import today_income
    store = TelemetryStore(tmp_path / 'events.db')
    path = tmp_path / 'watermark'
    first, second = b1(), b1(2)
    second['payload']['season_reward'] = [dict(item_type=4, item_num=50)]
    r, = build_expedition_receipts([second])
    assert r['payload']['season_rewards'] == {'小判': 50}
    assert r['payload']['base_rewards'] == {'小判': 200}
    for batch, expected in [([first], 1), ([first, second], 1), ([second], 0)]:
        assert write_ledger(store, build_ledger(batch), path)['changes_written'] == expected
    assert write_ledger(store, build_ledger([first, second]), tmp_path / 'reset')['changes_written'] == 0
    assert '450 小判' in today_income(store, r['ts'] + 10, r['ts'])
    store.close()


def test_visual_and_game_income_in_either_order(tmp_path, monkeypatch):
    from touken.youzu_log import build_ledger, write_ledger
    for visual_first in (True, False):
        store = TelemetryStore(tmp_path / f'{visual_first}.db')
        r, = build_expedition_receipts([b1()])
        t = r['ts']
        monkeypatch.setattr('touken.telemetry.time.time', lambda: t + 20)
        monkeypatch.setenv('MAAMARU_SCRIPT', 'expedition')
        for visual in (visual_first, not visual_first):
            if visual:
                store.record_event('expedition.settled', dict(team_no=4, era=2, slot=1, result='大成功'))
                store.record_event('resource.change', dict(team_no=4, era=2, slot=1,
                    source='expedition.settlement', resource='小判', delta=200))
            else:
                write_receipts(store, [r])
                write_ledger(store, build_ledger([b1()]), tmp_path / f'state-{visual_first}')
        rows = store.recent_events(event_type='expedition.settled')
        assert len(rows) == 1 and rows[0]['payload']['ocr_evidence']['result'] == '大成功'
        attrs = store.resource_ledger(t - 60, t + 300)['attributions']
        assert [a['delta'] for a in attrs if a['resource'] == '小判'] == [200]
        store.close()


def test_only_verified_matching_departure_can_teach_fatigue(tmp_path):
    from touken.expedition_receipts import departure_snapshot, trip_samples
    store = TelemetryStore(tmp_path / 'events.db')
    r, = build_expedition_receipts([b1()])
    t = r['ts']
    body = b1()['payload']
    body.update(now_time=t - 5410)
    body['sword']['20222034'].update(hp=32, hp_max=32, fatigue=97)
    events = [dict(direction='S->C', status=200, endpoint='/party/list', payload=body)]
    departure = departure_snapshot(events, 4, t - 5400, 600)
    assert departure['members'][0]['fatigue'] == 97
    assert departure_snapshot(events, 4, t, 600) is None
    for i, change in enumerate(['ok', 'swap', 'missing', 'old', 'delayed', 'manual', 'wrong_map']):
        end = t + i * 86400
        dispatch = dict(departure=departure, team_no=4, duration_min=90,
                        map_code='B2' if change == 'wrong_map' else 'B1',
                        confirmed_at=end - (12000 if change == 'delayed' else 5400))
        if change == 'swap':
            departure['members'][0]['serial_id'] = '333'
        else:
            departure['members'][0]['serial_id'] = '20222034'
        if change == 'missing':
            departure['members'][0]['fatigue'] = None
        else:
            departure['members'][0]['fatigue'] = 97
        if change == 'old':
            dispatch.pop('departure')
        if change != 'manual':
            store._conn().execute("INSERT INTO events(ts,event_type,payload) VALUES (?, 'expedition.dispatched', ?)",
                                  (dispatch['confirmed_at'], json.dumps(dispatch)))
            store._conn().commit()
        event = b1()
        event['payload']['now_time'] = end
        write_receipts(store, build_expedition_receipts([event]))
        sample, = trip_samples(store, end - 1, end)
        assert sample['usable'] == (change == 'ok')
        assert sample['rewards'] == {'小判': 200}
    store.close()


def test_dispatch_records_predeparture_members_without_changing_timer(monkeypatch):
    from unittest.mock import Mock
    from touken.flows import expedition
    flow = expedition.ExpeditionMixin()
    flow.config = {}
    flow.record_event = Mock()
    saved = {}
    monkeypatch.setattr(expedition, '_load_exp_record', lambda: {})
    monkeypatch.setattr(expedition, '_save_exp_record', saved.update)
    body = b1()['payload']
    body['party']['4']['slot']['2'] = {'serial_id': '999'}
    body['sword']['999'] = dict(sword_id=118, hp=45, hp_max=45)
    body['sword']['20222034'].update(hp=32, hp_max=32, fatigue=100)
    body['now_time'] = 1234
    events = [dict(direction='S->C', status=200, endpoint='/party/list', payload=body)]
    flow._record_dispatch(4, 2, 1, '公武合体运动', events=events, confirmed_at=1240)
    assert saved['4']['duration_min'] == 90 and 'departure' not in saved['4']
    fields = flow.record_event.call_args.kwargs
    assert fields['confirmed_at'] == 1240 and fields['duration_min'] == 90
    assert [(m['serial_id'], m['fatigue']) for m in fields['departure']['members']] == [
        ('20222034', 100), ('999', None)]


def test_old_ledger_boundary_and_old_settlement_stay_readable(tmp_path):
    from touken.youzu_log import build_ledger, write_ledger
    from touken.expedition_receipts import trip_samples
    store = TelemetryStore(tmp_path / 'old.db')
    state = tmp_path / 'state'
    ledger = build_ledger([b1()])
    for change in ledger['changes']:
        for key in ('team_no', 'era', 'slot', 'receipt_key'):
            change.pop(key)
    write_ledger(store, ledger, state)
    old, = build_expedition_receipts([b1()])
    for key in ('return_roster', 'result', 'success_code', 'season_rewards', 'base_rewards'):
        old['payload'].pop(key)
    write_receipts(store, [old])
    before = store.recent_events()
    write_receipts(store, build_expedition_receipts([b1()]))
    assert write_ledger(store, build_ledger([b1()]), state)['changes_written'] == 0
    assert store.recent_events() == before
    sample, = trip_samples(store, old['ts'] - 60, old['ts'] + 60)
    assert not sample['usable'] and sample['result'] == 'unknown'
    assert sample['rewards'] == {'小判': 200}
    store.close()


def test_visual_disagreement_does_not_double_income_or_hide_other_team(tmp_path, monkeypatch):
    from touken.youzu_log import build_ledger, write_ledger
    store = TelemetryStore(tmp_path / 'events.db')
    r, = build_expedition_receipts([b1()])
    t = r['ts']
    write_ledger(store, build_ledger([b1()]), tmp_path / 'state')
    monkeypatch.setattr('touken.telemetry.time.time', lambda: t + 2)
    monkeypatch.setenv('MAAMARU_SCRIPT', 'expedition')
    for team, amount in [(4, 20), (4, 200), (3, 200)]:
        store.record_event('resource.change', dict(team_no=team, era=2, slot=1,
            source='expedition.settlement', resource='小判', delta=amount))
    attrs = store.resource_ledger(t - 60, t + 300)['attributions']
    assert [a['delta'] for a in attrs if a['resource'] == '小判'] == [200, 200]
    store.close()
