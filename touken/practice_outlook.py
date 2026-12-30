"""演练开局参考。按普通昼战比较先手和白刃首击，不把阵形组合当概率。"""
from dataclasses import dataclass

from .battlefield import Battlefield
from .combat import event_power
from .combat_forecast import FORM, member
from .team_stats import BONUSES, SLOTS

DAY = Battlefield(time="昼", place="屋外")


def _number(value):
    return int(value) if str(value).isdecimal() and len(str(value)) <= 12 else 0


def _team(party, swords, equip, *, artifacts=None, enemy=False):
    slots = party.get("slot") if isinstance(party, dict) else None
    if not isinstance(slots, dict) or set(slots) != set("123456"):
        return None
    if not isinstance(swords, dict) or not isinstance(equip, dict):
        return None
    units, stock, seen = [], {}, set()
    for pos in "123456":
        slot = slots[pos]
        if not isinstance(slot, dict) or "serial_id" not in slot:
            return None
        serial = str(slot["serial_id"])
        if slot["serial_id"] in (None, 0, "0", "") and pos != "1":
            continue
        row = swords.get(serial)
        if (not isinstance(row, dict) or str(row.get("serial_id", serial)) != serial
                or serial in seen or _number(row.get("equip_serial_id4"))):
            return None
        seen.add(serial)
        armor = []
        for key in SLOTS:
            if row.get(key) in (None, 0, "0", ""):
                continue
            ref = str(row[key])
            item = equip.get(ref)
            if not isinstance(item, dict) or str(item.get("serial_id", ref)) != ref or ref in stock:
                return None
            stock[ref] = item.get("equip_id")
            if key != "horse_serial_id":
                armor.append(_number(item.get("soldier")))
        # 对手不享受飘花。不得把对方返回的高气力带进我方公式。
        panel = dict(row, serial_id=serial)
        if enemy:
            panel["fatigue"] = 49
        unit = member(panel, stock, bonuses=BONUSES, artifacts=artifacts)
        hp = _number(row.get("hp"))
        if not unit or not hp or not all(armor):
            return None
        units.append(dict(unit, hp=hp, armor=tuple(armor)))
    return units


def lineups(summary, offer):
    """本场情报优先使用更新后的我方气力；不保留账号、队名和实例编号。"""
    if not isinstance(summary, dict) or not isinstance(offer, dict):
        return None
    parties = summary.get("party")
    opponents = offer.get("enemy_party")
    if not isinstance(parties, dict) or not isinstance(opponents, dict):
        return None
    enemy = _team(opponents.get("1"), offer.get("enemy_sword"), offer.get("enemy_equip"),
                  artifacts=offer.get("enemy_artifact"), enemy=True)
    swords = offer.get("sword", summary.get("sword"))
    if not enemy or not isinstance(swords, dict):
        return None
    artifacts = offer.get("artifact", summary.get("artifact"))
    teams = {i: _team(parties.get(str(i)), swords, summary.get("equip"), artifacts=artifacts)
             for i in range(1, 6)}
    return teams, enemy


def _opening(attackers, defenders, targets):
    # 对任一目标都能打空至少一格刀装；无刀装时要求单击足以打空当前生存。
    # 不假定穿透、多段、集火、会心或远战，不将破装等同于击破本体。
    def breaks(a, d, target):
        armor = target["armor"]
        hit = a.base_hit if armor else a.body_hit
        damage = hit(enemy_level=d.level, enemy_guard=d.guard, enemy_kiwame=d.kiwame)
        return damage >= (min(armor) if armor else target["hp"])

    fastest = max(d.speed for d in defenders)
    return (sum(a.speed > fastest for a in attackers),
            sum(all(breaks(a, d, t) for d, t in zip(defenders, targets)) for a in attackers))


@dataclass(frozen=True)
class Outlook:
    label: str
    cases: tuple

    @property
    def always_behind_on_breaks(self):
        return bool(self.cases) and all(ours < theirs for _, ours, _, theirs in self.cases)

    def describe(self, team):
        def span(index):
            values = [case[index] for case in self.cases]
            low, high = min(values), max(values)
            return str(low) if low == high else f"{low}～{high}"

        return (f"部队{team} · 昼战首击试算 · {self.label}（{len(self.cases)} 种阵形组合）"
                f"｜先手 {span(0)} 对 {span(2)}，能破装或击倒裸刀 {span(1)} 对 {span(3)} 振")


def compare(lineup, team, server, formation=None):
    if not lineup or not (ours := lineup[0].get(_number(team))):
        return None
    enemy = lineup[1]
    fixed = str(formation).removesuffix("阵") if formation else None
    version = "new" if server == "jp" else "old"

    def powers(units, f, g):
        return [event_power(u, DAY, version=version, rarity=u["rarity"], server=server,
                            formation=f, opposing=g) for u in units]

    cases = []
    for mine in FORM.values():
        if fixed in FORM.values() and mine != fixed:
            continue
        for theirs in FORM.values():
            a, b = powers(ours, mine, theirs), powers(enemy, theirs, mine)
            if not all(a + b):
                return None
            cases.append((*_opening(a, b, enemy), *_opening(b, a, ours)))
    # 只在先手人数和首击达标人数同时不落后时认定这一组占优。
    ahead = [x >= u and y >= v and (x, y) != (u, v) for x, y, u, v in cases]
    behind = [x <= u and y <= v and (x, y) != (u, v) for x, y, u, v in cases]
    label = ("各阵占优" if all(ahead) else "各阵吃亏" if all(behind)
             else "看阵形" if any(ahead) or any(behind) else "难分高下")
    return Outlook(label, tuple(cases))
