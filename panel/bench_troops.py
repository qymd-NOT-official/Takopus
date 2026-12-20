"""按本次委托许可、在换人之前解除队外刀装。游戏只提供整批选项。"""
from collections import Counter
from hashlib import sha256
import json
import time

from touken import youzu_log
from touken.battlefield import Battlefield
from touken.client_equipment import EQUIPMENT_NAMES
from touken.flow_control import FlowAborted
from touken.game_state import available_events, successful_body
from touken.lineup_gear import plan_gear

_KEYS = ("equip_serial_id1", "equip_serial_id2", "equip_serial_id3")
_OTHER = ("horse_serial_id", "item_id", "artifact_serial_id1", "artifact_serial_id2")
_EMPTY = (None, "", 0, "0")


def _assigned(teams):
    if set(teams) != set("12345"):
        return None
    result = set()
    for slots in teams.values():
        if not slots or set(slots) != set("123456"):
            return None
        for sid in slots.values():
            if sid not in _EMPTY:
                if str(sid) in result:
                    return None
                result.add(str(sid))
    return result


def _released(swords, teams, stock, order):
    assigned = _assigned(teams)
    if assigned is None or not assigned <= swords.keys():
        return None
    assets = {str(r["serial_id"]): str(r["equip_id"]) for r in stock}
    released, manifest, counts = swords.copy(), [], Counter()
    for sid, row in swords.items():
        if sid in assigned:
            continue
        if not all(k in row for k in _KEYS):
            return None
        for key in _KEYS:
            if row[key] in _EMPTY:
                continue
            item = str(row[key])
            # 不先卸下即将上阵的目标刀，也不把未校准品级当作普通特上。
            if sid in order or item not in assets or not assets[item].isdecimal():
                return None
            kind, name = EQUIPMENT_NAMES.get(int(assets[item]), (None, None))
            if kind != "troop":
                return None
            counts[name] += 1
            manifest.append((sid, key, item, assets[item]))
            if released[sid] is row:
                released[sid] = dict(row)
            released[sid][key] = None
    if not manifest:
        return None
    digest = sha256(json.dumps(sorted(manifest)).encode()).hexdigest()
    names = "、".join(f"{name}×{count}" for name, count in sorted(counts.items()))
    return released, dict(key=digest, swords=len({m[0] for m in manifest}), count=len(manifest), names=names)


def option(swords, teams, stock, order, targets, entry, horses):
    if not stock:
        return None
    field = Battlefield.from_event(entry)
    if not plan_gear(swords, stock, order, targets, field, horses=horses)[1]:
        return None
    result = _released(swords, teams, stock, order)
    if not result:
        return None
    released, summary = result
    _, missing, notes = plan_gear(released, stock, order, targets, field, horses=horses)
    if missing:
        return None
    return summary, notes


def verified(before, after, teams):
    expected = _released(before["sword"], teams, before["equip"].values(), ())
    if (not expected or not after or before["party"] != after.get("party")
            or set(before["equip"]) != set(after.get("equip", {}))
            or set(before["sword"]) != set(after.get("sword", {}))):
        return False
    return all(all(row.get(k) == after["sword"][sid].get(k) and (k not in row or k in after["sword"][sid])
                   for k in _KEYS + _OTHER) for sid, row in expected[0].items())


def recover(agent, body, teams, order, request, entry):
    from touken.flows.bench_troops import choose_scope, submit_scope

    if not isinstance(body.get("equip"), dict):
        return body
    stock = list(body["equip"].values())
    choice = option(body["sword"], teams, stock, order, request["targets"], entry, request["horses"])
    if not choice:
        return body
    summary, _ = choice
    if summary["key"] != request["release"]:
        raise FlowAborted("队外装备与预览不同，未解除，请重新预览")
    yield f"[整备] 库存不足，解除部队以外 {summary['swords']} 振的 {summary['count']} 件刀装"
    choose_scope(agent.device)
    start = time.time() - 1
    submit_scope(agent.device)
    for _ in range(4):
        for e in reversed(available_events(agent.device)):
            if (e.get("endpoint") != "/equip/removetype" or e.get("direction") != "S->C"
                    or (youzu_log._event_epoch(e) or 0) < start):
                continue
            after = successful_body(e)
            if not verified(body, after, teams):
                raise FlowAborted("队外刀装解除结果未核对通过，停止整备，不重复提交")
            yield f"[整备] 已核对五队及其他装备，收回 {summary['count']} 件刀装"
            return after
        time.sleep(1)
    raise FlowAborted("未收到解除结果，不重复提交")
