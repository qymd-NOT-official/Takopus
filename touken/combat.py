"""普通昼战试算，供规划比较，不参与出阵许可。证据范围见 docs/strategy/combat.md。

https://wikiwiki.jp/toulove/戦闘について
日服 2026-10-21 调整前后分别计算。未覆盖百鬼、七八图、特殊攻击和敌军特例。
不把地图强度当作敌方等级。未给装备增量时只使用刀帐面板。
"""
from dataclasses import dataclass
from fractions import Fraction

# 机动、打击、统率百分比。无阵形用于同条件比较。
FORMATIONS = {
    None: (100, 100, 100), "鱼鳞": (100, 110, 95), "鹤翼": (90, 120, 98),
    "横队": (100, 100, 105), "方阵": (90, 90, 110),
    "雁行": (110, 100, 98), "逆行": (120, 100, 95),
}
# 旧打击、旧极化乘数、新打击、单次伤害补正。打刀键按初始稀有度。
KINDS = {
    "短刀": (100, 82, 100, 100), "胁差": (100, 83, 100, 100),
    "打刀2": (65, 79, 130, 65), "打刀3": (70, 84, 130, 65),
    "太刀": (85, 86, 110, 85), "大太刀": (100, 81, 100, 100),
    "枪": (60, 83, 120, 60), "薙刀": (35, 80, 40, 35),
    "剑": (100, None, 100, 100),
}


@dataclass(frozen=True)
class Power:
    speed: int
    strike: Fraction
    guard: Fraction
    damage_pct: int
    level: int
    kiwame: bool

    def base_hit(self, *, enemy_level, enemy_guard, enemy_kiwame=False):
        """单次白刃伤害，尚未乘本体倍率。"""
        if enemy_level is None or enemy_guard is None:
            return None
        gap = self.level - enemy_level + 98 * (int(self.kiwame) - int(enemy_kiwame))
        hit = (self.strike - enemy_guard) * self.damage_pct * max(0, 100 + gap) // 10000
        return max(1, hit)

    def body_hit(self, *, enemy_level, enemy_guard, enemy_kiwame=False):
        """单次普通攻击对无刀装本体的理论值，未按剩余生存截断。"""
        base = self.base_hit(enemy_level=enemy_level, enemy_guard=enemy_guard,
                             enemy_kiwame=enemy_kiwame)
        return None if base is None else base * (1 + self.level // 10)


def effective_guard(stat, level, *, formation=None, opposing=None, morale_pct=100, level_pct=4):
    """统率含装备。按克制环的相邻两阵判定，单边未知时按互角比较。"""
    if formation not in FORMATIONS or opposing not in FORMATIONS:
        return None
    cycle = ("鱼鳞", "鹤翼", "横队", "方阵", "雁行", "逆行")
    penalty = 100
    if formation and opposing:
        gap = (cycle.index(opposing) - cycle.index(formation)) % len(cycle)
        if gap == 1:
            stat += 10
        elif gap == len(cycle) - 1:
            penalty = 80
    scaled = stat * (100 + level * level_pct) * morale_pct * FORMATIONS[formation][2] * penalty
    return Fraction(scaled // 100**4, 6)


def event_power(row, field, *, version, rarity=None, formation=None, gear=None, horse=None,
                opposing=None, server="jp"):
    """普通昼战。gear 为尚未计入面板的刀装等增量，horse 单独按场地折算。"""
    if (field.time != "昼" or version not in ("old", "new") or server not in ("cn", "jp")
            or formation not in FORMATIONS or opposing not in FORMATIONS):
        return None
    kind, form = row.get("type"), row.get("form")
    stats = row.get("stats")
    lv, mood = row.get("level"), row.get("fatigue")
    if (form not in ("normal", "kiwame") or type(lv) is not int or not 1 <= lv <= 99
            or type(mood) is not int or not 20 <= mood <= 100 or not isinstance(stats, dict)):
        return None
    key = f"打刀{rarity}" if kind == "打刀" else kind
    # 新版两档打刀的打击、伤害补正相同，只有旧版需要初始稀有度。
    if kind == "打刀" and rarity is None and version == "new":
        key = "打刀2"
    if key not in KINDS or (horse and field.horse_factor is None):
        return None
    old, special, new, damage = KINDS[key]
    extreme = form == "kiwame"
    if version == "old" and extreme and special is None:
        return None
    base = []
    for stat in ("机动", "打击", "统率"):
        raw, add, ride = stats.get(stat), (gear or {}).get(stat, 0), (horse or {}).get(stat, 0)
        if any(type(x) is not int for x in (raw, add, ride)) or raw <= 0:
            return None
        base.append(raw + add + ride * Fraction(field.horse_factor or 0))
    speed, strike, guard = base
    move, attack, _ = FORMATIONS[formation]
    morale = 130 if server == "jp" and mood >= 81 else 120 if mood >= 50 else 100
    factor = Fraction((100 + lv * 4) * morale, 10000)
    indoor = 100
    if field.place == "屋内":
        indoor = {"太刀": 90, "大太刀": 80, "枪": 80, "薙刀": 80}.get(kind, 100)
    bonus = new * 100 if version == "new" else old * (special if extreme else 100)
    # 各项先向下取整，打击和统率再分别除以 3、6。
    return Power(speed * factor * move // 100,
                 Fraction(strike * factor * attack * indoor * bonus // 100000000, 3),
                 effective_guard(guard, lv, formation=formation, opposing=opposing,
                                 morale_pct=morale), damage, lv, extreme)


def compare_event(row, field, rarity=None, *, server="jp"):
    old, new = (event_power(row, field, version=v, rarity=rarity, server=server)
                for v in ("old", "new"))
    if not new:
        return None
    return dict(speed=new.speed, guard=round(float(new.guard), 1),
                old_strike=round(float(old.strike), 1) if old else None,
                new_strike=round(float(new.strike), 1), damage_pct=new.damage_pct)


def jp_ranged_band(row, field, weapon, *, formation, opposing, enemy_level, enemy_defense,
                   gear=None, horse=None):
    """日服普通昼战，单件刀装命中无甲普通敌人的平击假设区间。未按剩余生存截断。"""
    observed = {"短刀": ("弓兵", "投石兵", "铳兵"), "胁差": ("弓兵", "投石兵"), "打刀": ("投石兵",)}
    if (row.get("form") != "normal" or not isinstance(weapon, str)
            or weapon.split("·")[0] not in observed.get(row.get("type"), ())
            or field.time != "昼" or field.place != "屋外" or field.ranged_factor(weapon) != 1
            or not formation or not opposing or type(enemy_level) is not int
            or not 1 <= enemy_level <= 99 or type(enemy_defense) is not int or enemy_defense <= 0):
        return None
    power = event_power(row, field, version="new", formation=formation, opposing=opposing,
                        gear=gear, horse=horse)
    if power is None:
        return None
    guard = effective_guard(enemy_defense, enemy_level, formation=opposing, opposing=formation)
    base = power.base_hit(enemy_level=enemy_level, enemy_guard=guard)
    if base <= 1:
        return None
    return base * 2 // 3, base
