"""国服高章路线比较，仅用于规划页。攻略依据和适用范围见 docs/strategy/training-routes.md。"""
from touken import game_sword_archive
from touken.team_state import injury_reaches_threshold
from .activity_automation import _number
from . import training_drops, training_plan

# 只列攻略明确提到的目标。道中未细分到格，提前撤退时不拿它算收益。
ROAD = {
    "7-1": ["后藤藤四郎", "信浓藤四郎", "博多藤四郎", "包丁藤四郎", "浦岛虎彻"],
    "7-2": ["笼手切江", "浦岛虎彻"],
    "7-3": ["笼手切江", "物吉贞宗", "小乌丸", "大典太光世", "大包平"],
    "7-4": ["千子村正", "龟甲贞宗", "骚速剑"],
    "8-2": ["千子村正"],
}
BOSS = {
    "6-2": ["明石国行"], "6-4": ["长曾祢虎彻", "日本号"],
    "7-1": ["物吉贞宗"], "7-2": ["太鼓钟贞宗"], "7-3": ["龟甲贞宗"],
    "7-4": ["数珠丸恒次"], "8-1": ["小龙景光"], "8-2": ["日向正宗"], "8-4": ["泛尘"],
}


def scout_line(total):
    if total is None:
        return None
    return "长线" if total < 320 else "中线" if total < 500 else "短线"


def compare(params):
    state = game_sword_archive.read_archive(None) or {}
    team = str(params["team_no"])
    party = ((state.get("formation") or {}).get("teams") or {}).get(team) or {}
    plan = params.get("training_party") or {}
    if plan.get("pair") or party.get("home") is False:
        return None
    slots = party.get("slots") or {}
    order = plan.get("after") or [slots.get(k) for k in "123456"]
    if len(order) != 6 or len(set(map(str, order))) != 6 or not all(order):
        return None
    members = []
    for serial in order:
        row = (state.get("swords") or {}).get(str(serial)) or {}
        member = training_plan._member(str(serial), row)
        if not member or member["level"] < 1 or member["injury"] == "生存未知":
            return None
        members.append(dict(kind=member["type"], form=member["form"], level=member["level"],
                            scout=_number(row.get("scout")), mood=member["fatigue"],
                            injury=member["injury"]))
    return assess(members, params, planned=bool(plan), inventory=training_drops.collection(state))


def assess(members, params, *, planned=False, inventory=None):
    key = f"{params['chapter']}-{params['map_no']}"
    retreat = params.get("retreat_before_boss") in (True, "1", "true", "on", "yes", 1)
    low = min(m["level"] for m in members)
    kinds = {m["kind"] for m in members}
    extreme = all(m["form"] == "kiwame" for m in members)
    short = extreme and kinds == {"短刀"}
    medium = extreme and kinds <= {"脇差", "胁差", "打刀"}
    heavy = extreme and kinds <= {"太刀", "大太刀"}
    counter = heavy and all(m["injury"] == "中伤" for m in members)
    night = all(m["kind"] == "短刀" and m["form"] == "normal" and m["level"] >= 80 for m in members)
    scouts = [m["scout"] for m in members]
    total = sum(scouts) if min(scouts) > 0 else None
    line = scout_line(total)
    flowers = sum(50 <= m["mood"] <= 100 for m in members)
    blocked = any(m["injury"] and injury_reaches_threshold(m["injury"], params.get("repair_threshold") or "light")
                  for m in members)
    caution = ("已到伤停线，先处理伤势。" if blocked else
               "有队员疲劳或气力不明，先核对状态。" if any(not 20 <= m["mood"] <= 100 for m in members)
               else "未全员飘花，先核对控花条件。" if flowers < 6 else "")
    rows = []

    def add(stage, title, match, why, *, boss=False, partial=False):
        road = [] if partial or (stage == "8-2" and retreat) else ROAD.get(stage, [])
        final = BOSS.get(stage, []) if boss and not retreat else []
        missing, copies, unknown = training_drops.priorities(road + final, inventory) if inventory else ([], [], [])

        def label(name):
            if name in missing:
                return name + "（刀帐未见）"
            if name in copies:
                return name + "（乱舞）"
            return name

        notes = [place + " " + "、".join(map(label, names))
                 for place, names in (("道中", road), ("王点", final)) if names]
        if unknown:
            notes.append("刀帐不全，未确认缺刀")
        rank = 2 if missing else 1 if copies else 0
        allowed = match and not caution and not (boss and retreat)
        if boss and retreat:
            why += " 当前王前撤退，王点收益不计。"
        rows.append(dict(stage=stage, title=title, fits=allowed, reason=why, manual=partial, drops=" · ".join(notes), rank=rank))

    add("7-1", "全图", (short or medium) and low >= 35,
        "六振极短或极打胁，最低 35 级。岔路多。", boss=True)
    if line == "长线":
        fit, why = night, "六振初姿短刀 80 级起。"
    elif line == "中线":
        fit = kinds <= {"短刀", "脇差", "胁差", "打刀"} and sum(m["kind"] == "短刀" and m["form"] == "kiwame" and m["level"] >= 50 for m in members) >= 5
        why = "至少五振 50 级极短，另核对第六振能否应付夜战。"
    elif line == "短线":
        fit = short and low >= (55 if retreat else 65)
        why = "六振极短，王前撤退看 55 级，进王看 65 级，战损较高。"
    else:
        fit, why = False, "侦察资料不全，先看编队页。"
    add("7-4", (line or "待分线") + (" · 王前撤退" if retreat else " · 进王"), fit,
        why + " 室内夜战，王点远战无效。", boss=not retreat)
    add("8-1", "王前撤退", (counter and low >= 40) or (medium and low >= 60),
        "极太、大太按 40 级碰瓷队参考，极打胁看 60 级。避开王点的高防苦无。")
    add("8-2", "不过桥", extreme and kinds <= {"短刀", "脇差", "胁差", "打刀", "太刀", "大太刀"} and low >= 35,
        "极短、极打胁或极太大太队 35 级起。桥前打完就回，别等王前。", partial=True)
    add("8-2", "过桥进王", (counter and low >= 50) or (medium and low >= 70) or (short and low >= 80),
        "极太大太碰瓷队 50 级、极打胁 70 级或极短 80 级起。桥后防高速枪。", boss=True)
    add("7-2", "雨天进王", (counter and low >= 70) or ((short or medium) and low >= 80),
        "极太大太碰瓷队 70 级或极短、极打胁 80 级起。雨天铳兵不能开火，高练度也可能损失刀装。", boss=True)
    add("7-3", "王前撤退", heavy and low >= 50,
        "极太大太 50 级起，极短慎走。想捞龟甲贞宗需要进王。")
    add("8-3", "玉钢点前撤退", medium and low >= 60,
        "极打胁 60 级起，注意远战剥刀装。", partial=True)
    for stage in ("8-3", "8-4"):
        add(stage, "进王", counter and low >= 80, "极太大太碰瓷队 80 级起，注意刀装损失。" +
            ("分三张图，先确认当前进度。" if stage == "8-4" else ""), boss=True)
    if key in {"6-1", "6-2", "6-3", "6-4"}:
        add(key, "夜战", False, {"6-1": "岔路多，练级优先考虑其他地图。",
            "6-2": "短刀适合夜战，桥上经验偏低。捞明石国行要进王。",
            "6-3": "室内夜战，弓和投石不发动，马匹无效。",
            "6-4": "三段分别通关，第三段王点转白天。日本号看王点。"}[key], boss=key in ("6-2", "6-4"))
    rows.sort(key=lambda r: (r["stage"] != key, not r["fits"], -r["rank"] if r["fits"] else 0))
    return dict(team=params["team_no"], planned=planned, lowest=low, flowers=flowers,
                scout=total, line=line, caution=caution, rows=rows, selected=key)
