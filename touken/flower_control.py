"""控花试算。只估算战中及战后，回城按图另算，见 docs/strategy/flower-control.md。"""


def resting_fatigue(value, since, now):
    """只用于待机预估，不覆盖实测气力。"""
    if (now is not None and type(since) in (int, float) and 0 < since <= now - 60
            and type(value) is int and 0 < value < 49):
        return min(49, value + int((now - since) // 60))
    return value


def battle_morale(start, rules, *, rank="A", captain=False, skill=None, honor=False):
    """返回发动后、结算后两次气力。skill 仅在假设本战实际发动时传入。"""
    cost = rules["skill_cost"][skill]["captain" if captain else "member"] if skill else 0
    during = max(0, start - cost)
    gain = rules["rank_gain"][rank]
    if rank != "败北":
        gain += rules["captain_gain"] if captain else 0
        gain += rules["mvp_gain"] if honor else 0
    return during, min(100, max(0, during + gain))


def flower_forecast(name, start, rules, *, captain=False):
    """以 A 胜作对照，不假设实际战果、神技触发率或拿誉概率。"""
    if name not in rules.get("skill_cost", {}) or start is None or not 0 <= start <= 100:
        return ""
    start = int(start)
    if name == "丙子椒林剑" and start < 20:
        return "丙子气力不足 20，无法发动制缚，先恢复气力。"
    args = dict(skill=name, captain=captain)
    during, after = battle_morale(start, rules, **args)
    _, honored = battle_morale(start, rules, honor=True, **args)
    role = "队长" if captain else "队员"
    note = (f"{name}按{role}试算，神技发动后气力 {start}→{during}，"
            f"A 胜无誉 {after}，拿誉 {honored}。")
    if start >= 50:
        # 连续 A 胜无誉时，队长结算回复不一定赶得上战中扣除。
        if during < 50:
            note += "这次发动时就会掉花。"
        elif after < start:
            first = (during - 50) // (start - after) + 2
            note += f"若每战都发动且连续 A 胜无誉，第 {first} 战发动时会掉花。"
    return note + "未计回城消耗。"
