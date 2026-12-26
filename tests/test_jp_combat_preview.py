import json

from touken.jp_combat_preview import preview, snapshot
from touken.jp_ledger import JpLedgerSession
from touken.netlog import Transaction
from touken.telemetry import TelemetryStore


def party():
    return dict(now="2026-12-26 14:44:19", status=0,
                party={"1": {"slot": {"1": {"serial_id": 11}}}},
                sword={"11": {"serial_id": 11, "sword_id": 37, "atk": 15, "def": 30,
                              "mobile": 36, "level": 8, "fatigue": 43, "equip_serial_id1": 7,
                              "equip_serial_id2": None, "equip_serial_id3": None,
                              "horse_serial_id": None}},
                equip={"7": {"equip_id": 30, "soldier": 6}})


def feed(session, payload):
    session.feed(Transaction("https://example.org/sally", "GET", "/sally", None,
                             json.dumps(payload).encode()))


def test_shinano_replay_and_equipment_only_changes(tmp_path):
    store = TelemetryStore(tmp_path / "jp.db")
    session = JpLedgerSession(store)
    assert not preview(store, 1, 0, "方阵")["members"]
    payload = party()
    feed(session, payload)
    feed(session, payload)
    assert len(store.recent_events(event_type="jp.combat_party")) == 1
    assert not preview(store, 2, 0, "方阵")["members"]
    for enemy, ours, band in (("方阵", "横队", (2, 3)), ("横队", "鹤翼", (3, 5))):
        member, = preview(store, 1, 0, enemy)["members"]
        assert member["shots"] == ["铳兵"]
        estimate = next(e for e in member["estimates"] if e["formation"] == ours)
        assert estimate["normal"] == band
        assert estimate["double_ceiling"] == 2 * band[1]
    payload["now"] = "2026-12-26 14:45:40"
    payload["equip"]["7"]["soldier"] = 0
    feed(session, payload)
    feed(session, party())  # 晚到的旧快照不能盖掉新记录
    assert not preview(store, 1, 0, "方阵")["members"][0]["estimates"]
    store.close()


def test_missing_gear_and_unknown_horse_never_assumed_empty(tmp_path):
    store = TelemetryStore(tmp_path / "jp.db")
    session = JpLedgerSession(store)
    data = party()
    data["sword"]["11"]["horse_serial_id"] = 99
    feed(session, data)
    assert not preview(store, 1, 0, "方阵")["members"][0]["estimates"]
    data = party()
    del data["equip"]
    assert snapshot(data)["1"][0]["incomplete"]
    store.close()
