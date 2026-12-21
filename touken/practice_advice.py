"""演练对局评估。只比较现成队，不换人、不推测刀装种类。"""
from dataclasses import dataclass

from . import game_sword_archive, sword_db
from .client_equipment import EQUIPMENT_NAMES, troop_capacity
from .youzu_log import _int, injury_tier


@dataclass(frozen=True)
class Team:
    number: int
    levels: tuple
    types: tuple  # 普刀用空串，极刀保留刀种
    gaps: int
    shield_tachi: int = 0

    @property
    def summary(self):
        short, tachi = self.types.count("短刀"), self.types.count("太刀")
        other = sum(bool(t) for t in self.types) - short - tachi
        parts = [f"{n}{kind}" for n, kind in ((short, "极短"), (tachi, "极太"),
                 (other, "其他极刀"), (self.types.count(""), "普刀")) if n]
        return f"部队{self.number} · {'、'.join(parts)} · " + (
            f"空 {self.gaps} 格刀装" if self.gaps else "刀装已满")


def read_team(state, number):
    formation = state.get("formation")
    parties = formation.get("teams") if isinstance(formation, dict) else None
    party = parties.get(str(number)) if isinstance(parties, dict) else None
    if not isinstance(party, dict) or party.get("home") is not True:
        return None, "未确认在本丸待命"
    slots = party.get("slots") or {}
    if not isinstance(slots, dict) or set(slots) != set("123456") or not slots["1"]:
        return None, "编队为空或记录不全"
    levels, types, seen, gaps = [], [], set(), 0
    shields = state.get("shield_serials", set())
    shield_tachi = 0
    for serial in slots.values():
        if serial is None:
            continue
        if type(serial) is not int or serial <= 0:
            return None, "成员信息不全"
        row = state["swords"].get(str(serial)) or {}
        found = sword_db.find_game_sword(_int(row.get("sword_id")))
        level = _int(row.get("level"))
        hp, maximum = _int(row.get("hp"), -1), _int(row.get("hp_max"))
        if not found or serial in seen or level < 1 or not 0 < hp <= maximum:
            return None, "成员信息不全"
        if injury_tier(hp, maximum) == "重伤":
            return None, "有重伤成员"
        seen.add(serial)
        _, info, form = found
        capacity = troop_capacity(info, form)
        fields = [f"equip_serial_id{i+1}" for i in range(capacity)]
        if not fields or any(key not in row for key in fields):
            return None, "刀装信息不全"
        gear = [_int(row[key]) for key in fields]
        gaps += sum(serial_id <= 0 for serial_id in gear)
        if (form == "kiwame" and info["type"] == "太刀"
                and len(set(gear)) == 3 and shields.issuperset(gear)):
            shield_tachi += 1
        levels.append(level)
        types.append(info["type"] if form == "kiwame" else "")
    return Team(number, tuple(levels), tuple(types), gaps, shield_tachi), ""


def preview(number):
    team, reason = read_team(game_sword_archive.read_archive(None) or {}, number)
    return "上次同步 · " + (team.summary if team else f"部队{number} · {reason}")


@dataclass(frozen=True)
class Match:
    team: int | None
    reason: str
    formation: str | None = None


def match(teams, enemies):
    """只给有依据的倾向，不把平均等级当胜率。调用方先做特殊刀避战。"""
    if not enemies or any(type(m.get("extreme")) is not bool or not m.get("level")
                          for m in enemies):
        return Match(None, "对手形态或等级未确认，暂不荐队")
    extreme = [m for m in enemies if m["extreme"]]
    shorts = sum(m["type"] == "短刀" for m in extreme)
    if shorts == 6 and all(m["level"] >= 99 for m in extreme):
        return Match(None, "满级六极短，建议避开")
    want = "太刀" if shorts * 2 > len(enemies) else "短刀"
    choices = []
    for team in teams:
        if team.gaps or len(team.levels) < max(2, len(enemies)):
            continue
        guards = [lv for lv, kind in zip(team.levels, team.types) if kind]
        if not guards:
            continue
        if extreme:
            if len(guards) < len(extreme) or sum(guards)*len(extreme) < sum(
                    m["level"] for m in extreme)*len(guards):
                continue
            # 优先比较确实带满三盾的极太，未知品质、其他兵种不加分。
            key = (team.shield_tachi if want == "太刀" else 0,
                   team.types.count(want), len(guards), sum(guards))
        else:
            if max(guards) < max(m["level"] for m in enemies):
                continue
            key = (len(team.levels), sum(lv < 99 for lv in team.levels), sum(guards))
        choices.append((key, team))
    if not choices:
        return Match(None, "暂无人数、练度和刀装都合适的现成队")
    team = max(choices, key=lambda pair: pair[0])[1]
    formation = None
    if not extreme:
        reason = "有极刀护卫，可顺带练级" if min(team.levels) < 99 else "有极刀护卫"
    elif want == "太刀" and team.shield_tachi:
        reason = f"对面极短为主，{team.shield_tachi} 振极太带满三盾"
        if team.shield_tachi * 2 >= len(team.levels):
            formation = "横队阵"
    elif want == "太刀" and team.types.count(want):
        reason = "对面极短为主，优先极太，未确认三盾"
    elif want == "短刀" and team.types.count(want):
        reason = "优先极短速攻"
        if team.types.count(want) * 2 >= len(team.levels):
            formation = "逆行阵"
    else:
        reason = "按极刀人数和练度备选"
    return Match(team.number, f"可考虑部队{team.number}，{reason}", formation)


def recommend(teams, enemies):
    return match(teams, enemies).reason


def current_formation(events, now):
    """本次登录最近一次完整编队，叠加之后的换人、状态和刀装变化。"""
    from .game_state import FACT_MAX_AGE, successful_body, sword_facts
    from .youzu_log import _event_epoch

    for i in range(len(events) - 1, -1, -1):
        event = events[i]
        endpoint = event.get("endpoint")
        if endpoint not in ("/login/start", "/party/list") or not successful_body(event):
            continue
        ts = _event_epoch(event)
        if endpoint == "/login/start" or not ts or not 0 <= now - ts <= FACT_MAX_AGE:
            break
        recent = events[i:]
        state = game_sword_archive.update_archive(recent)
        if not state or not state.get("formation"):
            break
        # 档案只收完整刀装名单，临时换装还需合并逐振更新。
        state["swords"] = sword_facts(recent)["swords"]
        # 只按刀装实例对应的兵种识别。战斗内的剩余兵力与品质无关。
        shields = set()
        for update in recent:
            equipment = (successful_body(update) or {}).get("equip")
            if not isinstance(equipment, dict):
                continue
            for row in equipment.values():
                if not isinstance(row, dict) or "equip_id" not in row:
                    continue
                serial = _int(row.get("serial_id"))
                kind, name = EQUIPMENT_NAMES.get(_int(row["equip_id"]), ("", ""))
                if serial > 0 and kind == "troop" and name.startswith("盾兵·"):
                    shields.add(serial)
                else:
                    shields.discard(serial)
        state["shield_serials"] = shields
        return state
    return None
