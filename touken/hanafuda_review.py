"""花札只看本期同队同装备的实战。王点结算时受伤不扣练级评价。"""
import json
import sqlite3
import time

from .event_points import _latest_calendar, _parse_server_time
from .honor_review import signature


class FlowerRun:
    """从本次出阵起逐战对经验。缺席后可能复归，不能按最后一战倒推。"""

    def __init__(self):
        self.team = None
        self.battles = 0
        self.valid = True

    def observe(self, body):
        if not self.valid:
            return None
        try:
            return self._observe(body)
        except (KeyError, TypeError, ValueError, AttributeError):
            self.valid = False
            return None

    def _observe(self, body):
        if self.team is None:
            party = body["player"]["party"]
            self.team = signature(party)
            if not self.team or len(self.team) != 6:
                raise ValueError
            self.members = {v[0]: dict(exp=0, missed=0, honors=0, level=int(party[k]["level"]))
                            for k, v in self.team.items()}
        result = body["result"]
        slots = result["player"]["party"]["slot"]
        credited = {}
        for row in slots.values():
            if row is None:
                continue
            sid = str(row["serial_id"])
            exp = row["get_exp"]
            if sid not in self.members or sid in credited or type(exp) is not int or exp < 0:
                raise ValueError
            credited[sid] = exp
        if not credited:
            raise ValueError
        self.battles += 1
        for sid, member in self.members.items():
            member["exp"] += credited.get(sid, 0)
            member["missed"] += not credited.get(sid)
            member["honors"] += str(result.get("mvp")) == sid
        finish = body["finish"]
        defeat = str(result["rank"]) == "6"
        if not defeat and not (finish["is_finish"] is True and str(finish["square_category"]) == "3"):
            return None
        clear = not defeat and str(result["enemy"]["life"]) == "0"
        if not clear and not defeat:
            return None
        return dict(team=self.team, battles=self.battles, clear=clear, members=self.members)


def _full_clear(review):
    return review["clear"] and not any(m["missed"] for m in review["members"].values())


def latest_review(store, archive, target, now=None):
    """只复用同一活动、同难度、同一组实例的最近一圈，允许轮换队长。"""
    now = time.time() if now is None else now
    latest = None
    try:
        slots = archive["formation"]["teams"][str(target)]["slots"]
        team = signature({k: archive["swords"][str(s)] for k, s in slots.items()})
        if not team or len(team) != 6:
            return None
        calendar = _latest_calendar(store)
        if not calendar:
            return None
        periods = {str(e["event_id"]): _parse_server_time(e.get("start_at"))
                   for e in calendar["events"] if isinstance(e, dict) and e.get("event_id")
                   and (_parse_server_time(e.get("end_at")) or 0) > now}
        current = {v[0] for v in team.values()}
        tried = set()
        for ts, payload in store._conn().execute(
                "SELECT ts,payload FROM events WHERE event_type='enemy.observed' AND ts<=? "
                "ORDER BY ts DESC,id DESC LIMIT 500", (now,)):
            if '"hanafuda"' not in payload:
                continue
            data = json.loads(payload)
            location = data.get("location", {})
            start = periods.get(str(location.get("event_id")))
            if (not start or ts < start or data.get("server") != "cn"
                    or location.get("mode") != "event" or location.get("field") != 4):
                continue
            review = data.get("hanafuda")
            if not review:
                continue
            if latest is None:
                if sorted(review["team"].values()) != sorted(team.values()) or set(review["members"]) != current:
                    continue
                if _full_clear(review):
                    return review
                latest = review
                event = location["event_id"]
                continue
            # 只回看同一期、只换一振且今天仍能原装复现的队。每套以最近一次为准。
            ids = frozenset(review["members"])
            if location["event_id"] != event or len(ids) != 6 or len(ids & current) != 5:
                continue
            added, = ids - current
            if ids in tried or added not in archive["swords"]:
                continue
            past = review["team"]
            if {v[0] for v in past.values()} != ids or signature(
                    {k: archive["swords"][v[0]] for k, v in past.items()}) != past:
                continue
            tried.add(ids)
            if _full_clear(review):
                removed, = current - ids
                return dict(latest, restore=(removed, added))
    except (KeyError, TypeError, ValueError, AttributeError, sqlite3.Error):
        return latest
    return latest
