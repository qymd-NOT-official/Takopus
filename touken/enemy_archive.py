"""敌军图鉴。只记录实际见到的敌军，不从周回数推测场次或王点。"""
import json
import time
from collections import Counter

from .youzu_log import _event_epoch
from . import ranged_review


def _number(value):
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 10:
        value = int(value)
    return value if type(value) is int and value > 0 else None


def enemy_party(enemy):
    """只取阵形和开战面板。原始战斗数值尚未确认加成口径。"""
    party = enemy.get("party") if isinstance(enemy, dict) else None
    if not isinstance(party, dict):
        return None
    members = []
    for key, row in party.items():
        if row is None:
            continue
        if not isinstance(row, dict):
            return None
        pos, sid = _number(key), _number(row.get("sword_id"))
        if not pos or not sid:
            return None
        gear = []
        for i in range(1, 5):
            equip = _number(row.get(f"equip_id{i}"))
            if equip:
                gear.append(dict(slot=i, equip_id=equip,
                                 capacity=_number(row.get(f"max_soldier{i}"))))
        stats = {k: _number(row.get(k)) for k in ("atk", "def", "mobile")}
        members.append(dict(position=pos, sword_id=sid, level=_number(row.get("level")),
                            hp_max=_number(row.get("hp_max")), type_id=_number(row.get("type")),
                            equipment=gear if any(f"equip_id{i}" in row for i in range(1, 5)) else None,
                            observed_stats=stats))
    if not members or len({m["position"] for m in members}) != len(members):
        return None
    name = enemy.get("party_name")
    return dict(name=name if isinstance(name, str) and len(name) <= 100 else None,
                formation_id=_number(enemy.get("formation_id")),
                members=sorted(members, key=lambda m: m["position"]))


_START = {"/sally/sally": "sortie", "/sally/parallelpastsally": "yosari",
          "/sally/eventsally": "event"}
_STEP = {"/sally/forward": "sortie", "/sally/parallelpastforward": "yosari",
         "/sally/eventforward": "event"}


def _route(mode, request):
    if mode == "event":
        return dict(mode=mode, event_id=_number(request.get("event_id")),
                    field=_number(request.get("event_field_id")),
                    floor=_number(request.get("select_layer_id")))
    return dict(mode=mode, chapter=_number(request.get("episode_id")),
                field=_number(request.get("field_id")))


def _battles(events, *, flower_runs=None):
    route, square, pending = {}, None, {}
    flower = None
    powerful = False
    for event in events:
        path = event.get("endpoint") or ""
        body = event.get("payload")
        if (path in ("/login/start", "/battle/alloutbattle")
                or path.startswith("/sally/") and path.endswith(("sally", "return"))):
            route, square, powerful = {}, None, False
            flower = None
            if event.get("direction") == "C->S":
                pending = {path: body} if path in _START and isinstance(body, dict) else {}
                continue
        if path in _STEP:
            square, powerful = None, False
            if route.get("mode") != _STEP[path]:
                route = {"mode": _STEP[path]}
        if event.get("direction") != "S->C":
            continue
        request = pending.pop(path, {})
        if (not isinstance(body, dict) or event.get("status") != 200
                or str(body.get("status", 0)) != "0"):
            continue
        if path in _START:
            route = _route(_START[path], request)
            if flower_runs is not None and path == "/sally/eventsally" and route.get("field") == 4:
                from .hanafuda_review import FlowerRun
                flower = FlowerRun()
        elif path in _STEP:
            square = _number(body.get("square_id"))
            info = body.get("powerful")
            powerful = isinstance(info, dict) and info.get("is_appear") in (True, 1, "1")
        elif path in ("/battle/battle", "/battle/alloutbattle"):
            location = {**route, "square": square} if path == "/battle/battle" else {"mode": "raid"}
            location = {k: v for k, v in location.items() if v is not None}
            if powerful and path == "/battle/battle":
                location["powerful"] = True
            square, powerful = None, False
            party = enemy_party(body.get("enemy"))
            ts = _event_epoch(event)
            if flower is not None:
                if not ts or not party or not body.get("koikoi") or location.get("square") is None:
                    flower = None
                elif review := flower.observe(body):
                    flower_runs[ts] = review
                    flower = None
            if ts and party:
                yield ts, location, party, body


def encounters(events):
    for ts, location, party, _ in _battles(events):
        yield ts, location, party


def sync_cn_encounters(store, events):
    flower_runs = {}
    rows = _battles(events, flower_runs=flower_runs)
    return _record(store, rows, server="cn", flower_runs=flower_runs)


def record_encounters(store, observations, *, server):
    """同服同一时刻同一编成只记一场。重读完整记录可补齐缺失的地点。"""
    return _record(store, ((ts, loc, party, None) for ts, loc, party in observations), server=server)


def _record(store, observations, *, server, flower_runs=None):
    rows = list(observations)
    if not rows:
        return 0
    conn = store._conn()
    written = 0
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        old = {}
        times = [r[0] for r in rows]
        for rid, ts, payload in conn.execute(
                "SELECT id,ts,payload FROM events WHERE event_type='enemy.observed' AND ts BETWEEN ? AND ?",
                (min(times), max(times))):
            data = json.loads(payload)
            if data["server"] == server:
                old[ts, json.dumps(data["party"], sort_keys=True)] = rid, data
        for ts, location, party, body in rows:
            key = ts, json.dumps(party, sort_keys=True)
            rid, previous = old.get(key, (None, {}))
            before = previous.get("location", {})
            if rid:
                if any(v is not None and location.get(k, v) not in (None, v) for k, v in before.items()):
                    continue
                location = {**before, **{k: v for k, v in location.items() if v is not None}}
            data = dict(previous, server=server, party=party, location=location)
            if flower_runs and ts in flower_runs:
                data["hanafuda"] = flower_runs[ts]
            if server == "cn" and body and isinstance(body.get("player"), dict):
                if "honor" not in previous:
                    from .honor_review import review_honor
                    if honor := review_honor(body):
                        data["honor"] = honor
                formation = _number(body["player"].get("formation_id"))
                if formation:
                    data.setdefault("player_formation", formation)
            if server == "cn" and body and "review" not in previous:
                from .combat_review import review_battle
                review = review_battle(body, location)
                if review:
                    data["review"] = review
            if server == "cn" and body and ("ranged" not in previous or location != before):
                ranged = ranged_review.review_ranged(body, location)
                if ranged is not None:
                    data["ranged"] = ranged
            if data == previous:
                continue
            payload = json.dumps(data)
            if rid:
                conn.execute("UPDATE events SET payload=? WHERE id=?", (payload, rid))
            else:
                rid = conn.execute("INSERT INTO events(ts,script,event_type,payload) "
                                   "VALUES (?,'enemy_archive','enemy.observed',?)", (ts, payload)).lastrowid
                written += 1
            old[key] = rid, data
    return written


def build_enemy_archive(store, *, server, days=0, location_filter=None, limit=None):
    """一场只计一次。敌人同时计出场数和振数，同名多振不会抬高出现率。"""
    since = time.time() - days * 86400 if days > 0 else 0
    nodes, enemies = {}, {}
    battles = reviewed = 0
    totals, examples = Counter(), []
    opening, samples = {}, []
    for ts, payload in store._conn().execute(
            "SELECT ts,payload FROM events WHERE event_type='enemy.observed' AND ts>=? ORDER BY ts DESC",
            (since,)):
        data = json.loads(payload)
        if data["server"] != server:
            continue
        location, party = data["location"], data["party"]
        if location_filter and any(location.get(k) != v for k, v in location_filter.items()):
            continue
        battles += 1
        node = nodes.setdefault(json.dumps(location, sort_keys=True),
                                dict(location=location, battles=0, lineups={}))
        node["battles"] += 1
        if ranged := data.get("ranged"):
            ranged_review.accumulate(opening, ranged)
            ranged_review.accumulate(node.setdefault("ranged", {}), ranged)
            for side, weapons in ranged.items():
                for weapon, group in weapons.items():
                    for sample in group["samples"]:
                        if len(samples) < 30:
                            samples.append(dict(sample, ts=ts, location=location, side=side, weapon=weapon))
        if review := data.get("review"):
            reviewed += 1
            totals.update(review["counts"])
            node.setdefault("damage_checks", Counter()).update(review["counts"])
            for example in review["examples"]:
                if len(examples) < 10:
                    examples.append(dict(example, ts=ts, location=location))
        # 敌方统率包含阵形克制效果，匹配历史战况时需要保留双方阵形。
        formation = data.get("player_formation")
        lineup = node["lineups"].setdefault((formation, json.dumps(party, sort_keys=True)),
                                             dict(**party, player_formation=formation, battles=0, last_seen=ts))
        lineup["battles"] += 1
        seen = Counter()
        for member in party["members"]:
            profile = {k: v for k, v in member.items() if k != "position"}
            key = json.dumps(profile, sort_keys=True)
            enemies.setdefault(key, dict(**profile, battles=0, copies=0, last_seen=ts))
            seen[key] += 1
        for key, copies in seen.items():
            enemies[key]["battles"] += 1
            enemies[key]["copies"] += copies
        if battles == limit:
            break
    for node in nodes.values():
        node["lineups"] = sorted(node["lineups"].values(), key=lambda r: -r["battles"])
    return dict(server=server, battles=battles, nodes=list(nodes.values()), enemies=list(enemies.values()),
                ranged_review=dict(counts=opening, samples=samples),
                damage_review=dict(reviewed_battles=reviewed, counts=dict(totals), examples=examples))
