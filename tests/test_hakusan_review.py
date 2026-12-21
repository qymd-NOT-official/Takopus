"""白山治疗只做离线判断，不启动游戏。"""
import pytest

from touken.hakusan_review import assess, review


def sword(serial, number, hp, *, at=1, fatigue=70, gear=11):
    return dict(serial_id=str(serial), sword_id=str(number), hp=str(hp), hp_max="100",
                observed_at=at, fatigue=str(fatigue), equip_serial_id1=gear)


def archive(*rows):
    return {"swords": {r["serial_id"]: r for r in rows}}


normal = sword(1, 164, 100)
extreme = sword(2, 165, 100)
crane = sword(3, 131, 1)
heishi = sword(4, 208, 1)


def test_preference_is_explicit_and_tied_to_instances():
    state = archive(normal, extreme, crane, heishi)
    assert assess(state, 3, [1, 2]).healer == 2
    assert assess(state, 3, [1, 2], preserve_medium=True).healer == 1
    assert assess(state, 4, [1, 2]).status == "ordinary"
    assert assess(state, 4, [1, 2], costly=True).healer == 2
    assert assess(state, 4, [1], preserve_medium=True).status == "unknown"
    assert assess(state, 3, []).status == "unavailable"
    result = assess(state, 3, [2], preserve_medium=True)
    assert result.status == "preview" and "不自动刷伤" in result.reason
    assert assess(state, 3, [1], player_control=True).status == "player"


@pytest.mark.parametrize("hp", [31, 50, 72, 94, 100])
def test_no_healing_below_heavy_threshold(hp):
    state = archive(sword(3, 131, hp), normal)
    assert assess(state, 3, [1], preserve_medium=True).status == "unneeded"


def test_healer_conditions_and_no_charm_requirement():
    tired = sword(5, 164, 100, fatigue=19)
    ready = sword(6, 164, 100, fatigue=20)
    hurt = sword(7, 164, 1)
    state = archive(crane, tired, ready, hurt, sword(8, 165, 100, gear=None))
    assert assess(state, 3, [5]).status == "rest"
    assert assess(state, 3, [7]).status == "unavailable"
    assert assess(state, 7, [6]).status == "unavailable"
    assert assess(state, 3, [8]).status == "equipment"
    assert assess(archive(normal, dict(crane, equip_serial_id1=None)), 3, [1]).status == "equipment"
    result = assess(state, 3, [7, 5, 6], preserve_medium=True)
    assert result.status == "preview" and result.healer == 6


@pytest.mark.parametrize("hp, threshold, expected", [
    (1, "heavy", "heavy"), (25, "heavy", "heavy"),
    (86, "light", "threshold"), (86, "medium", "recheck"),
    (100, "light", "recheck"),
])
def test_actual_home_hp_beats_expected_skill_result(hp, threshold, expected):
    home = archive(sword(4, 208, hp, at=2))
    assert review(archive(heishi), home, 4, threshold=threshold).status == expected


def test_preserve_medium_never_weakens_original_policy():
    before = archive(crane)
    def result(hp, threshold):
        return review(before, archive(sword(3, 131, hp, at=2)), 3,
                      threshold=threshold, preserve_medium=True).status
    assert result(33, "medium") == "threshold"
    assert result(33, "heavy") == "recheck"
    assert result(86, "heavy") == "overhealed"


def test_stale_missing_changed_and_takeover():
    before = archive(crane)
    for home in [None, before, archive(sword(9, 131, 100, at=2)),
                 archive(sword(3, 208, 100, at=2))]:
        assert review(before, home, 3, threshold="heavy").status == "unknown"
    assert review(before, None, 3, threshold="heavy", player_control=True).status == "player"
