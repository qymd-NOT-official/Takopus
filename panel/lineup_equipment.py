"""编队时分配现有库存。预览读本地档案，开工按游戏现状重算。"""
from contextlib import closing
import json
import sqlite3

from touken.battlefield import Battlefield
from touken.expedition_sakura import fresh_body_stream
from touken.flow_control import FlowAborted
from touken.lineup_gear import plan_gear
from touken.runtime_paths import LOG_DIR


def archived_equipment(state, path=None):
    # 出阵快照通常只含在队成员，不能把它当成完整库存。
    if not state.get("complete_at"):
        return None
    path = path or LOG_DIR / "telemetry.db"
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=.05)) as db:
            rows = db.execute(
                "SELECT payload FROM events WHERE script='youzu_log' AND event_type='game_assets.captured' "
                "AND ts=? ORDER BY id DESC", (state["complete_at"],))
            for payload, in rows:
                snapshot = json.loads(payload)
                if {str(m["serial_id"]) for m in snapshot["sword"]} == set(state["swords"]):
                    return snapshot["equip"]
    except (sqlite3.Error, ValueError, TypeError, KeyError):
        pass
    return None


def preview(state, stock, entry, order, targets, horses):
    if stock is None:
        return (0, 0), "库存待同步，开工时核对空格", []
    actions, missing, notes = plan_gear(state["swords"], stock, order, targets,
                                  Battlefield.from_event(entry), horses=horses)
    fills = sum(bool(a.position) for a in actions)
    mounts = len(actions) - fills
    note = f"补 {fills} 件刀装" if fills else "保留现有刀装"
    if mounts:
        note += f"，配 {mounts} 匹空闲马"
    if missing:
        notes.append("待核对 · " + "、".join(missing))
        note += f"，另有 {len(missing)} 格待核对"
    return (len(missing), fills), note, notes


def prepare(agent, plan, body, entry, targets=(), *, horses=False):
    """仅在换人完成且六个位置核对通过后执行。临时调入者离队也保留新装备。"""
    from touken.flows.formation_accessory import equip_preset_accessory_stream
    from touken.flows.formation_troops import equip_preset_troop_stream
    from .activity_automation import _at_home, _lineup, _verify

    team = plan["team"]
    order = [plan["after"][key] for key in "123456" if plan["after"][key]]
    field = Battlefield.from_event(entry)

    def assess(snapshot):
        return plan_gear(snapshot["sword"], snapshot["equip"].values(), order, targets,
                         field, horses=horses)

    if not isinstance(body.get("equip"), dict):
        yield "[整备] 库存未同步，出阵时只检查空位"
        return
    actions, missing, _ = assess(body)
    if not actions and not missing:
        yield "[整备] 沿用现有装备"
        return
    if plan["changes"]:
        yield from agent.navigate_to_stream("本丸")
        if agent.current_location != "本丸":
            raise FlowAborted("临时编队后未回到本丸，暂停整备")
        body = yield from fresh_body_stream(agent, team)
        if (not body or not _at_home(body, team) or _lineup(body, team) != plan["after"]
                or not isinstance(body.get("equip"), dict)):
            raise FlowAborted("换人后未确认编队与库存，未出阵")
        actions, missing, _ = assess(body)
    if missing:
        raise FlowAborted("库存或空位未确认，未出阵：" + "、".join(missing))
    if not actions:
        return
    if not (yield from agent._select_team_confirmed(team)):
        raise FlowAborted("未确认整备部队，未换装")
    for action in sorted(actions, key=lambda a: (a.position == 0, a.slot, a.position)):
        if action.position:
            done = yield from equip_preset_troop_stream(
                agent, action.slot, action.position, action.name, team, empty_only=True)
        else:
            done = yield from equip_preset_accessory_stream(
                agent, action.slot, "horse", action.name, team, free_only=True)
        if not done:
            raise FlowAborted(f"{action.slot}位未确认{action.name}，停止整备，未出阵")
    if not _verify(agent, team, plan["after"]):
        raise FlowAborted("整备后部队已变化，未出阵")
