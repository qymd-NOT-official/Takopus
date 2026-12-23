import sqlite3

from panel import training_drops as drops, training_plan


def test_boss_sword_ids_only_list_boss_drops():
    by_id = {m["id"]: m for m in training_plan._maps()}
    assert by_id["map-1-4"]["boss_sword_ids"] == []
    assert by_id["map-4-4"]["boss_sword_ids"] == [3]
    assert by_id["map-5-4"]["boss_sword_ids"] == [3, 9]
    assert "boss_sword_ids" not in by_id["map-2-4"]
    assert "boss_sword_ids" not in by_id["map-3-4"]


def test_partial_album_and_previous_ownership(monkeypatch):
    maps = training_plan._maps()
    state = dict(swords={"1": dict(sword_id=3, ranbu_level=2),
                         "2": dict(sword_id=9, ranbu_level=8)},
                 departures={"3": {"sword": {"sword_id": 116}}})
    monkeypatch.setattr(drops, "album", lambda: (set(), False))
    result = drops.compare(state, maps, False)
    assert result[1] == (0, "国服王点掉落待核对，本图按练度评估。")
    assert result[4][0] == 1 and "三日月宗近" in result[4][1]
    assert "小狐丸" not in result[4][1]
    assert result[5][0] == 1 and "三日月宗近" in result[5][1]
    for removed in ("小狐丸", "巴形薙刀", "静形薙刀", "大俱利伽罗"):
        assert removed not in result[5][1]

    monkeypatch.setattr(drops, "album", lambda: (set(), True))
    state_empty = dict(swords={}, departures={})
    result = drops.compare(state_empty, maps, False)
    assert result[1] == (0, "国服王点掉落待核对，本图按练度评估。")
    assert result[4][0] == 2 and "三日月宗近" in result[4][1] and "小狐丸" not in result[4][1]
    assert result[5][0] == 2 and "岩融" in result[5][1] and "巴形薙刀" not in result[5][1]
    assert all(rank == 0 for rank, _ in drops.compare(state_empty, maps, True).values())


def test_album_completeness_and_unavailable_data(tmp_path):
    path = tmp_path / "telemetry.db"
    assert drops.album(path) == (set(), False)
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE sword_snapshots(id, completeness, owned, sword_count, source, captured_at)")
        db.execute("CREATE TABLE sword_snapshot_rows(snapshot_id, name_zh)")
        db.execute("INSERT INTO sword_snapshots VALUES (1, 'complete', 2, 2, 'album', 100)")
        db.execute("INSERT INTO sword_snapshot_rows VALUES (1, '小狐丸')")
        db.commit()
        assert drops.album(path) == ({"小狐丸"}, False)
        db.execute("INSERT INTO sword_snapshot_rows VALUES (1, '岩融')")
        db.commit()
        assert drops.album(path) == ({"小狐丸", "岩融"}, True)
