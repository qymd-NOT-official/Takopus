"""六振带练试排。经验档位只解释建议，不改变选队、借队或出阵资格。"""
from collections import Counter

from .battlefield import LEVELS


def _shortfall(field, row, target):
    if row.get("injury"):
        return "有伤"
    if row.get("fatigue") is None or not 0 <= row["fatigue"] <= 100:
        return "气力未知"
    if row["fatigue"] < 20:
        return "疲劳"
    effects = field.effects(row["type"])
    for effect in ("夜战削弱", "屋内打击降低"):
        if effect in effects:
            return effect
    threshold = target.get(row["form"])
    if threshold is None:
        return "形态缺少对应档位"
    if row["level"] < threshold:
        return "练度不足"
    return None


def carry_advice(field, members, *, fast_spear=False, check_kebi=False, history=False, current=False):
    """仅估当前六振中能留下的护卫数。老板按零输出算，不拿平均等级抵消短板。"""
    if not field.difficulty or not field.time or not field.place:
        return "战场难度、时间或场景不全，暂不估带练人数。"
    if len(members) != 6:
        return "候选不足六振，暂不估带练人数。"
    assessment = guard_assessment(field, members, fast_spear)
    if not assessment:
        return "没有更高一档的护卫参考等级，带练余力待实战确认。"
    guards, reasons, grades, flowering, limit = assessment
    count = len(guards)
    minimum = 6 - limit
    if current:
        gap = max(0, minimum - count)
        note = f"带练试算 · {count} 振可当护卫"
        if gap:
            note += f"，还差 {gap} 振"
        elif count == minimum:
            note += "，刚好够用，不建议再加人"
        else:
            note += f"，建议至少留 {minimum} 振，还可腾出 {count - minimum} 个位置"
        if reasons:
            note += "（" + "、".join(f"{n}振{r}" for r, n in reasons.items()) + "）"
        if fast_spear:
            note += "。有高速枪，先核对机动"
        if check_kebi:
            note += "。若已开检非违使，慎带低练刀"
        return note
    text = f"带练试算 · 难度{field.difficulty}，护卫按更高档（{grades}）估，候选中有{count}振符合"
    if reasons:
        text += "，另有" + "、".join(f"{n}振{reason}" for reason, n in reasons.items())
    text += "。"
    if history:
        return text + "人数以同阵容战报为准。"
    if fast_spear:
        text += "高速枪可能先手伤到老板，先核对机动。"
    elif field.difficulty >= 6:
        text += "高难图优先保留清场主力。"
    elif limit == 1:
        text += f"其中只有{flowering}振飘花，多带时清场余力不足。"
    elif limit == 2:
        text += "中难图不建议减到三振护卫。"
    if count < minimum:
        text += f"建议至少留{minimum}振护卫，还差{minimum-count}振，先不加老板。"
    else:
        text += f"建议留{minimum}振护卫，最多试带{limit}振老板。"
    if check_kebi:
        text += "若已开检非违使，不建议带低练刀。"
    return text


def guard_assessment(field, members, fast_spear=False):
    target = LEVELS.get(field.difficulty + 1)
    if not target:
        return None
    # 低难图只列初姿。极化护卫可用更高难度已有的首档参考，不能反向推算初姿。
    if "kiwame" not in target and any(m["form"] == "kiwame" for m in members):
        target = {**target, "kiwame": next(v["kiwame"] for d, v in sorted(LEVELS.items())
                                           if d > field.difficulty and "kiwame" in v)}
    checks = [(_shortfall(field, m, target), m) for m in members]
    reasons = Counter(reason for reason, _ in checks)
    flowering = sum(m["fatigue"] >= 50 for reason, m in checks if not reason)
    reasons.pop(None, None)
    grades = "、".join(("极" if form == "kiwame" else "初") + str(level) + "级"
                      for form, level in target.items())
    # 第一次试练的建议上限。无损战报另行判断，不能把练度当成通关记录。
    limit = 1 if fast_spear or field.difficulty >= 6 else 2 if field.difficulty >= 3 else 3
    # 多带时只把飘花护卫计入余力，未飘花的合格成员仍可五带一。
    if limit > 1 and flowering < 6 - limit:
        limit = 1
    return [m for reason, m in checks if not reason], reasons, grades, flowering, limit
