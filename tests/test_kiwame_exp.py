from touken.kiwame_exp import curves, estimate, with_estimates
from touken.sword_db import find_by_name


def row(name, exp, form="normal"):
    return dict(sword_catalog_id=find_by_name(name, False)[0], exp=exp, form_status=form)


def test_curves_are_complete_and_distinguish_both_uchigatana_types():
    for steps in curves().values():
        assert len(steps) == 99 and steps[0] == 0 and steps[34] == 1241685
        assert all(a < b for a, b in zip(steps, steps[1:]))
    for name, threshold in [("小夜左文字", 62630126), ("骨喰藤四郎", 68944109),
                            ("后家兼光", 75270591), ("和泉守兼定", 81489074),
                            ("小狐丸", 87829556), ("萤丸", 94185039)]:
        assert estimate(row(name, threshold - 1))["projected"] == 98
        assert estimate(row(name, threshold))["projected"] == 99


def test_only_subtract_training_exp_before_return():
    assert estimate(row("小夜左文字", 445299))["projected"] is None
    assert estimate(row("小夜左文字", 445300))["projected"] == 1
    assert estimate(row("小夜左文字", 11073010))["projected"] == 50
    assert estimate(row("小夜左文字", 10627710, "kiwame"))["projected"] == 50
    assert estimate(row("白山吉光", 907800))["approximate"]


def test_incomplete_and_duplicate_records_stay_independent():
    entries = [row("后家兼光", None), row("后家兼光", 648800), row("后家兼光", 999999, "unknown"), {}]
    result = with_estimates(dict(entries=entries))
    assert [r["kiwame_exp"] is None for r in result["entries"]] == [True, False, True, True]
    assert "kiwame_exp" not in entries[1]
