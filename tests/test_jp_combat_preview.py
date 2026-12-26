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


def test_same_defense_different_enemy_hp_caps_each_shot(tmp_path):
    from touken.jp_ranged_gear import plan
    store = TelemetryStore(tmp_path / "jp.db")
    data = party()
    data["sword"]["11"].update(level=90, atk=48)
    data["equip"]["7"]["serial_id"] = 7
    JpLedgerSession(store).feed(Transaction("https://example.org/party/list", "GET",
                                           "/party/list", None, json.dumps(data).encode()))
    results = preview(store, 1, 0, "方阵")
    assert results["targets"][:6] == ((7, 22), (7, 13), (5, 30), (5, 42), (10, 13), (10, 22))
    for index, sid, hp in ((0, 100101, 25), (5, 100102, 27), (2, 100201, 34),
                           (6, 100202, 36), (7, 100102, 27)):
        trial = plan(store, 1, index, "横队", "方阵")
        assert trial["enemy"] == results["enemies"][index]
        assert trial["enemy"]["sword_id"] == sid
        assert trial["target_hp"] == hp
        assert trial["members"][0]["after"] == (hp, hp)
    store.close()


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

def test_ranged_gear_shares_only_free_stock_and_requires_current_list(tmp_path):
    from touken.jp_ranged_gear import free_stock, plan
    store = TelemetryStore(tmp_path / "jp.db")
    session = JpLedgerSession(store)
    data = party()
    data["sword"]["11"]["equip_serial_id1"] = None
    data["sword"]["12"] = dict(data["sword"]["11"], serial_id=12, sword_id=19, atk=35)
    data["sword"]["13"] = dict(data["sword"]["11"], serial_id=13, equip_serial_id1=7)
    data["party"]["1"]["slot"]["2"] = {"serial_id": 12}
    data["equip"]["7"]["serial_id"] = 7
    data["equip"]["8"] = dict(serial_id=8, equip_id=27, soldier=1)
    data["equip"]["9"] = dict(serial_id=9, equip_id=27, soldier=0)
    assert free_stock(data) == [0, 1, 0]
    path = "/party/list"
    session.feed(Transaction("https://example.org"+path, "GET", path, None, json.dumps(data).encode()))
    first, second = plan(store, 1, 0, "横队", "方阵")["members"]
    assert not first["changes"]
    assert second["after"] == (8, 12)
    assert len(second["changes"]) == 1
    assert second["changes"][0]["after"] == "弓兵·特上"
    data["now"] = "2026-12-26 14:45:40"
    feed(session, data)
    assert not plan(store, 1, 0, "横队", "方阵")["members"]
    store.close()


def test_ranged_gear_rescores_all_shots_keeps_utility_and_skips_equal_upgrade(tmp_path):
    from touken.jp_ranged_gear import plan
    store = TelemetryStore(tmp_path / "jp.db")
    session = JpLedgerSession(store)
    data = party()
    data["sword"]["12"] = dict(data["sword"]["11"], sword_id=19, serial_id=12,
                                atk=25, equip_serial_id1=None, equip_serial_id2=8)
    data["sword"]["13"] = dict(data["sword"]["11"], serial_id=13, equip_serial_id1=9)
    data["party"]["1"]["slot"].update({"2": {"serial_id": 12}, "3": {"serial_id": 13}})
    data["equip"] = {str(i): dict(serial_id=i, equip_id=n, soldier=6)
                     for i, n in enumerate((26, 25, 9, 27, 27, 30), 7)}
    session.feed(Transaction("https://example.org/party/list", "GET", "/party/list", None,
                             json.dumps(data).encode()))
    a, b, c = plan(store, 1, 0, "横队", "方阵")["members"]
    assert a["before"] == a["after"] == (2, 3) and not a["changes"]
    assert b["after"][0] > 2 * b["before"][0]
    assert [change["before"] for change in b["changes"]] == ["空格", "弓兵·中"]
    assert not c["changes"]
    store.close()
