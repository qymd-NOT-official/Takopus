"""国服委托预览。只对照同地图、同站位、同装备实例的实际拿誉记录。"""
import json
import sqlite3

from touken import game_sword_archive, sword_db, youzu_log
from touken.honor_review import margins, signature
from touken.telemetry import get_telemetry_store


def _history(store, location, team):
    records = []
    for review, place in store._conn().execute(
            "SELECT json_extract(payload,'$.honor'), json_extract(payload,'$.location') "
            "FROM (SELECT payload,ts,id FROM events WHERE event_type='enemy.observed' "
            "ORDER BY ts DESC,id DESC LIMIT 1000) WHERE json_extract(payload,'$.server')='cn' "
            "AND json_extract(payload,'$.honor') IS NOT NULL ORDER BY ts DESC,id DESC"):
        review = json.loads(review)
        if review["team"] != team:
            continue
        observed = json.loads(place)
        if all(observed.get(k) == v for k, v in location.items()):
            records.append(review)
            if len(records) == 10:
                break
    return records


def describe(party, records):
    if not records:
        return None
    names = {k: youzu_log._sword_name(r["sword_id"], sword_db) for k, r in party.items()}
    eligible = [k for k in names if k != "1" and str(party[k].get("fatigue")).isdecimal()]
    if not eligible:
        return None

    def priority(k):
        # 优先神技刀，其次看掉花的队员里谁有机会靠站位争誉。
        mood = int(party[k]["fatigue"])
        ties = sum(second == 0 for _, second in margins(records, k))
        return names[k] not in ("丙子椒林剑", "七星剑"), mood >= 50, -ties, mood, k

    slot = min(eligible, key=priority)
    count = sum(r["winner"] == slot for r in records)
    note = f"同阵容同装备最近 {len(records)} 战，{slot}位{names[slot]}拿了 {count} 次誉。"
    gaps = list(margins(records, slot))
    ties = sum(second == 0 for _, second in gaps)
    if ties:
        return note + f"若伤害不变，队长不动，调到二号位能多拿 {ties} 次同伤的誉。"
    if gaps:
        return note + f"可复核的 {len(gaps)} 场落选里，保持原位最少还差 {min(g[0] for g in gaps)} 点伤害。"
    return note


def advice(params, *, state=None, store=None, osaka=False):
    try:
        state = state if state is not None else game_sword_archive.read_archive(store)
        if not state:
            return None
        if osaka:
            # 仅已确认的旧期。不同活动即使楼层相同，也不能合并。
            location = dict(mode="event", event_id=12034, field=1, floor=int(params["target_floor"]))
            label = "往期大阪城同层"
        else:
            location = dict(mode="sortie", chapter=int(params["chapter"]), field=int(params["map_no"]))
            label = "本图"
        slots = state["formation"]["teams"][str(params["team_no"])]["slots"]
        order = (params.get("training_party") or {}).get("after")
        if order:
            slots = {str(i): sid for i, sid in enumerate(order, 1)}
        party = {k: state["swords"][str(v)] for k, v in slots.items() if v and v != "0"}
        team = signature(party)
        if not team:
            return None
        history = _history(store or get_telemetry_store(), dict(location, powerful=None), team)
        note = describe(party, history)
        return label + " · " + note if note else None
    except (sqlite3.Error, OSError, KeyError, TypeError, ValueError, AttributeError):
        return None
