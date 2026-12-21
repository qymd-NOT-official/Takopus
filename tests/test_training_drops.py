import sqlite3

from panel import training_drops as drops, training_plan


def test_partial_album_and_previous_ownership(monkeypatch):
    maps = training_plan._maps()
    state = dict(swords={"1": dict(sword_id=3, ranbu_level=8),
                         "2": dict(sword_id=4, ranbu_level=2)},
                 departures={"3": {"sword": {"sword_id": 116}}})
    monkeypatch.setattr(drops, "album", lambda: (set(), False))
    result = drops.compare(state, maps, False)
    assert result[1][0] == 0 and "大俱利伽罗" not in result[1][1]
    assert result[4][0] == 1 and "三日月宗近" in result[4][1]
    assert "小狐丸是否已收集待确认" in result[4][1]
    monkeypatch.setattr(drops, "album", lambda: ({"小狐丸"}, True))
    result = drops.compare(state, maps, False)
    assert result[1][0] == 0 and result[4][0] == 1 and result[5][0] == 2
    assert "补图鉴" in result[5][1]
    assert all(rank == 0 for rank, _ in drops.compare(state, maps, True).values())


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
