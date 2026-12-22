"""国服花牌限期目标。预测只做预算，执行按游戏累计和玩家确认的上限。"""
from datetime import datetime
from math import ceil

from touken import advisor, event_planning


def window(card):
    return datetime.fromisoformat(card["start_at"]), datetime.fromisoformat(card["end_at"])


def preview(store, card, now, difficulty):
    start, end = window(card)
    if now >= end.timestamp() or not card.get("reward_steps"):
        return None
    opening = now < start.timestamp()
    at = datetime.fromtimestamp(now, start.tzinfo)
    target = advisor._currency_target(card)
    plan = advisor.hanafuda_plan(store, card, now_dt=at)
    current = None if opening else plan["tama_current"]
    left = max(0, target - (current or 0))
    days = advisor.game_days_remaining(max(now, start.timestamp()), end.timestamp())
    recent = store.recent_events(limit=600, event_type="hanafuda.run_completed")

    def sample(a, b):
        return [(e["ts"], p["tama"]) for e in reversed(recent)
                if a.timestamp() <= e["ts"] < b.timestamp() and e["ts"] <= now
                and (p := e["payload"]) and str(p.get("difficulty")) == str(difficulty)
                and type(p.get("tama")) is int and 0 < p["tama"] <= advisor.HANAFUDA_TAMA_LOOP_CAP]

    points = sample(start, end)
    prior = len(points) < advisor.HANAFUDA_TAMA_MIN_SAMPLES
    if prior:
        points = sample(datetime.fromisoformat(card["previous_start"]), datetime.fromisoformat(card["previous_end"]))
    enough = len(points) >= advisor.HANAFUDA_TAMA_MIN_SAMPLES
    rate = sum(n for _, n in points) / len(points) if enough else None
    intervals = [b-a for (a, _), (b, _) in zip(points, points[1:])
                 if 0 < b-a <= advisor.HANAFUDA_LOOP_SECONDS_CAP]
    pace = sum(intervals)/len(intervals) if len(intervals) >= advisor.HANAFUDA_PACE_MIN_SAMPLES else None
    runs = ceil(left / rate) if rate else None
    free = plan["free_tickets_remaining"]
    price = card["ticket_price"]
    cost = max(0, runs - free) * price if runs is not None and free is not None else None
    stock = next((e["payload"]["resources"]["小判"] for e in store.recent_events(
        limit=30, event_type="inventory.captured") if type((e["payload"].get("resources") or {}).get("小判")) is int), None)
    lines = []
    if not opening:
        lines.append(f"上次同步 {current:,} 玉，还差 {left:,} 玉。" if current is not None
                     else "本期累计待同步，暂按从零开始估算。")
    if left:
        lines.append(f"按剩余 {days} 天分摊，每天约 {ceil(left/days):,} 玉。")
        if rate:
            source = "上期" if prior else "本期"
            hours = f"，约 {runs * pace / 3600:.1f} 小时" if pace else ""
            lines.append(f"{source}同难度 {len(points)} 圈，场均 {rate:,.0f} 玉。预计还要 {runs} 圈{hours}。")
        else:
            lines.append("同难度样本不足，先跑 3 圈再估算。")
        if cost is not None:
            lines.append(f"按往期规则，及时用票预计还有 {free} 张免费手形" +
                         ("（含开场估计）" if opening else "（不含手中余票）") +
                         f"，补票约需 {cost:,} 小判。")
            if stock is not None:
                lines.append(f"上次同步有 {stock:,} 小判，" +
                             (f"预计余 {stock-cost:,}。" if stock >= cost else f"预计缺 {cost-stock:,}。"))
                if stock < cost:
                    routes = event_planning.routes("cn", cost-stock)
                    if routes:
                        lines.append("可优先跑小判远征 " + "、".join(r["name"] for r in routes) + "。")
    return dict(upcoming=opening, target=target, current=current, lines=lines,
                dailyRuns=min(99, ceil(runs/days) if runs is not None else 3),
                price=price, source=card["announcement"], reward=card["reward_sword"],
                steps=card["reward_steps"], period=f"{start:%m/%d %H:%M} 至 {end:%m/%d %H:%M}")


def settings(card, options, count):
    paid = options.get("flowerTickets", 0)
    if type(paid) is not int or not 0 <= paid <= count:
        raise ValueError("补票上限须为零到本次出阵次数之间的整数")
    start, end = window(card)
    return dict(target=advisor._currency_target(card), start=start.timestamp(), end=end.timestamp(),
                tickets=paid, price=card["ticket_price"])
