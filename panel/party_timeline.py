"""只读的部队时间表。没有起点的结算只投影为一个时间点。"""
from collections import defaultdict
from datetime import datetime, timedelta

from touken.telemetry import SORTIE_LOOP_END_OUTCOMES, pair_loop_records


def party_history(store, now, active_id=None, *, jp=False):
    midnight = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    if not jp and datetime.fromtimestamp(now).hour < 4:
        midnight -= timedelta(days=1)
    start = midnight.timestamp()
    # 包括跨午夜的远征，按事件种类读取，不传背包和队员快照。
    since = (midnight - timedelta(days=1)).timestamp()

    def read(kind, lower):
        return store.recent_events(limit=1000, event_type=kind, from_ts=lower, to_ts=now + 1)

    items = []

    def add(team, label, begin, end, kind, live=False):
        if type(team) is not int or not 1 <= team <= 5 or (end or begin or 0) < start:
            return
        items.append(dict(team=team, label=label, start=begin, end=end, kind=kind, live=live))

    trips = read("expedition.dispatched", since) + read("expedition.settled", since)
    away = {}
    for event in sorted(trips, key=lambda e: (e["ts"], e["id"])):
        payload = event["payload"]
        team = payload.get("team_no")
        if type(team) is not int:
            continue
        code = payload.get("map_code")
        if event["event_type"] == "expedition.dispatched":
            away[team] = (code, event["ts"])
        else:
            previous, begin = away.pop(team, (None, None))
            add(team, code or "远征", begin if code and previous == code else None, event["ts"], "trip")

    for event in read("hanafuda.run_completed", start):
        add(event["payload"].get("team_no"), "秘宝之里", None, event["ts"], "event")

    runs = defaultdict(list)
    for kind in ("sortie.loop_started", *SORTIE_LOOP_END_OUTCOMES):
        for event in read(kind, start - 3600):
            runs[event["run_id"]].append(event)
    for run_id, events in runs.items():
        records = pair_loop_records(sorted(events, key=lambda e: (e["ts"], e["id"])))
        for row in records:
            begin, end = row["started_at"], row["ended_at"]
            live = bool(not end and active_id and run_id == active_id and row is records[-1])
            if not end and not live:
                continue
            label = "异去" if row["mode"] == "yosari" else "合战场"
            if row["chapter"] and row["map_no"]:
                label += f" {row['chapter']}-{row['map_no']}"
            if row["end_type"] == "sortie.interrupted":
                label += " · 中断"
            add(row["team_no"], label, begin, end, "battle", live)
    return sorted(items, key=lambda item: item["start"] or item["end"])
