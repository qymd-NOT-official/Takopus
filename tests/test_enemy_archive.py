import json

from touken.enemy_archive import build_enemy_archive, encounters, record_encounters
from touken.sword_receipts import sync_receipts
from touken.telemetry import TelemetryStore


def event(path, request=False, **data):
    return dict(endpoint=path, direction="C->S" if request else "S->C", payload=data, status=200)


def battle(ts, level=5):
    row = dict(sword_id=101, level=level, hp_max=40, hp=3, serial_id=1234,
               equip_id1=12, max_soldier1=10, soldier1=0, mobile=33)
    enemy = dict(formation_id=4, party_name="甲部队", party={"2": row, "1": row})
    return event("/battle/battle", now_time=ts, enemy=enemy)


def route():
    return [event("/sally/sally", True, episode_id="1", field_id="4"),
            event("/sally/sally"), event("/sally/forward", square_id=17)]


def test_map_boundaries_and_missing_data():
    failed = event("/sally/eventsally", status=1)
    events = route() + [battle(1), battle(2), event("/sally/eventsally", True, event_id=9),
                        failed, battle(3), event("/sally/parallelpastsally", True, episode_id=1, field_id=4),
                        event("/sally/parallelpastsally"), event("/sally/parallelpaststartup", True),
                        event("/sally/parallelpaststartup"), event("/sally/parallelpastforward", square_id=3),
                        battle(4), event("/sally/eventsally", True, event_id=1, event_field_id=2,
                                         select_layer_id=72), event("/sally/eventsally"),
                        event("/sally/eventforward", square_id=9), battle(5)]
    assert [loc for _, loc, _ in encounters(events)] == [
        dict(mode="sortie", chapter=1, field=4, square=17), dict(mode="sortie", chapter=1, field=4),
        {}, dict(mode="yosari", chapter=1, field=4, square=3),
        dict(mode="event", event_id=1, field=2, floor=72, square=9)]
    assert not list(encounters([event("/battle/battle", now_time=1, enemy={}),
                                dict(battle(1), status=500),
                                dict(battle(1), endpoint="/battle/practicebattle")]))


def test_daily_sync_replay_does_not_inflate_battles(tmp_path):
    store = TelemetryStore(tmp_path / "book.db")
    events = route() + [battle(1798000000)]
    assert sync_receipts(events, store) == {"written": 1, "reconciled": 0}
    assert len(store.recent_events(event_type="enemy.observed")) == 1
    assert sync_receipts(events, store) == {"written": 0, "reconciled": 0}
    assert len(store.recent_events(event_type="enemy.observed")) == 1
    assert len(store.recent_events(event_type="battle.completed")) == 1
    book = build_enemy_archive(store, server="cn")
    assert book["battles"] == 1
    item, = book["enemies"]
    assert item["copies"] == 2 and item["battles"] == 1
    assert item["equipment"] == [dict(slot=1, equip_id=12, capacity=10)]
    assert item["observed_stats"] == {"atk": None, "def": None, "mobile": 33}
    assert "serial_id" not in json.dumps(book)
    assert [m["position"] for m in book["nodes"][0]["lineups"][0]["members"]] == [1, 2]


def test_location_enrichment_conflict_and_server_isolation(tmp_path):
    store = TelemetryStore(tmp_path / "book.db")
    record_encounters(store, encounters([battle(10)]), server="jp")
    for n in (17, 18):
        events = route()[:-1] + [event("/sally/forward", square_id=n), battle(10)]
        assert record_encounters(store, encounters(events), server="jp") == 0
    record_encounters(store, encounters(route()+[battle(11, 8)]), server="jp")
    book = build_enemy_archive(store, server="jp")
    assert book["battles"] == 2 and len(book["enemies"]) == 2
    node, = book["nodes"]
    assert node["location"]["square"] == 17 and len(node["lineups"]) == 2
    assert build_enemy_archive(store, server="cn")["battles"] == 0
    assert build_enemy_archive(store, server="jp", days=1)["battles"] == 0


def test_archive_api_routes_to_selected_book(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from panel import server

    stores = {s: TelemetryStore(tmp_path / (s + ".db")) for s in ("cn", "jp")}
    record_encounters(stores["jp"], encounters([battle(10)]), server="jp")
    monkeypatch.setattr(server, "_telemetry_store_for", stores.__getitem__)
    client = TestClient(server.app)
    path = "/api/data/enemy-archive"
    assert client.get(path).json()["battles"] == 0
    assert client.get(path + "?server=jp").json()["battles"] == 1
    assert client.get(path + "?server=other").status_code == 400
