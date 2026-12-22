from itertools import product

from panel import koban_outlook as k


def inventory(big=203, mid=73, small=35):
    boxes = {"小判箱·" + size: dict(count=n, value_each=v)
             for size, n, v in zip("大中小", (big, mid, small), (700, 400, 200))}
    return dict(resources={"小判": dict(count=1035886)}, koban_boxes=boxes,
                koban_reserve=big*700 + mid*400 + small*200)


def test_boxes_boundaries():
    for a, b, c in product([0, 1, 7], repeat=3):
        options = [(700*i+400*j+200*l, i+j+l) for i, j, l in
                   product(range(a+1), range(b+1), range(c+1))]
        for gap in range(1, max(options)[0]+104, 79):
            best = min((x for x in options if x[0] >= gap), default=None)
            plan = k.boxes_for(gap, inventory(a, b, c)["koban_boxes"])
            assert (plan and plan[0]) == (best and best[0])
            if plan:
                assert sum(int(item.split()[-1]) for item in plan[1].split("、")) == best[1]
    assert k.boxes_for(50, {}) is None


def test_template_skips_reserved_teams_and_boxes_do_not_count_twice(monkeypatch):
    monkeypatch.setattr(k.game_sword_archive, "read_archive", lambda _: {})
    monkeypatch.setattr(k.scheduler, "load_config", lambda: {"automation": {"teams": [2, 3, 4]}})
    monkeypatch.setattr(k, "members", lambda state, team: [
        dict(sword_type="打刀", injury=None, level=90, fatigue=2 if team == 3 else 100)]*6)
    report = k.compare(inventory(), 88200, 14, 1000000, 3, None, set(), 360)
    assert "1,125,986" in str(report["cash"]) and "52,314" in str(report["cash"])
    assert not report["fallback"] and "1,000,086" in str(report["routes"]) and "6 振" in report["warning"]
    assert "4,700" in str(report["routes"]) and "11 轮后，部队2 跑 D4 即可" in str(report["routes"])
    alone = k.compare(inventory(), 88200, 14, 1000000, 3, None, {2}, 20)
    assert "部队2" not in str(alone["routes"]) and "2,400" in str(alone["routes"])
    assert not alone["fallback"]
    assert "仍差 50,314" in str(alone["routes"])
    assert not k.compare(inventory(), 88200, 14, 0, 3, None, set(), 360)["routes"]
    assert k.compare({}, 1, 1, 100, 3, None, set(), 1) is None


def test_last_returns_are_strictly_before_close():
    lanes = {2: ["A", "A"], 4: ["B"]}
    maps = {"A": {"小判": 200, "duration_min": 90},
            "B": {"小判": 700, "duration_min": 360}}
    assert k.project(lanes, maps, 500, 0) == (0, {}, 0)
    assert k.project(lanes, maps, 500, 6) == (0, {2: ["A", "A"]}, 400)
    assert k.project(lanes, maps, 400, 6.1) == (0, {4: ["B"]}, 700)
    assert k.project(lanes, maps, 1300, 25.5) == (1, {}, 1100)
    assert k.project(lanes, maps, 1300, 25.6) == (1, {2: ["A"]}, 1300)


def test_only_unfunded_tickets_get_a_box_fallback(monkeypatch):
    monkeypatch.setattr(k.game_sword_archive, "read_archive", lambda _: {})
    monkeypatch.setattr(k.scheduler, "load_config", lambda: {})
    monkeypatch.setattr(k, "members", lambda *_: [
        dict(sword_type="打刀", injury=None, level=90, fatigue=100)]*6)
    stock = inventory()
    stock["resources"]["小判"]["count"] = 100
    def plan(hours):
        return k.compare(stock, 500, 1, 1000000, 3, None, {2}, hours)

    assert "中箱 × 1" in plan(0)["fallback"]
    assert "小箱 × 1" in plan(3)["fallback"]
    assert not plan(4)["fallback"]
    stock["koban_reserve"] = 0
    stock["koban_boxes"] = {}
    assert "票费还差 200" in plan(3)["fallback"]
