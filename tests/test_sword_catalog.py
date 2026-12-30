import pytest

from scripts.check_sword_catalog import check_catalog
from touken import sword_db


def row(number, base, name, stage=0):
    return ",".join(map(str, [number, base, name, "", stage, 0, 4, 4, 5] + [0] * 25 + [3]))


def test_catalog_diff_reports_new_forms_and_conflicts_without_overwriting():
    issues = check_catalog("\n".join([
        row(3, 3, "三日月宗近"), row(4, 3, "三日月宗近", 2),
        row(108, 107, "髭切", 1), row(111, 107, "髭切", 2),
        row(260, 260, "旧名"), row(263, 262, "桃太郎祐定", 2),
        row(800, 800, "新刀"), row(901, 901, "特殊"), row(90001, 90001, "助战"),
    ]))
    assert [s for s in issues if not s.startswith("本期资料未见")] == [
        "同号异名 260 旧名（名册为 狐ヶ崎為次）",
        "新增极化 263 桃太郎祐定（初 262）",
        "新增刀剑 800 新刀 太刀 5花 3槽",
    ]
    assert sword_db.find_by_id(800) is None


def test_zero_book_number_is_not_the_empty_game_slot():
    key, info = sword_db.find_by_book_number(0)
    assert info["name"] == "童子切安綱 剥落"
    assert sword_db.find_game_sword(900) == (key, info, "normal")
    assert not sword_db.find_game_sword(0)
    assert not sword_db.find_game_sword(901)
    assert not sword_db.find_by_book_number(900)
    data = row(900, 900, info["name"]) + ",0" * 9
    assert not any("900" in s for s in check_catalog(data))
    assert any("番号待核对" in s for s in check_catalog(data[:-1] + "1"))


def test_catalog_diff_checks_metadata_and_translation():
    issues = check_catalog(row(268, 268, "厳島の友成"))
    assert "译名待核对 268 厳島の友成（暂用原名）" in issues
    assert "资料待核对 268 厳島の友成 rarity 4 → 5" in issues


@pytest.mark.parametrize("table", ["", None, "3,3", "\n".join([row(3, 3, "刀")] * 2)])
def test_invalid_catalog(table):
    with pytest.raises(ValueError):
        check_catalog(table)


def test_recent_swords_by_number_and_name():
    for number, name, kind in [(260, "狐ヶ崎為次", "太刀"), (262, "桃太郎祐定", "大太刀"),
                               (264, "朝倉藤四郎", "短刀"), (266, "八八王国吉", "太刀"),
                               (268, "厳島の友成", "太刀")]:
        key, info, form = sword_db.find_game_sword(number)
        assert (info["name"], info["type"], form) == (name, kind, "normal")
        assert sword_db.find_by_name(name, fuzzy=False)[0] == key
    assert sword_db.find_by_name("朝仓藤四郎", fuzzy=False)[1]["name"] == "朝倉藤四郎"
