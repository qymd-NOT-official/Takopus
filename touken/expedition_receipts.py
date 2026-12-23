"""Return posts use the party and sword identities in the collection response."""
import hashlib
import json

from . import sword_db, youzu_log


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _return_roster(party):
    slots = _mapping(party.get('slot'))
    members = {}
    for slot, row in slots.items():
        serial = _mapping(row).get('serial_id')
        if serial in (None, '', 0, '0'):
            continue
        if str(slot) not in ('1', '2', '3', '4', '5', '6') or not str(serial).isdigit():
            return None
        members[str(slot)] = str(serial)
    return members if members and len(set(members.values())) == len(members) else None


def departure_snapshot(events, team, now, max_age):
    """Only use the team observation made before this departure."""
    from .game_state import team_snapshot
    snapshot = team_snapshot(events, team, now=now, max_age=max_age)
    if not snapshot:
        return None
    members = sorted(snapshot.members, key=lambda m: m.slot)
    return {'observed_at': snapshot.observed_at,
            'members': [{'slot': m.slot, 'serial_id': str(m.serial_id), 'name': m.name,
                         'fatigue': m.fatigue, 'fatigue_at': m.fatigue_observed_at}
                        for m in members]}


def build_expedition_receipts(events):
    receipts = []
    for event in events:
        body = event.get('payload')
        if (event.get('endpoint') != '/conquest/complete'
                or event.get('direction') != 'S->C' or event.get('status') != 200
                or not isinstance(body, dict) or str(body.get('status')) != '0'):
            continue
        ts = youzu_log._event_epoch(event)
        team, field = youzu_log._int(body.get('party_no')), youzu_log._int(body.get('field_id'))
        if not ts or team not in range(1, 6) or field not in range(1, 21):
            continue
        party = _mapping(_mapping(body.get('party')).get(str(team)))
        serial = youzu_log._int(_mapping(_mapping(party.get('slot')).get('1')).get('serial_id'))
        swords = _mapping(body.get('sword'))
        sword = _mapping(swords.get(str(serial))) or next((s for s in swords.values()
            if isinstance(s, dict) and youzu_log._int(s.get('serial_id')) == serial), {})
        sid = youzu_log._int(sword.get('sword_id'))
        captain = None
        name = youzu_log._sword_name(sid, sword_db)
        if serial > 0 and sid > 0 and not name.startswith('刀帐'):
            captain = {'serial_id': serial, 'sword_id': sid,
                       'name': name}
        rewards = youzu_log._payload_resource_rewards(body)
        base = rewards.copy()
        seasonal = youzu_log._payload_resource_rewards({'reward': body.get('season_reward')})
        for name, amount in seasonal.items():
            rewards[name] = rewards.get(name, 0) + amount
        # 国服 B1 两次结算与画面比对。未知结果不能用小判数量推断。
        raw = body.get('success')
        code = int(raw) if str(raw) in ('0', '1', '2') else None
        identity = json.dumps([ts, team, field], separators=(',', ':'))
        receipts.append({'ts': ts, 'event_type': 'expedition.settled', 'payload': {
            'team_no': team, 'era': (field - 1) // 4 + 1, 'slot': (field - 1) % 4 + 1,
            'map_code': f"{'ABCDE'[(field - 1) // 4]}{(field - 1) % 4 + 1}",
            'return_roster': _return_roster(party),
            'success_code': code, 'result': {1: '成功', 2: '大成功'}.get(code, 'unknown'),
            'base_rewards': base, 'season_rewards': seasonal,
            'captain': captain, 'rewards': rewards, 'rewards_status': 'confirmed',
            'evidence_source': 'youzu_log', 'endpoint': '/conquest/complete',
            'receipt_key': hashlib.sha256(identity.encode()).hexdigest(),
        }})
    return receipts


def merge_visual(conn, ts, obs, run_id, script):
    """Game settlement arrived first. Keep one record with both observations."""
    if not all(obs.get(k) for k in ('team_no', 'era', 'slot')):
        return None
    rows = conn.execute(
        "SELECT id, payload FROM events WHERE event_type='expedition.settled' "
        "AND script='youzu_log' AND ts BETWEEN ? AND ?", (ts - 90, ts + 90))
    matches = []
    for row in rows:
        p = json.loads(row['payload'])
        if p.get('receipt_key') and all(p.get(k) == obs[k] for k in ('team_no', 'era', 'slot')):
            matches.append((row['id'], p))
    if len(matches) != 1:
        return None
    event_id, p = matches[0]
    if not p.get('ocr_evidence'):
        p['ocr_evidence'] = obs
        p.setdefault('execution_script', script)
        conn.execute("UPDATE events SET payload=?, run_id=coalesce(run_id, ?) WHERE id=?",
                     (json.dumps(p, ensure_ascii=False), run_id, event_id))
    return event_id


def corroborate_income(attrs, payloads):
    """同一趟、同一资源以同步数为准，画面读错数量或重复翻页也只算一次。"""
    games, observations = {}, []
    for row in attrs:
        p = payloads.get(row['event_id'], {})
        if not p.get('team_no'):
            continue
        key = p['team_no'], row['resource']
        if p.get('source') == 'youzu_log.conquest/complete' and p.get('receipt_key'):
            games.setdefault(key, []).append(row)
        elif p.get('source') == 'expedition.settlement':
            observations.append((key, row, p))
    for key, obs, evidence in observations:
        matches = [game for game in games.get(key, ())
                   if abs(obs['ts'] - game['ts']) <= 90 and
                   all(not evidence.get(k) or evidence[k] == payloads[game['event_id']].get(k)
                       for k in ('era', 'slot'))]
        if len(matches) == 1:
            game = matches[0]
            game.setdefault('evidence_ids', [game['event_id']]).append(obs['event_id'])
            game['run_id'] = game.get('run_id') or obs['run_id']
            game['execution_script'] = obs['script']
            yield obs['event_id']


def trip_samples(store, start, end):
    """按收取时间列国服实收。只将可核对的本次派遣用于气力分析。"""
    rows = store._conn().execute(
        "SELECT ts, event_type, payload FROM events WHERE ts BETWEEN ? AND ? "
        "AND event_type IN ('expedition.dispatched','expedition.settled') ORDER BY ts,id",
        (start - 48 * 3600, end))
    pending, seen = {}, set()
    for row in rows:
        p = json.loads(row['payload'])
        team, ts = p.get('team_no'), row['ts']
        if row['event_type'] == 'expedition.dispatched':
            pending[team] = p
            continue
        key = p.get('receipt_key')
        if not key:
            # 只有画面结算也要结束这次派遣，避免借给后来手动派出的同队。
            pending.pop(team, None)
            continue
        if key in seen:
            continue
        seen.add(key)
        dispatch = pending.pop(team, {})
        if ts < start:
            continue
        departure = dispatch.get('departure') or {}
        members = departure.get('members') or []
        roster = {str(m['slot']): m['serial_id'] for m in members}
        duration = (dispatch.get('duration_min') or 0) * 60
        elapsed = ts - (dispatch.get('confirmed_at') or 0)
        # 延迟到足以再跑一趟、换人、缺少出发记录，都只计收入。
        paired = bool(roster and roster == p.get('return_roster')
                      and dispatch.get('map_code') == p.get('map_code')
                      and 0 < duration <= elapsed < 2 * duration)
        result = p.get('result', 'unknown')
        yield dict(receipt_key=key, team_no=team, map_code=p.get('map_code'),
                   settled_at=ts, result=result, rewards=p.get('rewards', {}),
                   season_rewards=p.get('season_rewards'), departure=departure if paired else None,
                   usable=paired and result in ('成功', '大成功')
                   and all(m.get('fatigue') is not None for m in members))


def link_execution(receipts, store):
    """Attach current collection facts to their run without inserting a second receipt."""
    run_id, script = store.runtime_context()
    if not run_id or not receipts:
        return
    keys = {receipt['payload']['receipt_key'] for receipt in receipts}
    conn = store._conn()
    with conn:
        for row in conn.execute(
                "SELECT id, run_id, payload FROM events WHERE event_type='expedition.settled' "
                "AND script='youzu_log' AND ts BETWEEN ? AND ?",
                (min(r['ts'] for r in receipts), max(r['ts'] for r in receipts))).fetchall():
            payload = json.loads(row['payload'])
            if payload.get('receipt_key') not in keys or row['run_id'] not in (None, run_id):
                continue
            payload['execution_script'] = script or 'expedition'
            conn.execute("UPDATE events SET run_id=?, payload=? WHERE id=?",
                         (run_id, json.dumps(payload, ensure_ascii=False), row['id']))
