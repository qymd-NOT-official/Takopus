"""国服小判远征的归来断点。只跟随本次实际出发的队伍。"""
import time

from touken import player_control
from touken.flow_control import FlowAborted
from . import scheduler, workflow, workflow_waits
from .task_parameters import expedition_routes

ID = "builtin-koban-return"
NAME = "秘宝小判远征"


class _PlayerHeld(Exception):
    pass


def departures(routes, before, counts, end):
    """记录由共用派遣流程确认并写入。旧记录或同队另一次派遣不算；过线末趟仍收录只收。"""
    records = scheduler.expedition_records()
    pending = []
    for route in routes:
        team = route["team_no"]
        row = records.get(str(team)) or {}
        if row == before.get(str(team)) or row.get("map_code") != route["map_code"]:
            continue
        try:
            stamp = row["dispatched_at"]
            started = time.mktime(time.strptime(stamp, "%Y-%m-%d %H:%M:%S"))
            minutes = int(row["duration_min"])
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
        due = started + minutes * 60 + 5
        if minutes > 0:
            pending.append(dict(team=team, code=route["map_code"], stamp=stamp,
                                due=due, left=0 if due >= end else counts[team]))
    return pending


def wait(goal, pending, *, partial=None):
    if not pending:
        return
    wake = min(r["due"] for r in pending)
    label = time.strftime("%m/%d %H:%M", time.localtime(wake))
    yield f"[小判远征] 预计 {label} 收取，等待期间可做其他事"
    resume = dict(reason="koban", goal=goal, pending=pending)
    if partial:
        resume["partial"] = partial
    raise workflow.WorkflowPaused(wake, resume)


def resume(config_path, params, make_agent):
    state = params["workflow_resume"]
    pending = yield from collect_due(state, lambda: make_agent(config_path), time.time())
    yield from wait(state["goal"], pending)
    yield "[小判远征] 本次收派结束"


def collect_due(state, get_agent, now):
    """执行一次到期核对，返回仍待收的班次。调用方决定继续练级还是交回计时器。"""
    from .koban_outlook import dispatch_stream

    goal = state["goal"]
    if now >= goal["end"]:
        yield "[小判远征] 秘宝已结束，只收取已派出的归来奖励，不再续派"
    records = scheduler.expedition_records()
    ready, later = [], []
    for item in state["pending"]:
        record = records.get(str(item["team"]))
        if record and (record.get("dispatched_at") != item["stamp"] or record.get("map_code") != item["code"]):
            yield f"[小判远征] 部队{item['team']}已另行派遣，尊重新安排"
            continue
        (ready if item["due"] <= now else later).append(item)
    if not ready or player_control.held():
        return ready + later
    agent = get_agent()
    agent.device.screenshot(force=True)
    if player_control.held():
        return ready + later
    if not agent._collect_at_home():
        raise FlowAborted("不在本丸，已停止本次小判远征续派")
    agent.current_location = "本丸"
    values = {}
    counts = {}
    for item in ready:
        team = item["team"]
        if item["left"] > 0 and now < goal["end"]:
            values[f"enabled_{team}"] = True
            values[f"map_{team}"] = item["code"]
            counts[team] = item["left"] - 1
    reserved = {t for t in goal.get("reservations", ()) if type(t) is int}
    owned = scheduler.managed_teams() | workflow_waits.waiting_teams() | reserved
    routes = expedition_routes(values, scheduler.find_map, owned)
    # 末趟也走同一收取流程。复算可以少派，不能增加队伍、更改地图。
    original_collect = agent.collect_expedition_stream

    def guarded_collect(*args, **kwargs):
        if player_control.held():
            raise _PlayerHeld
        return (yield from original_collect(*args, **kwargs))

    agent.collect_expedition_stream = guarded_collect
    try:
        result = yield from dispatch_stream(agent, routes, goal, returning=True)
    except _PlayerHeld:
        return ready + later
    finally:
        agent.collect_expedition_stream = original_collect
    if not result.ok:
        raise FlowAborted("小判远征未完成，停止续派")
    later.extend(departures(routes, records, counts, goal["end"]))
    if agent.current_location != "本丸":
        yield from agent.navigate_to_stream("本丸")
    return later
