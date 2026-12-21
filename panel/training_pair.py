"""1-4 双人试排。远战只能争誉，每圈仍要复核气力。"""
from touken.battlefield import Battlefield
from touken.lineup_gear import _assets, plan_gear


def assess(swords, stock, learner, guard, entry, horses):
    if (guard["name"] in {"白山吉光", "七星剑", "丙子椒林剑"} or not stock or (entry["chapter"], entry["map_no"]) != (1, 4)
            or guard["fatigue"] < 50 or guard["name"] == learner["name"]
            or guard["level"] < (35 if guard["form"] == "kiwame" else 50)):
        return None
    field = Battlefield.from_event(entry)
    order = [learner["serial"], guard["serial"]]
    actions, missing, notes = plan_gear(swords, stock, order, order[:1], field, horses=horses)
    if missing:
        return None
    names, _ = _assets(swords, stock)
    planned = {(a.slot, a.position): a.name for a in actions}
    shots = [0, 0]
    for i, sid in enumerate(order):
        for pos in (1, 2, 3):
            item = swords[sid].get(f"equip_serial_id{pos}")
            name = planned.get((i + 1, pos)) or names.get(str(item))
            if item not in (None, "0", 0, "") and not name:
                return None
            kind = name.split("·")[0] if name else ""
            if kind in ("弓兵", "投石兵", "铳兵") and field.ranged(kind):
                shots[i] += 1
    if shots[0] or shots[1] < 2:
        return None
    return shots[1], notes


def guard_row(slot, guard, candidates):
    def describe(m):
        return dict(id=m["serial"], label=m["label"], level=m["level"], fatigue=m["fatigue"])
    return dict(slot=slot, current=describe(guard), candidates=[describe(m) for m in candidates])


def recommend(swords, members, stock, teams, eligible, learner, entry, horses, gear_details,
              *, pinned=None, menu=None):
    sid = learner["serial"]
    options = []
    for number, party in teams.items():
        team = int(number)
        if not eligible(team) or party.get("home") is not True or set(party["slots"]) != set("123456"):
            continue
        before = [str(party["slots"][k]) if party["slots"][k] else None for k in "123456"]
        existing = [s for s in before if s]
        if len(set(existing)) != len(existing) or before != existing + [None] * (6 - len(existing)):
            continue
        for escort in existing:
            guard = members.get(escort)
            if not guard:
                continue
            after = [sid, escort, None, None, None, None]
            if before != after and (team == 1 or len(existing) != 6 or any(s not in members for s in existing)):
                continue
            # 有成熟地图可刷时不把高练度整队拆去低级图。
            if before != after and (learner["form"] != "normal" or learner["level"] >= 25):
                continue
            result = assess(swords, stock, learner, guard, entry, horses)
            if result:
                shots, notes = result
                score = (before != after, before[1] != escort, -shots, -guard["fatigue"], -guard["level"], team)
                options.append((score, before, after, guard, shots, notes))
    ranked = sorted(options, key=lambda v: v[0])
    best = next((o for o in ranked if pinned is None or o[3]["serial"] == pinned), None)
    if not best:
        return None
    score, before, after, guard, shots, notes = best
    if menu is not None:
        candidates = [o[3] for o in ranked if o[0][-1] == score[-1] and o[3] != guard]
        menu.update(team=score[-1], pair=True, rows=[guard_row(2, guard, candidates)])
    if gear_details is not None:
        gear_details.extend(notes)
    params = dict(team_no=score[-1], chapter=1, map_no=4, rotate_captain=False, auto_march=False,
                  retreat_before_boss=True, repair_on_injury="stop", repair_threshold="light",
                  stop_on_fatigue=True, training_party=dict(before=before, after=after, targets=[sid],
                                                         pair=True, horses=horses))
    return params, [
        f"双人带练 · 1位{learner['label']}当队长回气，2位{guard['label']}带 {shots} 件远战刀装争誉",
        "沿用原队" if before == after else "临时解散本队，重编两振，结束后还原六振。新补的刀装保留。",
        "王点前撤退。每圈出发前复核，护卫掉花、刀装不足两件、队员重疲劳或轻伤就停。誉不保证，请确认检非违使情况。"]
