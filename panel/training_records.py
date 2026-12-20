"""国服点名练级的游戏内记录。按本丸记住自己写过的内容，玩家编辑后不覆盖。"""
from hashlib import sha256
import json
import time

from touken import player_control
from touken.daily_scope import day_key
from touken.expedition_sakura import SHELL, fresh_body_stream, latest_party, record_body, team_snapshot
from touken.flow_control import FlowAborted
from touken.game_state import available_events, successful_body
from touken.runtime_paths import STATE_DIR

_FILE = STATE_DIR / "training_records.json"
_SLOTS = "123456"


def _scope(agent):
    for e in reversed(available_events(agent.device)):
        if e.get("endpoint") == "/login/start" and e.get("direction") == "S->C":
            return day_key(successful_body(e), 0)
    return None


def _read():
    try:
        rows = json.loads(_FILE.read_text(encoding="utf8"))
        return rows if isinstance(rows, dict) else {}
    except (ValueError, OSError):
        return {}


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _stamp(record):
    # 同一条记录在保存结果中会多出空御守字段。
    return _digest([record.get("preset_name"), {
        k: {f: str(v) for f, v in row.items() if v is not None}
        for k, row in record["party"].items()}])


def _record(body, n):
    if type(n) is not int or n not in range(2, 6):
        return None
    rec = (body.get("preset") or {}).get(str(n)) or {}
    party = rec.get("party") or {}
    if (str(rec.get("preset_no")) == str(n) and set(party) == set(_SLOTS)
            and all(isinstance(row, dict) and "serial_id" in row for row in party.values())):
        return rec
    return None


def _ids(rows):
    return {k: str(r["serial_id"]) if r.get("serial_id") else None for k, r in rows.items()}


def _snapshot(body, order):
    # 按这六个位置投影当前装备；缺成员时不能把旧记录当作可用。
    slots = {k: {"serial_id": sid} for k, sid in order.items()}
    return team_snapshot({**body, "party": {"1": {"status": 1, "slot": slots}}}, 1)


def _matches(record, snapshot):
    for k, expected in snapshot.items():
        actual = record["party"][k]
        for field, value in expected.items():
            if field.startswith("artifact") and field not in actual:
                continue
            if (str(actual[field]) if actual.get(field) else None) != value:
                return False
    return True


def remember(scope, n, record, snapshot):
    if not scope or not record or not _matches(record, snapshot) or not any(_ids(snapshot).values()):
        raise FlowAborted("未核对到刚保存的部队记录，停止换队")
    data = _read()
    data[f"{scope}:{n}"] = [_stamp(record), _digest(snapshot)]
    _FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = _FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf8")
    tmp.replace(_FILE)


def _usable(body, n, scope):
    rec = _record(body, n)
    if not rec or not scope:
        return False
    if all(not any(v is not None for v in row.values()) for row in rec["party"].values()):
        return True
    saved = _read().get(f"{scope}:{n}")
    return isinstance(saved, list) and len(saved) == 2 and saved[0] == _stamp(rec)


def _compatible(body, n, scope, team, order):
    if not _usable(body, n, scope):
        return False
    rec = _record(body, n)
    if _ids(rec["party"]) != order or not any(order.values()):
        return False
    taken = {str(r.get("serial_id")) for t, p in body["party"].items() if str(t) != str(team)
             for r in p["slot"].values() if r.get("serial_id")}
    if taken.intersection(order.values()):
        return False
    try:
        now = _snapshot(body, order)
    except (KeyError, ValueError, TypeError):
        return False
    return _matches(rec, now) and _read().get(f"{scope}:{n}") == [_stamp(rec), _digest(now)]


def choose(body, scope, numbers, plan):
    allowed = sorted({n for n in numbers if _usable(body, n, scope)})
    if not allowed:
        return None
    backup = allowed.pop(0) if len(allowed) > 1 else None
    order = plan["after"]
    options = []
    for n in allowed:
        old = _ids(_record(body, n)["party"])
        empty = not any(old.values())
        diff = [k for k in order if old[k] != order[k]]
        # 部分复用只允许换一号位，且旧队长必须闲置，不从其他部队调人。
        near = (plan.get("rebuild") and diff == ["1"] and old["1"]
                and old["1"] not in plan["before"].values() and old["1"] != old["2"])
        load = (not diff or near) and _compatible(body, n, scope, plan["team"], old)
        rank = (len(diff) if load else 2 if empty else 3, -n)
        options.append((rank, n, old if load else None))
    _, slot, via = min(options)
    return dict(scope=scope, slot=slot, backup=backup, via=via)


def _save(agent, body, plan, n, side):
    scope = plan["quick"]["scope"]
    if not _usable(body, n, scope) or player_control.held():
        raise FlowAborted("部队记录已变化或玩家已接手，未写入")
    snapshot = team_snapshot(body, plan["team"])
    if _ids(snapshot) != plan[side] or not (yield from agent._select_team_confirmed(plan["team"])):
        raise FlowAborted("未确认要记录的队伍")
    start = int(time.time())
    if not agent._save_team_record(SHELL, n):
        raise FlowAborted(f"未确认记录{n}保存结果，不重复写入")
    saved = record_body(agent, body, start)
    remember(scope, n, _record(saved, n), snapshot)
    yield f"[带练] 已保存并核对记录{n}"


def configure(agent, plan, numbers, body):
    scope = _scope(agent)
    quick = choose(body, scope, numbers, plan)
    if not quick:
        yield "[带练] 没有空位或可核对的自存记录，按原流程编队"
        return
    plan["quick"] = quick
    n = quick["backup"]
    if n and plan["changes"] and not _compatible(body, n, scope, plan["team"], plan["before"]):
        yield from _save(agent, body, plan, n, "before")


def refresh(agent, team):
    yield from agent.navigate_to_stream("本丸")
    if agent.current_location != "本丸":
        raise FlowAborted("未回到本丸核对部队记录")
    body = yield from fresh_body_stream(agent, team)
    if not body:
        raise FlowAborted("未同步最新编队和装备")
    return body


def save_training(agent, plan):
    quick = plan["quick"]
    if quick["via"] == plan["after"]:
        return
    body = yield from refresh(agent, plan["team"])
    if quick["scope"] != _scope(agent) or not _usable(body, quick["slot"], quick["scope"]):
        yield "[带练] 记录已变化，保留玩家内容"
        return
    yield from _save(agent, body, plan, quick["slot"], "after")


def _soldiers(body, sid):
    row = body["sword"][sid]
    return [str(item["soldier"]) for pos in "123"
            if (item := body.get("equip", {}).get(str(row.get("equip_serial_id" + pos))))
            and "soldier" in item]


def load(agent, plan, n, order, body):
    scope = plan["quick"]["scope"]
    team = plan["team"]
    if (not n or player_control.held() or _scope(agent) != scope
            or not _compatible(body, n, scope, team, order)):
        return False
    if not (yield from agent._select_team_confirmed(team)):
        raise FlowAborted("使用记录前未确认目标部队")
    expected = _snapshot(body, order)
    start = int(time.time())
    if not agent._load_team_record_confirmed(SHELL, n):
        raise FlowAborted(f"未确认记录{n}的使用结果，停止换队")
    live = latest_party(available_events(agent.device), start)
    if not live:
        live = yield from refresh(agent, team)
    if team_snapshot(live, team) != expected:
        raise FlowAborted(f"记录{n}换队后成员或装备不符，停止换队")
    yield f"[带练] 已使用记录{n}，已核对队员、刀装种类和品级"
    for slot, sid in order.items():
        if sid:
            before, after = _soldiers(body, sid), _soldiers(live, sid)
            if before and after and before != after:
                yield f"[带练] {slot}号位同款刀装重新分配，兵力 {'、'.join(before)} → {'、'.join(after)}"
    return True
