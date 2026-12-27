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


def honor_schedule(members, rules, *, battles=10, rank="A", restore=True):
    """一或两振神技刀 (名字, 气力, 是否队长)。每战至多一个誉，返回 (战次, 下标)。"""
    def priority(turns):
        return -len(turns), turns

    if len(members) not in (1, 2):
        raise ValueError("只试算一或两振神技刀")
    start = tuple(mood for _, mood, _ in members)
    states = {start: ()}
    for turn in range(1, battles + 1):
        following = {}
        for moods, turns in states.items():
            for winner in range(-1, len(members)):
                results = [battle_morale(moods[i], rules, captain=captain, skill=name,
                                         rank=rank, honor=i == winner)
                           for i, (name, _, captain) in enumerate(members)]
                if any(min(pair) < 50 for pair in results):
                    continue
                after = tuple(pair[1] for pair in results)
                candidate = turns + (((turn, winner),) if winner >= 0 else ())
                previous = following.get(after)
                if previous is None or priority(candidate) > priority(previous):
                    following[after] = candidate
        states = following
    feasible = [turns for moods, turns in states.items()
                if not restore or all(end >= initial for end, initial in zip(moods, start))]
    if not feasible:
        return None
    return max(feasible, key=priority)


def flower_forecast(name, start, rules, *, captain=False, single=True):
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
            note += f"这次发动时就会掉花。要全程保花，先把气力补到 {50 + start - during}。"
        elif after < start:
            first = (during - 50) // (start - after) + 2
            note += f"若每战都发动且连续 A 胜无誉，第 {first} 战发动时会掉花。"
            if single:
                note += _budget([(name, start, captain)], rules)
    return note + "未计回城消耗。"


def _budget(members, rules):
    turns = honor_schedule(members, rules)
    keep = honor_schedule(members, rules, restore=False)
    premise = "假设每战都发动、10 战全 A 胜，"
    if keep is None:
        return premise + "每战只有一个誉，两振无法全程保花，建议先补气力。"
    prefix = premise + (f"全程保花至少要拿 {len(keep)} 次誉。" if keep else "不拿誉也能全程保花。")
    if turns is None:
        return prefix + "每战只有一个誉，无法同时回到各自的起始气力。"
    parts = []
    for i, (name, _, _) in enumerate(members):
        example = "、".join(str(t) for t, winner in turns if winner == i)
        if example:
            parts.append((name if len(members) > 1 else "") + f"第 {example} 战")
    verb = "合拿" if len(members) > 1 else "拿"
    return prefix + f"要连刷不亏气力，至少要{verb} {len(turns)} 次誉，例如" + "，".join(parts) + "。"


def lineup_forecasts(candidates, rules):
    members = [(row["name"], int(row["fatigue"]), slot == 1)
               for slot, row in enumerate(candidates, 1)
               if row["name"] in rules["skill_cost"] and row["fatigue"] is not None
               and 0 <= row["fatigue"] <= 100]
    notes = [flower_forecast(name, mood, rules, captain=captain, single=len(members) == 1)
             for name, mood, captain in members]
    if len(members) != 2 or min(m[1] for m in members) < 50:
        return notes
    notes.append(_budget(members, rules) + "未计回城消耗。")
    return notes
