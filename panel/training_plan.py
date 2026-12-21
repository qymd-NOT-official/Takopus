"""点名练级。先试排，开工只核对预览中的成员，不另找替身。"""
from itertools import combinations
import time

from touken import event_briefing, game_sword_archive, sword_archive, sword_db, youzu_log
from touken.battlefield import Battlefield, LEVELS
from touken.carry_advice import guard_assessment
from touken.expedition_sakura import fresh_body_stream
from touken.flow_control import FlowAborted

from . import activity_automation as loan, bench_troops, lineup_equipment, scheduler, training_pair
from .activity_automation import _number


def _member(serial, row):
    found = sword_db.find_game_sword(_number(row.get("sword_id")))
    level = _number(row.get("level"))
    if not found or not level:
        return None
    _, info, form = found
    name = info.get("name_zh") or info["name"]
    hp, maximum = _number(row.get("hp"), -1), _number(row.get("hp_max"))
    injury = youzu_log.injury_tier(hp, maximum) if maximum and 0 <= hp <= maximum else "生存未知"
    return dict(serial=serial, name=name, type=info["type"], form=form, level=level,
                label=name + ("·极" if form == "kiwame" else ""), injury=injury,
                fatigue=_number(row.get("fatigue"), -1))


def _issue(m):
    if m["injury"]:
        return m["injury"]
    if not 0 <= m["fatigue"] <= 100:
        return "气力未知"
    if m["fatigue"] < 20:
        return "疲劳"
    return ""


def _teams(state):
    return (state.get("formation") or {}).get("teams", {})


def _positions(teams):
    return {str(s): (int(t), k) for t, team in teams.items() for k, s in team["slots"].items() if s}


def targets():
    state = game_sword_archive.read_archive(None) or {}
    positions = _positions(_teams(state))
    rows = []
    for sid, row in state.get("swords", {}).items():
        m = _member(sid, row)
        if not m or m["level"] >= 99:
            continue
        team, slot = positions.get(sid, (0, ""))
        rows.append(dict(id=sid, label=m["label"], level=m["level"], team=team,
                         slot=slot, issue=_issue(m), ranbu=_number(row.get("ranbu_level"))))
    return sorted(rows, key=lambda r: (bool(r["issue"]), not r["team"], r["level"], r["id"]))


def _maps():
    # 先比较常用的昼战尾图，不把夜战、分段图或高速枪当成通用练级场。
    return sorted((e for e in event_briefing.load_guide()["entries"]
                   if e.get("kind") == "map" and e["chapter"] <= 5 and e["map_no"] == 4
                   and not e.get("enemy_fast_spear")), key=lambda e: (-e["battlefield"]["difficulty"], e["chapter"]))


def _fits(entry, learners, escorts):
    field = Battlefield.from_event(entry)
    # 初姿新刀最多低于本图一档。极化低难图沿用带练参谋的首档参考。
    lower = LEVELS[max(1, field.difficulty - 1)]
    if field.difficulty > 1 and any(m["level"] < lower.get(m["form"], 35) for m in learners):
        return None
    guards, _, grades, flowers, limit = guard_assessment(field, escorts)
    if len(guards) != len(escorts) or len(learners) > limit:
        return None
    return grades, flowers


def recommend(ids, reserved, *, auto_equip=True, horses=False, gear_details=None, release=None,
              pinned_team=None, pinned_chapter=None):
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 3
            or not all(isinstance(s, str) and s.isdecimal() for s in ids) or len(set(ids)) != len(ids)):
        raise ValueError("请选择一到三振不同的刀")
    state = game_sword_archive.read_archive(None) or {}
    teams = _teams(state)
    positions = _positions(teams)
    members = {s: m for s, row in state.get("swords", {}).items() if (m := _member(s, row))}
    learners = []
    for sid in ids:
        m = members.get(sid)
        if not m or m["level"] >= 99:
            raise ValueError("目标已满级或不在最新刀帐中，请重新选择")
        if _issue(m):
            raise ValueError(f"{m['label']}目前{_issue(m)}，请换一振或用原队练级")
        learners.append(m)
    if len({m["name"] for m in learners}) != len(learners):
        raise ValueError("同名刀不能一起编队，请只选其中一振")
    occupied = {positions[s][0] for s in ids if s in positions}
    if len(occupied) > 1:
        raise ValueError("目标分属不同部队，本次不跨队调人。请选择同一队或未编队的刀")
    excluded = set(reserved) | set(scheduler.managed_teams())
    if occupied & excluded:
        raise ValueError("目标所在部队已被其他安排占用，请调整本次委托")
    if pinned_team is not None:
        if type(pinned_team) is not int or pinned_team not in range(1, 6):
            raise ValueError("请选择有效的练级部队")
        if occupied and pinned_team not in occupied:
            raise ValueError(f"点名的刀在部队{min(occupied)}，不能跨队调到部队{pinned_team}。请改选部队或恢复推荐")
        if pinned_team in excluded:
            raise ValueError(f"部队{pinned_team}已被其他安排占用，请改选部队或恢复推荐")
        excluded.update(set(range(1, 6)) - {pinned_team})
    incoming = [s for s in ids if s not in positions]
    options = []
    maps = _maps()
    if pinned_chapter is not None:
        maps = [m for m in maps if type(pinned_chapter) is int and m["chapter"] == pinned_chapter]
        if not maps:
            raise ValueError("该地图暂不支持点名带练，请恢复推荐")
    stock = lineup_equipment.archived_equipment(state) if auto_equip else None
    low = next((m for m in maps if m["chapter"] == 1 and m["map_no"] == 4), None)
    if len(ids) == 1 and stock and low:
        pair = training_pair.recommend(
            state["swords"], {s: m for s, m in members.items() if not _issue(m)}, stock, teams,
            lambda t: t not in excluded and (not occupied or t in occupied),
            learners[0], low, horses, gear_details)
        if pair:
            return pair
    for number, party in teams.items():
        team = int(number)
        if team in excluded or (occupied and team not in occupied) or party.get("home") is not True:
            continue
        before = [str(party["slots"].get(k)) for k in "123456"]
        if len(set(before)) != 6 or any(s not in members or _issue(members[s]) for s in before):
            continue
        free = [i for i, s in enumerate(before) if s not in ids]
        for indices in combinations(reversed(free), len(incoming)):
            after = before.copy()
            for i, sid in zip(indices, incoming):
                after[i] = sid
            if len({members[s]["name"] for s in after}) != 6:
                continue
            escorts = [members[s] for s in after if s not in ids]
            for entry in maps:
                fit = _fits(entry, learners, escorts)
                if fit:
                    (shortage, fills), gear_summary, gear = lineup_equipment.preview(
                        state, stock, entry, after, ids, horses)
                    score = (shortage, -entry["battlefield"]["difficulty"], 0 in indices, fills,
                             -fit[1], -sum(m["level"] for m in escorts), team)
                    options.append((score, before, after, entry, escorts, fit[0], gear_summary, gear))
                    break
    if not options:
        if pinned_team is not None or pinned_chapter is not None:
            raise ValueError("指定条件下没有合适的队伍。请检查部队是否在家、伤势和护卫练度，或恢复推荐")
        raise ValueError("未找到在本丸、无伤且护卫够用的完整队伍。可少选一振，或清空点名沿用原队")
    score, before, after, entry, escorts, grades, gear_summary, gear = min(options, key=lambda x: x[0])
    team = score[-1]
    labels = {sid: members[sid]["label"] for sid in before + after}
    changes = [f"{i}位{labels[b]}换下{labels[a]}" for i, (a, b) in enumerate(zip(before, after), 1) if a != b]
    notes = ["想练 · " + "、".join(f"{m['label']} {m['level']}级" for m in learners),
             f"在前五章昼战尾图中按练度选难度{entry['battlefield']['difficulty']}，留{len(escorts)}振护卫（{grades}以上） · " +
             "、".join(m["label"] for m in escorts),
             ("临时换人 · " + "、".join(changes) + "，结束后归还") if changes else "沿用原队，无需换人",
             "请确认地图已开放、检非违使情况和刀装。点名练级不轮换队长，达到伤停条件就停。"]
    release_key = None
    if auto_equip:
        if score[0] and release is not None:
            choice = bench_troops.option(state["swords"], {k: v["slots"] for k, v in teams.items()},
                                         stock, after, ids, entry, horses)
            if choice:
                impact, proposed = choice
                release["option"] = impact
                if release.get("approved") == impact["key"]:
                    release_key = impact["key"]
                    gear = proposed
                    gear_summary = (f"库存仍不足时解除队外 {impact['swords']} 振的全部 {impact['count']} 件刀装"
                                    f"（{impact['names']}）")
        if gear_details is not None:
            gear_details.extend(gear)
        notes.append(f"整备 · {gear_summary}。按开工库存补空格，新装备留在刀上。")
    else:
        notes.append("合战场自动补装已关闭，沿用现有装备。")
    return dict(team_no=team, chapter=entry["chapter"], map_no=entry["map_no"],
                training_party=dict(before=before, after=after, targets=ids, horses=horses and auto_equip,
                                    release=release_key),
                rotate_captain=False, repair_on_injury="stop", stop_on_fatigue=True), notes


def run(agent, path, params, dispatch):
    team = int(params["team_no"])
    expected = params["training_party"]
    if team in scheduler.managed_teams() or loan._pending():
        raise FlowAborted("练级部队有排班或尚有编队待归还，请重新预览")
    body = yield from fresh_body_stream(agent, team)
    if not body or not loan._at_home(body, team):
        raise FlowAborted("未确认练级部队在本丸")
    parties = {k: loan._lineup(body, k) for k in body.get("party", {})}
    before = parties.get(str(team))
    after = dict(zip("123456", expected["after"], strict=True))
    pair = expected.get("pair") is True
    active = [sid for sid in after.values() if sid]
    if (not all(parties.values()) or not before or [before[k] for k in "123456"] != expected["before"]
            or len(set(active)) != (2 if pair else 6) or not set(expected["targets"]) <= set(active)
            or (pair and (expected["targets"] != active[:1] or expected["after"] != active + [None] * 4
                          or (before != after and (team == 1 or not all(before.values())))))
            or set(active) & loan._other_members(parties, team)):
        raise FlowAborted("练级编队或占用情况已变化，保留当前安排")
    swords = body.get("sword") or {}
    live = {}
    for sid in (set(active) | set(before.values())) - {None}:
        member = _member(sid, swords.get(sid, {}))
        if not member or _issue(member) or (sid in expected["targets"] and member["level"] >= 99):
            raise FlowAborted("练级成员状态已变化，请重新预览")
        live[sid] = member
    targets = expected["targets"]
    entry = next((m for m in _maps() if (m["chapter"], m["map_no"]) ==
                  (params["chapter"], params["map_no"])), None)
    if (not entry or not _fits(entry, [live[s] for s in targets],
                               [live[s] for s in active if s not in targets])):
        raise FlowAborted("护卫状态已变化，暂不按旧方案带练")
    if pair:
        if not training_pair.assess(swords, list((body.get("equip") or {}).values()),
                                    live[active[0]], live[active[1]], entry, expected["horses"]):
            raise FlowAborted("双人带练的护卫或远战刀装已变化，未改队")
        if before != after:
            from touken.selection_identity import identity_unique
            events = loan.available_events(agent.device)
            since = time.time() - 300
            if not all(identity_unique(events, sid, since) for sid in set(before.values()) | set(active)):
                raise FlowAborted("双人带练无法逐振确认换入与归还身份，未改队")
    plan = loan.lineup_plan(team, before, after, swords, sword_archive.get_sword_archive(),
                       "练级", "按本次点名练级", rebuild=pair and before != after)
    if not plan:
        raise FlowAborted("无法核对换入或归还的刀剑身份，未出阵")

    if expected.get("release") and params.get("auto_equip", True) in (True, "true", "1", "yes", "on"):
        body = yield from bench_troops.recover(agent, body, parties, list(after.values()), expected, entry)

    if expected.get("records"):
        from . import training_records
        yield from training_records.configure(agent, plan, expected["records"], body)

    def sortie(script, host, settings, config_path):
        if settings.get("auto_equip", True) in (True, "true", "1", "yes", "on"):
            yield from lineup_equipment.prepare(host, plan, body, entry, targets,
                                                horses=expected.get("horses") is True)
        if plan.get("quick"):
            yield from training_records.save_training(host, plan)
        if not pair:
            return (yield from dispatch(host, config_path, settings))
        host._training_pair = active
        try:
            return (yield from dispatch(host, config_path, settings))
        finally:
            host._training_pair = None
    if plan.get("quick"):
        return (yield from loan.execute_lineup(agent, plan, sortie, "sortie", params, path, record_body=body))
    return (yield from loan.execute_lineup(agent, plan, sortie, "sortie", params, path))
