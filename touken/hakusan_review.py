"""白山治疗的离线评估。只读传入的档案，不调用设备，不提供出阵许可。"""
from dataclasses import dataclass

from . import sword_db
from .team_state import injury_reaches_threshold
from .youzu_log import injury_tier

HAKUSAN = "touken_164_hakusan_yoshimitsu"


@dataclass(frozen=True)
class Assessment:
    status: str
    reason: str
    healer: int | None = None


def _number(value):
    text = str(value)
    return int(text) if text.isascii() and text.isdecimal() else -1


def _member(archive, serial):
    if type(serial) is not int or serial <= 0:
        return None
    row = archive.get("swords", {}).get(str(serial))
    if not isinstance(row, dict) or _number(row.get("serial_id")) != serial:
        return None
    found = sword_db.find_game_sword(_number(row.get("sword_id")))
    hp, maximum = _number(row.get("hp")), _number(row.get("hp_max"))
    if not found or not 0 < hp <= maximum:
        return None
    return row, found, injury_tier(hp, maximum)


def _equipped(row):
    return any(_number(row.get(f"equip_serial_id{i}")) > 0 for i in (1, 2, 3))


def assess(archive, patient, available, *, preserve_medium=False, costly=False,
           player_control=False):
    """每次只评估一振。调用方明确给出可借实例和保留中伤意图，不能拿黑名单猜。"""
    if player_control:
        return Assessment("player", "玩家已接管，取消本次评估")
    target = _member(archive, patient)
    if not target:
        return Assessment("unknown", "伤员身份或生存不明")
    row, (catalog, info, form), injury = target
    if injury != "重伤":
        return Assessment("unneeded", "当前不是重伤，不安排白山治疗")
    if catalog == HAKUSAN:
        return Assessment("unavailable", "白山不能自救，同名刀不能同队")
    if preserve_medium and (form != "kiwame" or info["type"] != "太刀"):
        return Assessment("unknown", "保留中伤需明确指定极太刀")
    if form != "kiwame" and not costly:
        return Assessment("ordinary", "普通刀未指定高修复成本，沿用原手入安排")

    preferred = "normal" if preserve_medium else "kiwame"
    choices = []
    for serial in available:
        member = _member(archive, serial)
        if not member:
            continue
        healer, (key, _, stage), wound = member
        fatigue = _number(healer.get("fatigue"))
        if key != HAKUSAN or wound == "重伤" or not 0 <= fatigue <= 100:
            continue
        # 同形态先看能否发动，再看现有刀装与气力。只选择一振，不串行重试。
        rank = (stage == preferred, fatigue >= 20, _equipped(healer), fatigue, -serial)
        choices.append((rank, serial, stage))
    if not choices:
        return Assessment("unavailable", "没有状态可确认的可借白山")
    (_, rested, geared, _, _), serial, stage = max(choices)
    name = "极白山" if stage == "kiwame" else "普通白山"
    if not rested:
        return Assessment("rest", f"{name}气力不足，先恢复气力再重新评估", serial)
    if not geared or not _equipped(row):
        return Assessment("equipment", "白山和伤员都需确认带有刀装，御守有余再带", serial)
    note = "可能超过中伤，不自动刷伤" if preserve_medium and stage == "kiwame" else "实际回复以回城生存为准"
    return Assessment("preview", f"仅试算：{name}队长、单振伤员，{note}。重伤保护仍生效", serial)


def review(before, home, patient, *, threshold, preserve_medium=False, player_control=False):
    """home 仅接受回到本丸后的观察。生存变化不证明神技发动，也不触发重试。"""
    if player_control:
        return Assessment("player", "玩家已接管，不续跑、不重试")
    previous = _member(before, patient)
    current = _member(home or {}, patient)
    if not previous or not current:
        return Assessment("unknown", "未确认同一振伤员回城后的生存")
    old, origin, _ = previous
    row, identity, injury = current
    times = [r.get("observed_at") for r in (old, row)]
    if (identity[0] != origin[0] or not all(type(t) in (int, float) and t > 0 for t in times)
            or not times[1] > times[0]):
        return Assessment("unknown", "缺少同一振的新观察，不能沿用旧记录")
    if injury == "重伤":
        reason = ("未见有效回复，可能未发动或提前清场" if _number(row["hp"]) <= _number(old["hp"])
                  else "生存增加但仍重伤")
        return Assessment("heavy", reason + "，继续拦截，不重复尝试")
    if preserve_medium and injury != "中伤":
        return Assessment("overhealed", "已超过中伤，保留现状，不自动刷伤")
    if injury and injury_reaches_threshold(injury, threshold):
        return Assessment("threshold", f"仍为{injury}，达到原任务停线")
    return Assessment("recheck", "已低于原任务伤停线，仍需重新检查全队和刀装")
