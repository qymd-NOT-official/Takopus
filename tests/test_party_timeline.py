from datetime import datetime

from panel.party_timeline import party_history


class Store:
    def __init__(self):
        self.events = []

    def emit(self, kind, ts, run_id='r1', team=1, **fields):
        self.events.append(dict(id=len(self.events), event_type=kind, ts=ts, run_id=run_id,
                                payload=dict(team_no=team, **fields)))

    def recent_events(self, *, event_type, from_ts, to_ts, limit):
        return [e for e in self.events[::-1] if e["event_type"] == event_type
                and from_ts <= e["ts"] < to_ts][:limit]


def test_midnight_and_jp_window():
    store = Store()
    midnight = datetime(2026, 12, 24).timestamp()
    store.emit("expedition.dispatched", midnight - 5000, team=4, map_code="B1")
    store.emit("expedition.settled", midnight + 400, team=4, map_code="B1")
    store.emit("hanafuda.run_completed", midnight - 300, team=2)
    store.emit("hanafuda.run_completed", midnight + 50, team=None)
    cn = party_history(store, midnight + 500)
    assert [(s["team"], s["start"]) for s in cn] == [(4, midnight - 5000), (2, None)]
    assert cn[0]["end"] == midnight + 400
    assert party_history(store, midnight + 500, jp=True) == cn[:1]
    assert party_history(store, midnight + 14400) == cn[:1]


def test_only_active_run_can_have_an_open_loop():
    store = Store()
    now = datetime(2026, 12, 24, 11).timestamp()
    store.emit("sortie.loop_started", now - 500)
    store.emit("sortie.loop_started", now - 300, run_id="r2", team=3)
    store.emit("sortie.retreated_before_boss", now - 200, run_id="r2", team=3)
    store.emit("sortie.loop_started", now - 100, run_id="r2", team=3)
    assert len(party_history(store, now)) == 1
    rows = party_history(store, now, "r2")
    assert [(s["team"], s["start"], s["live"]) for s in rows] == [
        (3, now - 300, False), (3, now - 100, True)]


def test_unpaired_receipts_are_points():
    store = Store()
    now = datetime(2026, 12, 24, 17).timestamp()
    store.emit("expedition.dispatched", now - 300, map_code="B1")
    store.emit("expedition.settled", now - 200, map_code="D4")
    store.emit("hanafuda.run_completed", now - 150)
    assert [row["start"] for row in party_history(store, now)] == [None, None]
