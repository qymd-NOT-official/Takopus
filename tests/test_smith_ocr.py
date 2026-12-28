import unittest
from unittest.mock import patch

from touken import sword_db
from touken.flows.smith import SmithMixin
from touken.flows.report_judge import Verdict
from touken.device_adapter import Point


class _FakeMaa:
    def __init__(self):
        self.rois = []

    def ocr_all(self, roi):
        self.rois.append(roi.to_list())
        if roi.to_list() == [120, 215, 240, 30]:
            return [("笑面青江", roi.center)]
        return []


class SmithOcrTests(unittest.TestCase):
    def test_scan_whitelist_reads_the_dedicated_name_strip(self):
        sword_id, _ = sword_db.find_by_name("笑面青江")
        flow = SmithMixin()
        flow.device = _FakeMaa()

        result = flow._scan_whitelist_row({sword_id})

        self.assertEqual(result, ("笑面青江", 195))
        self.assertEqual(flow.device.rois[0], [120, 215, 240, 30])


class _RevealFakeMaa:
    """收刀用：popup 区永远干净；整屏 OCR 出 reveal_tokens；锻刀状况标题按状态出"""

    def __init__(self, reveal_tokens, on_status_after=2):
        self.reveal_tokens = reveal_tokens
        self.on_status_after = on_status_after
        self.shots = 0
        self.clicked = []

    def screenshot(self, force=False):
        self.shots += 1

    def click(self, pt):
        self.clicked.append((pt.x, pt.y))

    def ocr(self, expected, roi, match_mode="exact"):
        if expected == "锻刀状况" and self.shots > self.on_status_after:
            return Point(640, 70)
        return None

    def ocr_all(self, roi):
        if roi.to_list() == [0, 90, 1280, 630]:  # 整屏认人区
            return list(self.reveal_tokens)
        return []  # 氪金弹窗区没字

    def template_match(self, template, roi=None, threshold=0.8):
        return None


class ForgeCollectRecognitionTests(unittest.TestCase):
    def test_find_by_name_fuzzy_switch(self):
        self.assertIsNotNone(sword_db.find_by_name("源清磨"))  # 模糊兜底认对错字
        self.assertIsNone(sword_db.find_by_name("源清磨", fuzzy=False))

    def test_display_name_corrects_ocr_typos_for_logs(self):
        # 换队长/换人日志用：漏字补全成标准名，认不出原样返回
        self.assertEqual(sword_db.display_name("夜左文字"), "小夜左文字")
        self.assertEqual(sword_db.display_name("研藤四郎"), "药研藤四郎")
        self.assertEqual(sword_db.display_name("？？天书？？"), "??天书??")  # 认不出返回清洗后原文

    def test_collect_slot_without_log_hit_still_collects(self):
        flow = SmithMixin()
        flow.device = _RevealFakeMaa([])  # 获得画面干净

        with patch("touken.flows.smith.time.sleep"):
            collected, sword = flow._collect_slot(205)

        self.assertTrue(collected)
        self.assertIsNone(sword)  # 日志没认领到就不编，手记记「结果未记录」

    def test_collect_slot_resolves_name_from_forge_log(self):
        """书法字认不出时，收炉结果从游戏日志 /forge/complete 认领
        （响应直接带 sword_id，2026-10-21 真机核实）。"""
        import time as _time
        flow = SmithMixin()
        flow.device = _RevealFakeMaa([])  # 获得画面没字
        flow._forge_events = lambda: [
            {"endpoint": "/forge/complete", "direction": "C->S", "status": 200,
             "payload": {"slot_no": "1"}, "ts": "2026-10-21 12:00:00"},
            {"endpoint": "/forge/complete", "direction": "S->C", "status": 200,
             "payload": {"status": "0", "sword_id": "87",
                         "serial_id": "32349911",
                         "is_first_get_sword": "False",
                         "now_time": _time.time()},
             "ts": "2026-10-21 12:00:01"},
        ]

        with patch("touken.flows.smith.time.sleep"):
            collected, sword = flow._collect_slot(205)

        self.assertTrue(collected)
        self.assertEqual(sword["sword_id"], "touken_087_yamato_no_kami_yasusada")
        self.assertEqual(sword["name"], "大和守安定")
        self.assertEqual(sword["serial_id"], 32349911)
        self.assertFalse(sword["is_first_get_sword"])

    def test_read_countdown_parses_and_misses(self):
        flow = SmithMixin()

        class _TimerMaa:
            def __init__(self, tokens):
                self.tokens = tokens

            def screenshot(self, force=False):
                pass

            def ocr_all(self, roi):
                return self.tokens

        flow.device = _TimerMaa([("01:27:30", Point(500, 300))])
        self.assertEqual(flow._read_countdown(205), ("1:27:30", 5250))
        flow.device = _TimerMaa([("空闲中", Point(500, 300))])
        self.assertIsNone(flow._read_countdown(205))
        self.assertIsNone(flow._watch_hit(("1:27:30", 5250), set()))

    def test_read_countdown_without_colons(self):
        """OCR 吃掉冒号时按纯数字串从右切 秒/分/时（2026-10-19 误判点火失败现场）"""
        flow = SmithMixin()

        class _TimerMaa:
            def __init__(self, tokens):
                self.tokens = tokens

            def screenshot(self, force=False):
                pass

            def ocr_all(self, roi):
                return self.tokens

        flow.device = _TimerMaa([("02", Point(0, 0)), ("剩余时间", Point(0, 0)),
                              ("59", Point(0, 0)), ("53", Point(0, 0))])
        self.assertEqual(flow._read_countdown(205), ("2:59:53", 10793))
        # 位数不够（读丢了）或分秒超界（不是倒计时）都不算数
        flow.device = _TimerMaa([("完成", Point(0, 0)), ("00", Point(0, 0))])
        self.assertIsNone(flow._read_countdown(205))
        flow.device = _TimerMaa([("997788", Point(0, 0))])
        self.assertIsNone(flow._read_countdown(205))
        self.assertIsNone(flow._watch_hit(("1:27:30", 5250), {5400}))  # 差 150s 超出容忍
        self.assertEqual(flow._watch_hit(("1:27:30", 5250), {5340}), "1:27:30")

    def test_read_countdown_drops_garbage_tokens_with_digits(self):
        """行内垃圾 token 带数字时整枚丢弃（2026-11-05 '9二' 前缀把数字串
        撑成 7 位，点着的炉被判点火失败的现场）。"""
        flow = SmithMixin()

        class _TimerMaa:
            def __init__(self, tokens):
                self.tokens = tokens

            def screenshot(self, force=False):
                pass

            def ocr_all(self, roi):
                return self.tokens

        flow.device = _TimerMaa([("9二", Point(0, 0)), ("剩余时间", Point(0, 0)),
                                 ("01", Point(0, 0)), ("29", Point(0, 0)),
                                 ("48", Point(0, 0))])
        self.assertEqual(flow._read_countdown(345), ("1:29:48", 5388))
        # 标签和小时位合并成一枚时不能丢小时：全文兜底仍读 1:29:48
        flow.device = _TimerMaa([("剩余时间01", Point(0, 0)), ("29", Point(0, 0)),
                                 ("48", Point(0, 0))])
        self.assertEqual(flow._read_countdown(345), ("1:29:48", 5388))
        # 纯数字垃圾 token 混进来还是撑爆位数，读不出（宁缺毋猜）
        flow.device = _TimerMaa([("9", Point(0, 0)), ("剩余时间", Point(0, 0)),
                                 ("01", Point(0, 0)), ("29", Point(0, 0)),
                                 ("48", Point(0, 0))])
        self.assertIsNone(flow._read_countdown(345))


class _ForgeHost(SmithMixin):
    """锻刀主流水的测试宿主：三炉全完成待收、刀位满（每炉第一次收失败→刀解腾位→再收）。
    刀位满时收一刀要烧 2 次循环，3 收×2 + 3 点火 = 9 次；旧上限 range(6) 会在
    收完 3 炉后烧光次数，点火一炉都排不上（2026-08-23 日课只收不锻的 bug）。"""

    def __init__(self):
        self.device = _RevealFakeMaa([])
        self.current_location = None
        self.completed = [205, 345, 475]  # 待收炉队列（cy）
        self.collect_calls = {}           # cy → 已尝试收的次数
        self.ignited = 0

    def navigate_to_stream(self, loc):
        self.current_location = loc
        yield f"导航到{loc}"

    def _scan_slots(self):
        if self.completed:
            return ("完成", self.completed[0])
        if self.ignited < 3:
            return ("空闲中", 205)
        return None

    def _collect_slot(self, cy):
        self.collect_calls[cy] = self.collect_calls.get(cy, 0) + 1
        if self.collect_calls[cy] == 1:
            return (False, None)  # 刀位满，弹氪金窗
        self.freed = False
        self.completed.remove(cy)
        return (True, None)

    def dismantle_stream(self, max_dismantle=1, _from_forge=False):
        yield "分解完成 1 把"

    def _read_capacity(self):
        return (200, 200) if self.completed and not getattr(self, "freed", False) else (199, 200)

    def _back_to_status(self):
        self.freed = True
        return True

    def _start_forge(self, cy, recipe=None, *, ten=False, event_recipe=False, prefer_event_recipe=False):

        self.ignited += 1
        return True

    def _read_countdown(self, cy):
        return None

    def _capture_inventory(self, phase=""):
        return
        yield

class ForgeAttemptBudgetTests(unittest.TestCase):
    def test_full_inventory_collects_still_leave_budget_to_ignite(self):
        host = _ForgeHost()
        with patch("touken.flows.smith.time.sleep"):
            messages = list(host.forge_stream(times=3, capacity_action="dismantle"))

        self.assertEqual(host.completed, [])      # 三炉都收了
        self.assertEqual(host.ignited, 3)         # 且三炉都点了火（旧上限下这里是 0）
        self.assertTrue(any("点了 3 炉" in m for m in messages))


class ForgeStartedPayloadTests(unittest.TestCase):
    def test_started_event_carries_recipe(self):
        """锻刀手记的配方展示/成本估算全靠 started 事件带配方
        （曾只记 slot，履历配方全是 ?/?/?/?）。"""

        class Host(_ForgeHost):
            def __init__(self):
                super().__init__()
                self.events = []

            def record_event(self, kind, **kw):
                self.events.append((kind, kw))
                return len(self.events)

            def record_resource_change(self, *args, **kw):
                pass

        host = Host()
        with patch("touken.flows.smith.time.sleep"):
            list(host.forge_stream(times=3, capacity_action="dismantle"))

        started = [kw for kind, kw in host.events if kind == "forge.started"]
        self.assertEqual(len(started), 3)
        for payload in started:  # 宿主没配置 → 回落默认 700×4
            self.assertEqual([payload[k] for k in
                              ("charcoal", "steel", "coolant", "file")],
                             [700, 700, 700, 700])


class _LimitedForgeMaa:
    """限锻确认窗现场（issue#7）：点火后先弹「是否进行锻刀？」，
    点【是】才回状况页；不限锻时状况页直接出现"""

    def __init__(self, popup):
        self.popup = popup
        self.clicked = []

    def screenshot(self, force=False):
        pass

    def click(self, pt):
        self.clicked.append((pt.x, pt.y))
        if (pt.x, pt.y) == (660, 380):  # 【是】
            self.popup = False

    def ocr(self, expected, roi, match_mode="exact"):
        if expected == "锻刀资源投入":
            return Point(640, 70)
        if expected == "锻刀状况":
            return None if self.popup else Point(640, 70)
        if self.popup and expected == "是否进行锻刀":
            return Point(640, 300)
        if self.popup and expected == "是" and match_mode == "exact":
            return Point(660, 380)
        return None

    def ocr_all(self, roi):
        # 配比页四行当前值都是 700（与默认配方一致 → _apply_recipe 全部跳过）
        if roi.to_list()[0] == 670:
            return [("700", Point(800, 200))]
        if roi.to_list()[0] == 1150:
            return [("42", Point(1200, 480))]
        if roi.to_list() == [150, 150, 630, 110] and not self.popup:
            return [("01:30:00", Point(400, 205))]
        return []


class StartForgeLimitedCampaignTests(unittest.TestCase):
    def test_popup_is_confirmed_with_yes(self):
        flow = SmithMixin()
        flow.device = _LimitedForgeMaa(popup=True)

        with patch("touken.flows.smith.time.sleep"):
            ok = flow._start_forge(205)

        self.assertTrue(ok)
        self.assertEqual(flow.device.clicked, [(850, 205), (1146, 608), (660, 380)])

    def test_no_popup_unchanged(self):
        flow = SmithMixin()
        flow.device = _LimitedForgeMaa(popup=False)

        with patch("touken.flows.smith.time.sleep"):
            ok = flow._start_forge(205)

        self.assertTrue(ok)
        self.assertEqual(flow.device.clicked, [(850, 205), (1146, 608)])


class RecipeValidationTests(unittest.TestCase):
    def test_override_beats_config_and_range_is_enforced(self):
        flow = SmithMixin()
        flow.config = {"forge": {"recipe": [350, 350, 350, 350]}}
        self.assertEqual(flow._forge_recipe(), [350, 350, 350, 350])
        self.assertEqual(flow._forge_recipe([300, 300, 300, 300]),
                         [300, 300, 300, 300])
        # 越界（键盘只接受三位数，下限 10）/ 缺项 → 回落配置；配置也坏 → 700×4
        self.assertEqual(flow._forge_recipe([5, 300, 300, 300]),
                         [350, 350, 350, 350])
        self.assertEqual(flow._forge_recipe([1000, 300, 300, 300]),
                         [350, 350, 350, 350])
        flow.config = {"forge": {"recipe": [1, 2, 3]}}
        self.assertEqual(flow._forge_recipe(), [700, 700, 700, 700])


class _RecipeMaa:
    """配比页现场：行 OCR 出当前值；点行数字区开键盘（顶部 OCR 出资源名）；
    敲数字入缓冲；点「输入」(640,602) 把缓冲写回该行并关窗"""

    def __init__(self, current, broken_row=None):
        self.current = dict(current)
        self.broken_row = broken_row  # 模拟某行键盘打不开
        self.dialog = None
        self.digits = ""
        self.clicked = []

    _ROWS = {"木炭": 221, "玉钢": 353, "冷却材": 486, "砥石": 617}

    def screenshot(self, force=False):
        pass

    def ocr(self, expected, roi, match_mode="exact"):
        if expected == "锻刀资源投入" and self.dialog is None:
            return Point(640, 70)
        if self.dialog is not None and expected == self.dialog:
            return Point(557, 198)
        return None

    def ocr_all(self, roi):
        if self.dialog is None:
            for name, y in self._ROWS.items():
                if roi.to_list() == [670, y - 62, 252, 124]:
                    return [(str(self.current[name]), Point(800, y))]
        return []

    def click(self, pt):
        pos = (pt.x, pt.y)
        self.clicked.append(pos)
        if self.dialog is None and pos[0] == 700:
            for name, y in self._ROWS.items():
                if pos[1] == y and name != self.broken_row:
                    self.dialog = name
                    self.digits = ""
            return
        if self.dialog is not None and pos == (640, 602):  # 输入
            self.current[self.dialog] = int(self.digits)
            self.dialog = None
            return
        if self.dialog is not None:
            for d, p in SmithMixin._KEYPAD.items():
                if pos == p:
                    self.digits += d


class ApplyRecipeTests(unittest.TestCase):
    def test_rows_already_matching_are_skipped(self):
        flow = SmithMixin()
        flow.config = {"forge": {}}
        flow.device = _RecipeMaa({"木炭": 700, "玉钢": 700, "冷却材": 700, "砥石": 700})
        with patch("touken.flows.smith.time.sleep"):
            self.assertTrue(flow._apply_recipe([700, 700, 700, 700]))
        self.assertEqual(flow.device.clicked, [])  # 一致就一下都不点

    def test_mismatching_rows_get_typed_in_full(self):
        flow = SmithMixin()
        flow.config = {"forge": {}}
        flow.device = _RecipeMaa({"木炭": 700, "玉钢": 300, "冷却材": 700, "砥石": 300})
        with patch("touken.flows.smith.time.sleep"):
            self.assertTrue(flow._apply_recipe([300, 300, 300, 300]))
        self.assertEqual(flow.device.current["木炭"], 300)
        self.assertEqual(flow.device.current["冷却材"], 300)
        # 已一致的行不重设
        self.assertNotIn((700, 353), flow.device.clicked)
        self.assertNotIn((700, 617), flow.device.clicked)

    def test_digit_separators_are_ignored_but_partial_numbers_are_retyped(self):
        flow = SmithMixin()
        flow.config = {"forge": {}}
        flow.device = _RecipeMaa({"木炭": "7|0|0", "玉钢": "0｜5｜0", "冷却材": "050", "砥石": "50"})
        with patch("touken.flows.smith.time.sleep"):
            self.assertTrue(flow._apply_recipe([700, 50, 50, 50]))
        self.assertEqual(flow.device.clicked, [(700, 617), (640, 512), (640, 352), (640, 512), (640, 602)])

    def test_dialog_not_opening_aborts_safely(self):
        flow = SmithMixin()
        flow.config = {"forge": {}}
        flow.device = _RecipeMaa({"木炭": 700, "玉钢": 700, "冷却材": 700, "砥石": 700},
                              broken_row="木炭")
        with patch("touken.flows.smith.time.sleep"):
            self.assertFalse(flow._apply_recipe([300, 300, 300, 300]))
        # 键盘没开就一个数字键都不许敲
        keypad = set(SmithMixin._KEYPAD.values())
        self.assertFalse(any(c in keypad for c in flow.device.clicked))

    def test_unreadable_row_is_reset_not_guessed(self):
        flow = SmithMixin()
        flow.config = {"forge": {}}
        flow.device = _RecipeMaa({"木炭": 700, "玉钢": 700, "冷却材": 700, "砥石": 700})
        flow.device.ocr_all = lambda roi: []  # 全读不出
        with patch("touken.flows.smith.time.sleep"):
            self.assertTrue(flow._apply_recipe([700, 700, 700, 700]))
        # 读不出就当不一致，重设一遍（幂等无害）
        self.assertIn((700, 221), flow.device.clicked)


class PanelRecipeFieldTests(unittest.TestCase):
    def test_forge_and_daily_both_carry_recipe_fields(self):
        from panel import server
        from panel.daily_workflow import recipe_from_params
        scripts = server.list_scripts()
        for key in ("forge", "daily"):
            keys = {f["key"] for f in scripts[key]["params"]}
            for rk in ("recipe_charcoal", "recipe_steel",
                       "recipe_coolant", "recipe_whetstone"):
                self.assertIn(rk, keys, f"{key} 缺 {rk}")
        self.assertEqual(recipe_from_params(
            {"recipe_charcoal": "300", "recipe_steel": "300",
             "recipe_coolant": "300", "recipe_whetstone": "300"}),
            [300, 300, 300, 300])
        self.assertIsNone(recipe_from_params({"recipe_charcoal": "abc"}))
        self.assertIsNone(recipe_from_params({"recipe_charcoal": 5,
                                              "recipe_steel": 300,
                                              "recipe_coolant": 300,
                                              "recipe_whetstone": 300}))
        self.assertIsNone(recipe_from_params({}))


class _TenrenMaa:
    """十连限锻现场（2026-09-11 真机流程）：状况页→十连配比页→点火→
    揭示动画→金色结算榜→回配比页；deferred=True 时动画攒着等退出才播。"""

    def __init__(self, cap=180, tokens=(858, 420), boards=(), deferred=False,
                 swallow_first_fire=False):
        self.screen = "status"
        self.cap = cap
        self.cap_max = 200
        self.tokens = {"委托符": tokens[0], "加速符": tokens[1]}
        self.boards = list(boards)
        self.deferred = deferred
        self.swallow_first_fire = swallow_first_fire
        self.speedup = False
        self.fired = 0
        self.pending = 0          # 攒着没播的揭示动画（deferred 模式）
        self.clicks = []

    def screenshot(self, force=False):
        pass

    def click(self, pt):
        x, y = pt.x, pt.y
        self.clicks.append((x, y))
        if self.screen == "status" and x == 985:            # 行内十连锻刀
            self.screen = "recipe"
        elif self.screen == "recipe" and (x, y) == (1176, 615):  # 点火
            if self.swallow_first_fire:
                self.swallow_first_fire = False
                return
            self.fired += 1
            self.cap += 10
            self.tokens["委托符"] -= 9
            self.tokens["加速符"] -= 10
            if self.deferred:
                self.pending += 1
                self.screen = "recipe"
            else:
                self.screen = "anim"
        elif self.screen == "anim" and (x, y) == (113, 78):      # » 快进
            self.screen = "board"
        elif self.screen == "board" and (x, y) == (640, 360):    # 点穿结算榜
            self.pending = max(0, self.pending - 1)
            self.screen = "recipe"
        elif (x, y) == (1193, 422):                              # 加速符勾选
            self.speedup = not self.speedup
        elif (x, y) == (141, 87):                                # 配比页返回
            self.screen = "anim" if self.pending else "status"
        elif (x, y) == (26, 175):                                # 左栏锻刀标签
            self.screen = "status"

    def ocr(self, expected, roi, match_mode="exact"):
        x1, y1, x2, y2 = roi.to_list()
        if expected == "锻刀资源投入":
            return Point(640, 70) if self.screen == "recipe" else None
        if expected == "锻刀状况":
            return Point(640, 70) if self.screen == "status" else None
        if expected == "十连锻刀" and self.screen == "recipe":
            return Point(1176, 615)
        if expected == "节省" and self.screen == "recipe":
            return Point(1215, 248)
        if expected == "显现积分" and self.screen == "board" and y1 >= 600:
            return Point(1000, 660)
        return None

    def ocr_all(self, roi):
        x1, y1, x2, y2 = roi.to_list()
        if self.screen == "status" and 100 <= x1 <= 200:         # 炉行状态
            return [("空闲中", Point(300, (y1 + y2) // 2))]
        if self.screen == "recipe" and x1 == 670:               # 配方行当前 700
            return [("700", Point(800, 200))]
        if 960 <= x1 <= 1100 and y1 <= 90:                       # 顶栏刀位
            return [(f"{self.cap} / {self.cap_max}", Point(1020, 65))]
        if self.screen == "status" and 1140 <= x1 and 300 < y1 < 400:
            return [(str(self.tokens["委托符"]), Point(1200, 350))]
        if self.screen == "status" and 1140 <= x1 and 400 < y1 < 520:
            return [(str(self.tokens["加速符"]), Point(1200, 480))]
        if self.screen == "recipe" and x1 >= 1100 and 380 < y1 < 560:
            # 加速符预览：勾了两个数（现值▼扣后），没勾一个数
            n = self.tokens["加速符"]
            toks = [("使用", Point(1200, 415)), ("加速符", Point(1200, 445)),
                    (str(n), Point(1200, 480))]
            if self.speedup:
                toks.append((str(n - 10), Point(1200, 520)))
            return toks
        if self.screen == "board" and y2 <= 640:                 # 结算榜刀名区
            idx = min(self.fired, len(self.boards)) - 1
            names = self.boards[idx] if self.boards and idx >= 0 else []
            return [(n, Point(300, 200)) for n in names]
        return []

    def template_match(self, name, threshold=0.8):
        return None


class _TenrenHost(SmithMixin):
    def __init__(self, device):
        self.device = device
        self.current_location = None
        self.config = {}
        self.events = []
        self.changes = []
        self.dismantled = 0

    def navigate_to_stream(self, loc):
        self.current_location = loc
        yield f"导航到{loc}"

    def record_event(self, kind, **kw):
        self.events.append((kind, kw))
        return len(self.events)

    def record_resource_change(self, name, delta, **kw):
        self.changes.append((name, delta))

    def dismantle_stream(self, max_dismantle=1, _from_forge=False, whitelist=None):
        self.dismantled += max_dismantle
        self.device.cap -= max_dismantle
        yield f"分解完成 {max_dismantle} 把"

    def _capture_inventory(self, phase=""):
        return
        yield

    def _shugo_loop_stream(self, dry_run):
        self.device.cap -= 10
        yield "炼糖完成"
        return 1


_BOARD1 = ["加州清光", "大和守安定", "加州清光", "陆奥守吉行", "加州清光",
           "加州清光", "小狐丸", "压切长谷部", "宗三左文字", "陆奥守吉行"]
_BOARD2 = ["歌仙兼定", "蜂须贺虎彻", "千子村正", "鹤丸国永", "蜂须贺虎彻",
           "宗三左文字", "加州清光", "山姥切国广", "蜂须贺虎彻", "今剑"]


class LimitedForgeTests(unittest.TestCase):
    def _run(self, device, **kw):
        host = _TenrenHost(device)
        with patch("touken.flows.smith.time.sleep"):
            messages = list(host.limited_forge_stream(**kw))
        return host, messages

    def test_two_batches_costs_and_names(self):
        device = _TenrenMaa(boards=[_BOARD1, _BOARD2])
        host, messages = self._run(device, total=20)
        self.assertEqual(device.fired, 2)
        self.assertTrue(device.speedup)                       # 加速符勾上了
        self.assertEqual(device.screen, "status")             # 收工回到状况页
        # 每发：四资源各 -7000、委托符 -9、加速符 -10
        self.assertEqual(host.changes.count(("委托符", -9)), 2)
        self.assertEqual(host.changes.count(("加速符", -10)), 2)
        self.assertEqual(host.changes.count(("木炭", -7000)), 2)
        tenren_events = [kw for kind, kw in host.events if kind == "forge.tenren"]
        self.assertEqual(len(tenren_events), 2)
        self.assertIn("小狐丸", tenren_events[0]["swords"])
        self.assertTrue(any("揭榜" in m and "小狐丸" in m for m in messages))
        self.assertTrue(any("锻了 20 把" in m for m in messages))

    def test_stop_on_hit(self):
        # 目标小狐丸第一发就中，总共要 5 发也立刻收手
        device = _TenrenMaa(boards=[_BOARD1, _BOARD2])
        host, messages = self._run(device, total=50, watch_names=["小狐丸"])
        self.assertEqual(device.fired, 1)
        self.assertTrue(any("喜报" in m and "小狐丸" in m for m in messages))
        self.assertTrue(any("收手" in m for m in messages))

    def test_watch_no_hit_runs_all(self):
        device = _TenrenMaa(boards=[_BOARD1, _BOARD2])
        host, messages = self._run(device, total=20, watch_names=["三日月宗近"])
        self.assertEqual(device.fired, 2)
        self.assertFalse(any("喜报" in m for m in messages))

    def test_preflight_insufficient_tokens(self):
        device = _TenrenMaa(tokens=(5, 3))
        host, messages = self._run(device, total=50)
        self.assertEqual(device.fired, 0)
        self.assertEqual(device.clicks, [])                   # 一发没点，白嫖动画都没看
        self.assertTrue(any("库存不够" in m for m in messages))

    def test_unreadable_capacity_never_fires(self):
        device = _TenrenMaa(boards=[_BOARD1])
        original = device.ocr_all

        def unread_capacity(roi):
            x1, y1, _x2, _y2 = roi.to_list()
            if 960 <= x1 <= 1100 and y1 <= 90:
                return []
            return original(roi)

        device.ocr_all = unread_capacity
        _host, messages = self._run(device, total=10)
        self.assertEqual(device.fired, 0)
        self.assertTrue(any("刀位数量读不出来" in m for m in messages))

    def test_capacity_short_defaults_to_stop(self):
        device = _TenrenMaa(cap=196, boards=[_BOARD1])
        host, messages = self._run(device, total=10)
        self.assertEqual(host.dismantled, 0)
        self.assertEqual(device.fired, 0)
        self.assertTrue(any("不自动处理刀剑" in m for m in messages))

    def test_full_slots_dismantle_rescue(self):
        device = _TenrenMaa(cap=196, boards=[_BOARD1])
        host, messages = self._run(
            device, total=10, capacity_action="dismantle")
        self.assertEqual(host.dismantled, 6)               # 只腾本发缺的 6 格
        self.assertEqual(device.fired, 1)
        self.assertTrue(any("刀位只剩" in m for m in messages))

    def test_missed_fire_tap_is_not_retried(self):
        device = _TenrenMaa(boards=[_BOARD1], swallow_first_fire=True)
        host, messages = self._run(device, total=10)
        self.assertEqual(device.fired, 0)
        self.assertEqual(
            sum(1 for point in device.clicks if point == SmithMixin._TENREN_FIRE), 1)
        self.assertTrue(any("绝不自动补点" in m for m in messages))

    def test_deferred_reveal_read_at_exit(self):
        # 动画攒着：批量中没揭榜，退出时补读
        device = _TenrenMaa(boards=[_BOARD1], deferred=True)
        host, messages = self._run(device, total=10)
        self.assertEqual(device.fired, 1)
        self.assertEqual(device.screen, "status")
        self.assertTrue(any("补读揭榜" in m and "小狐丸" in m for m in messages))

    def test_deferred_reveal_with_lost_capacity_never_double_fires(self):
        device = _TenrenMaa(boards=[_BOARD1], deferred=True)
        original = device.ocr_all

        def lose_capacity_after_fire(roi):
            x1, y1, _x2, _y2 = roi.to_list()
            if device.fired and 960 <= x1 <= 1100 and y1 <= 90:
                return []
            return original(roi)

        device.ocr_all = lose_capacity_after_fire
        _host, messages = self._run(device, total=10)
        self.assertEqual(device.fired, 1)
        self.assertEqual(
            sum(1 for point in device.clicks if point == SmithMixin._TENREN_FIRE), 1)
        self.assertTrue(any("不会重复点火" in m for m in messages))

    def test_sugar_capacity_action_rechecks_then_fires(self):
        device = _TenrenMaa(cap=196, boards=[_BOARD1])
        _host, messages = self._run(
            device, total=10, capacity_action="sugar")
        self.assertEqual(device.fired, 1)
        self.assertTrue(any("习合完成 1 轮" in m for m in messages))

    def test_deferred_hit_still_celebrated_at_exit(self):
        # 攒着播的榜里中了目标：本发退出揭榜后立刻收手，不得烧下一发
        device = _TenrenMaa(boards=[_BOARD1], deferred=True)
        host, messages = self._run(device, total=50, watch_names=["小狐丸"])
        self.assertEqual(device.fired, 1)
        self.assertTrue(any("喜报" in m and "小狐丸" in m for m in messages))
        self.assertTrue(any("按设定收手" in m for m in messages))
        self.assertTrue(any("目标命中" in m for m in messages))


class PanelLimitedFieldTests(unittest.TestCase):
    def test_forge_script_carries_limited_fields(self):
        from panel import server
        fields = {f["key"]: f for f in server.list_scripts()["forge"]["params"]}
        for key in ("forge_limited", "watch_names", "stop_on_hit"):
            self.assertIn(key, fields, f"forge 缺 {key}")
        self.assertEqual(fields["capacity_action"]["default"], "stop")
        self.assertNotIn("visibleWhen", fields["capacity_action"])
        self.assertFalse(fields["single_speedup"]["default"])
        self.assertFalse(fields["ten_speedup"]["default"])
        self.assertEqual(fields["ten_batches"]["max"], 20)

    def test_build_forge_routes_limited(self):
        from panel import server

        calls = []

        class _Agent:
            def limited_forge_stream(self, **kw):
                calls.append(kw)
                yield "ok"

            def forge_stream(self, **kw):
                calls.append({"normal": kw})
                yield "ok"

        list(server._build_forge(_Agent(), None, {
            "forge_limited": "true", "times": "50",
            "recipe_charcoal": 950, "recipe_steel": 950,
            "recipe_coolant": 950, "recipe_whetstone": 950,
            "watch_names": "小狐丸, 山姥切国广", "stop_on_hit": True}))
        self.assertEqual(calls, [{"total": 50, "batch_size": 10, "event_recipe": False, "recipe": [950, 950, 950, 950],
                                  "watch_names": ["小狐丸", "山姥切国广"],
                                  "stop_on_hit": True,
                                  "capacity_action": "stop"}])

        calls.clear()
        list(server._build_forge(_Agent(), None, {"times": "3"}))
        self.assertEqual(calls, [{"normal": {"times": 3, "watch": [], "capacity_action": "stop", "ten": False, "event_recipe": False,
                                             "prefer_event_recipe": False, "recipe": None}}])


# ========== Verdict 自报（成绩单治本：认自报不认话术）==========

def run_verdict(gen):
    """把流式生成器跑到头，断言自报了 Verdict 并返回它。"""
    from touken.flows.report_judge import Verdict
    with patch("touken.flows.smith.time.sleep"):
        while True:
            try:
                next(gen)
            except StopIteration as stop:
                assert isinstance(stop.value, Verdict), f"未自报 Verdict: {stop.value!r}"
                return stop.value


class _VerdictDevice:
    """刀解/锻刀自报测试用的极简设备：ocr 按剧本应答，其余 no-op。"""

    def __init__(self, *, tab_ok=True, popup=True):
        self.tab_ok = tab_ok
        self.popup = popup
        self.swipes = 0

    def screenshot(self, force=False):
        pass

    def click(self, pt):
        pass

    def swipe(self, *args):
        self.swipes += 1

    def ocr_all(self, roi):
        return []

    def ocr(self, expected, roi, match_mode="exact"):
        if expected == "刀解选择":
            return Point(1, 1) if self.tab_ok else None
        if expected == "是否确认":
            return Point(1, 1) if self.popup else None
        return None


class _DismantleVerdictHost(SmithMixin):
    """刀解流水的测试宿主：导航/列表扫描按剧本走，不碰真设备。"""

    def __init__(self, device, *, nav_ok=True, rows=("今剑", 195)):
        self.device = device
        self.current_location = "锻刀" if nav_ok else None
        self.config = {}
        self.rows = rows

    def navigate_to_stream(self, loc):
        yield f"导航到{loc}"

    def _scan_whitelist_row(self, whitelist_ids):
        return self.rows


class DismantleVerdictTests(unittest.TestCase):
    def _run(self, host, **kw):
        return run_verdict(host.dismantle_stream(**kw))

    def test_nav_fail_reports_red(self):
        host = _DismantleVerdictHost(_VerdictDevice(), nav_ok=False)
        v = self._run(host)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 到达锻刀失败")

    def test_tab_missing_reports_red(self):
        host = _DismantleVerdictHost(_VerdictDevice(tab_ok=False))
        v = self._run(host)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 没进到刀解选择界面，放弃")

    def test_dry_run_reports_green(self):
        host = _DismantleVerdictHost(_VerdictDevice())
        v = self._run(host, dry_run=True)
        self.assertTrue(v.ok)
        self.assertEqual(v.status, "✓ 演习模式：选中白名单 今剑，未真解")

    def test_popup_missing_reports_red(self):
        host = _DismantleVerdictHost(_VerdictDevice(popup=False))
        v = self._run(host)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 确认弹窗没出现，放弃")

    def test_unconfirmed_outcome_reports_red(self):
        host = _DismantleVerdictHost(_VerdictDevice())
        with patch("touken.game_state.begin_operation",
                   lambda device: {"serial_ids": ["s1"]}), \
             patch("touken.game_state.confirm_operation", lambda *a, **k: None), \
             patch("touken.flows.smith._mark_dismantled_today"):
            v = self._run(host)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 未确认刀解结果，本次停止，不再重复消耗刀剑")

    def test_rejected_outcome_reports_red(self):
        host = _DismantleVerdictHost(_VerdictDevice())
        with patch("touken.game_state.begin_operation",
                   lambda device: {"serial_ids": ["s1"]}), \
             patch("touken.game_state.confirm_operation", lambda *a, **k: False), \
             patch("touken.flows.smith._mark_dismantled_today"):
            v = self._run(host)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 游戏拒绝本次刀解，本次停止")

    def test_success_reports_green(self):
        host = _DismantleVerdictHost(_VerdictDevice())
        with patch("touken.game_state.begin_operation",
                   lambda device: {"serial_ids": ["s1"]}), \
             patch("touken.game_state.confirm_operation", lambda *a, **k: True), \
             patch("touken.flows.smith._mark_dismantled_today"):
            v = self._run(host)
        self.assertTrue(v.ok)
        self.assertEqual(v.status, "✓ 分解完成 1 把")

    def test_no_whitelist_in_8_pages_reports_red(self):
        device = _VerdictDevice()
        host = _DismantleVerdictHost(device, rows=None)
        v = self._run(host)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 收工：解了 0 把（没找到够的白名单）")
        self.assertEqual(device.swipes, 8)


class _ForgeVerdictHost(SmithMixin):
    """锻刀主流水的测试宿主：炉况/收炉/点火按剧本走。"""

    def __init__(self, *, nav_ok=True, slot_action=None, collect=(True, None),
                 counts=None, ignite=True):
        self.device = _VerdictDevice()
        self.current_location = "锻刀" if nav_ok else None
        self.config = {}
        self.slot_action = slot_action
        self.collect = collect
        self.counts = counts or {}
        self.ignite = ignite

    def navigate_to_stream(self, loc):
        yield f"导航到{loc}"

    def _scan_slots(self):
        return self.slot_action

    def _collect_slot(self, cy):
        return self.collect

    def _read_sidebar_counts(self):
        return self.counts

    def _start_forge(self, cy, recipe=None, *, ten=False, event_recipe=False, prefer_event_recipe=False):
        return self.ignite

    def _read_countdown(self, cy):
        return None

    def _ensure_forge_capacity(self, size, capacity_action):
        yield "[限锻] ✗ 刀位数量读不出来，不敢点火，收摊"
        return Verdict(False, "✗ 刀位数量读不出来，不敢点火，收摊")

    def _capture_inventory(self, phase=""):
        return
        yield


class ForgeVerdictTests(unittest.TestCase):
    def test_nav_fail_reports_red(self):
        host = _ForgeVerdictHost(nav_ok=False)
        v = run_verdict(host.forge_stream(times=1))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 到达锻刀失败")

    def test_event_check_fail_reports_red(self):
        host = _ForgeVerdictHost()

        def fake(size):
            yield "[锻刀] ✗ 未确认限锻配方选项，已停止，不使用日常配方"
            return False

        host._check_event_available = fake
        v = run_verdict(host.forge_stream(times=1, event_recipe=True))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 未确认限锻配方选项，已停止，不使用日常配方")

    def test_unconfirmed_collect_reports_red(self):
        host = _ForgeVerdictHost(slot_action=("完成", 205), collect=(None, None))
        v = run_verdict(host.forge_stream(times=1))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 未确认收炉结果，停止后续操作")

    def test_full_capacity_stop_reports_red(self):
        host = _ForgeVerdictHost(slot_action=("完成", 205), collect=(False, None))
        v = run_verdict(host.forge_stream(times=1, capacity_action="stop"))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 刀位不足，停止收炉")

    def test_capacity_rescue_fail_reports_red(self):
        """K13 拍板：刀位读不出 / 腾位失败属证据不足，判红。"""
        host = _ForgeVerdictHost(slot_action=("完成", 205), collect=(False, None))
        v = run_verdict(host.forge_stream(times=1, capacity_action="dismantle"))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 刀位数量读不出来，不敢点火，收摊")

    def test_ten_without_tickets_reports_red(self):
        host = _ForgeVerdictHost(slot_action=("空闲中", 205), counts={"委托符": 3})
        v = run_verdict(host.forge_stream(times=1, ten=True))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 未确认有 9 张委托符，停止十连")

    def test_ignite_fail_reports_red(self):
        host = _ForgeVerdictHost(slot_action=("空闲中", 205), ignite=False)
        v = run_verdict(host.forge_stream(times=1))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 未确认配方、加速符状态或点火结果，停止且不补点")

    def test_no_slot_action_reports_green(self):
        """L0：三炉都在烧 / 炉况扫描为空导致 0 点火，属预期内停手，保绿。"""
        host = _ForgeVerdictHost(slot_action=None)
        v = run_verdict(host.forge_stream(times=3))
        self.assertTrue(v.ok)
        self.assertEqual(v.status, "✓ 收工：点了 0 炉")

    def test_commission_reports_unmet_forge_goal_without_retry(self):
        for action, why in [(None, "未找到可用炉位"), (("完成", 205), "刀位不足")]:
            host = _ForgeVerdictHost(slot_action=action, collect=(False, None))
            host._workflow_forge_target = True
            verdict = run_verdict(host.forge_stream(times=3))
            self.assertTrue(verdict.status.startswith("⚠"))
            self.assertIn(why, verdict.status)
            self.assertIn("0/3", verdict.status)


class _ForgeCapacityRelayHost(SmithMixin):
    """腾位接力测试宿主：刀位满，内层刀解按剧本自报，验红绿能否传到外层。"""

    def __init__(self, *, dismantle_verdict):
        self.device = _VerdictDevice()
        self.current_location = "锻刀"
        self.config = {}
        self._dismantle_verdict = dismantle_verdict

    def navigate_to_stream(self, loc):
        yield f"导航到{loc}"

    def _scan_slots(self):
        return ("完成", 205)

    def _collect_slot(self, cy):
        return (False, None)

    def _read_capacity(self):
        return (200, 200)

    def dismantle_stream(self, **kw):
        if self._dismantle_verdict.ok:
            yield "[刀解] ✓ 分解完成 1 把"
        else:
            yield f"[刀解] {self._dismantle_verdict.status}"
        return self._dismantle_verdict

    def _back_to_status(self):
        return True

    def _capture_inventory(self, phase=""):
        return
        yield


class ForgeCapacityRelayTests(unittest.TestCase):
    """K11 回归：内层刀解的红 Verdict 不得被吞（迁移前词表此处判红）。"""

    def test_forge_relays_inner_dismantle_failure_as_red(self):
        from touken.flows.report_judge import Verdict
        host = _ForgeCapacityRelayHost(
            dismantle_verdict=Verdict(False, "✗ 确认弹窗没出现，放弃"))
        v = run_verdict(host.forge_stream(times=1, capacity_action="dismantle"))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 确认弹窗没出现，放弃")

    def test_limited_forge_relays_inner_dismantle_failure_as_red(self):
        from touken.flows.report_judge import Verdict
        host = _ForgeCapacityRelayHost(
            dismantle_verdict=Verdict(False, "✗ 确认弹窗没出现，放弃"))
        host.counts = {"委托符": 90, "加速符": 90}
        host._read_sidebar_counts = lambda: host.counts
        v = run_verdict(host.limited_forge_stream(total=10, batch_size=10,
                                                  capacity_action="dismantle"))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 确认弹窗没出现，放弃")

    def test_capacity_own_failure_reports_red(self):
        """内层刀解没红、但刀位没腾出来：K13 起腾位失败判红，内层红接力保持原样。"""
        host = _ForgeCapacityRelayHost(
            dismantle_verdict=Verdict(True, "✓ 分解完成 1 把"))
        # 刀解“成功”但刀位没腾出来（_read_capacity 恒满）→ 腾位失败判红
        v = run_verdict(host.forge_stream(times=1, capacity_action="dismantle"))
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 处理后仍只有 0 个空位，没有继续点火")


class _LimitedVerdictHost(SmithMixin):
    """限锻流水的测试宿主：库存/刀位/点火按剧本走。"""

    def __init__(self, *, nav_ok=True, counts=None, cap=(190, 200), enter=True,
                 prepare=True, batch_out=None, left_status=True):
        self.device = _VerdictDevice()
        self.current_location = "锻刀" if nav_ok else None
        self.config = {}
        self.counts = ({"委托符": 90, "加速符": 90} if counts is None else counts)
        self.cap = cap
        self.enter = enter
        self.prepare = prepare
        self.batch_out = batch_out or {"ok": True, "swords": [], "board_seen": True}
        self.left_status = left_status

    def navigate_to_stream(self, loc):
        yield f"导航到{loc}"

    def _read_sidebar_counts(self):
        return self.counts

    def _ensure_forge_capacity(self, size, capacity_action):
        if self.cap is None:
            yield "[限锻] ✗ 刀位数量读不出来，不敢点火，收摊"
            return Verdict(False, "✗ 刀位数量读不出来，不敢点火，收摊")
        return self.cap

    def _enter_fast_forge(self, size):
        return self.enter

    def _prepare_forge(self, recipe, event_recipe, speedup, size):
        return self.prepare

    def _fast_batch(self, cap, out, size):
        out.update(self.batch_out)
        return
        yield

    def _leave_tenren(self, *args, **kwargs):
        return self.left_status
        yield

    def _capture_inventory(self, phase=""):
        return
        yield

    def _run(self, **kw):
        with patch("touken.game_state.begin_operation", lambda device: {}), \
             patch("touken.game_state.confirm_operation", lambda *a, **k: None):
            return run_verdict(self.limited_forge_stream(**kw))


class LimitedForgeVerdictTests(unittest.TestCase):
    def test_bad_amount_reports_red(self):
        host = _LimitedVerdictHost()
        v = host._run(total=0)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 锻刀数量无效")

    def test_nav_fail_reports_red(self):
        host = _LimitedVerdictHost(nav_ok=False)
        v = host._run(total=10)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 到达锻刀失败")

    def test_unreadable_counts_reports_red(self):
        """K13 拍板：委托符/加速符库存读不出来，判红。"""
        host = _LimitedVerdictHost(counts={"委托符": None, "加速符": None})
        v = host._run(total=10)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 库存读不出来（委托符/加速符），不敢动手")

    def test_short_stock_reports_red(self):
        """K13 拍板：委托符/加速符库存不够，判红。"""
        host = _LimitedVerdictHost(counts={"委托符": 5, "加速符": 3})
        v = host._run(total=50)
        self.assertFalse(v.ok)
        self.assertEqual(
            v.status, "✗ 库存不够：需要委托符 45、加速符 50，差得远呢，收摊")

    def test_event_check_fail_reports_red(self):
        host = _LimitedVerdictHost()

        def fake(size):
            yield "[锻刀] ✗ 没有空闲炉或无法进入配方页，未核对限锻活动"
            return False

        host._check_event_available = fake
        v = host._run(total=10, event_recipe=True)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 没有空闲炉或无法进入配方页，未核对限锻活动")

    def test_capacity_rescue_fail_reports_red(self):
        """K13 拍板：限锻刀位读不出 / 腾位失败判红。"""
        host = _LimitedVerdictHost(cap=None)
        v = host._run(total=10, capacity_action="dismantle")
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 刀位数量读不出来，不敢点火，收摊")

    def test_no_idle_furnace_reports_red(self):
        """K13 拍板：进不了配比页（未确认空闲炉和锻刀方式）判红。"""
        host = _LimitedVerdictHost(enter=False)
        v = host._run(total=10)
        self.assertFalse(v.ok)
        self.assertEqual(
            v.status, "✗ 没有确认空闲炉和锻刀方式（炉子都在烧？），收摊")

    def test_prepare_fail_reports_red(self):
        host = _LimitedVerdictHost(prepare=False)
        v = host._run(total=10)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 未确认配方或加速符设置，停止点火")

    def test_unconfirmed_batch_reports_red(self):
        host = _LimitedVerdictHost(
            batch_out={"ok": False, "swords": [], "board_seen": False,
                       "uncertain": False})
        v = host._run(total=10)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 无法确认这一发是否点成，已停手；请看游戏现场和库存，绝不自动补点")

    def test_unrecognized_single_reports_red(self):
        host = _LimitedVerdictHost(
            batch_out={"ok": True, "swords": [], "board_seen": True})
        v = host._run(total=3, batch_size=1, watch_names=["今剑"])
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 未认出单锻结果，停止后续批次，请核对刀帐")

    def test_unsafe_return_reports_red(self):
        swords = [{"name": f"刀{i}"} for i in range(10)]
        host = _LimitedVerdictHost(
            batch_out={"ok": True, "swords": swords, "board_seen": True},
            left_status=False)
        v = host._run(total=10)
        self.assertFalse(v.ok)
        self.assertEqual(v.status, "✗ 这一发完成了，但没能安全回到锻刀状况，停止后续批次")

    def test_stop_on_hit_reports_green(self):
        hit = {"sword_id": "touken_005_kogitsunemaru", "name": "小狐丸",
               "name_jp": "小狐丸"}
        host = _LimitedVerdictHost(
            batch_out={"ok": True, "swords": [hit], "board_seen": True})
        with patch("touken.notify.notify", lambda *a, **k: None):
            v = host._run(total=50, watch_names=["小狐丸"])
        self.assertTrue(v.ok)
        self.assertEqual(v.status, "✓ 收工：锻了 10 把（1 发十连），认出 1 把，目标命中 【小狐丸】")

    def test_all_batches_done_reports_green(self):
        swords = [{"name": f"刀{i}"} for i in range(10)]
        host = _LimitedVerdictHost(
            batch_out={"ok": True, "swords": swords, "board_seen": True})
        v = host._run(total=10)
        self.assertTrue(v.ok)
        self.assertEqual(v.status, "✓ 收工：锻了 10 把（1 发十连），认出 10 把")


class ForgeColorContractTests(unittest.TestCase):
    """K13 判色口径：参数拒绝 4 出口自报红 Verdict，节点 ok 与行字一致。"""

    def test_build_forge_param_rejections_report_red_verdict(self):
        from panel import server

        cases = [
            ({"forge_limited": "maybe"}, "✗ 锻刀方式不明确，未点火"),
            ({"forge_limited": "true", "ten_batches": 21},
             "✗ 请检查十连组数（1～20）或单锻炉数（1～200）"),
            ({"event_recipe": "yes"}, "✗ 配方模式不明确，未点火"),
            ({"forge_limited": "true", "ten_speedup": "yes"},
             "✗ 加速符设置不明确，未点火"),
        ]
        for params, expected in cases:
            with self.subTest(params=params):
                gen = server._build_forge(object(), None, params)
                lines = []
                with patch("touken.flows.smith.time.sleep"):
                    while True:
                        try:
                            lines.append(next(gen))
                        except StopIteration as stop:
                            v = stop.value
                            break
                self.assertIsInstance(v, Verdict)
                self.assertFalse(v.ok)
                self.assertEqual(v.status, expected)
                self.assertEqual(lines, [f"[锻刀] {expected}"])

    def test_workflow_node_keeps_red_verdict_and_row_text_aligned(self):
        import tempfile
        import panel.workflow as wf
        from panel import server  # noqa: F401  确保注册 forge 积木

        with tempfile.TemporaryDirectory() as td:
            cases = [
                (_LimitedVerdictHost(counts={"委托符": None, "加速符": None}),
                 {"forge_limited": "true", "ten_speedup": True, "ten_batches": 1},
                 "✗ 库存读不出来（委托符/加速符），不敢动手"),
                (_LimitedVerdictHost(counts={"委托符": 5, "加速符": 3}),
                 {"forge_limited": "true", "ten_speedup": True, "ten_batches": 5},
                 "✗ 库存不够：需要委托符 45、加速符 50，差得远呢，收摊"),
                (_LimitedVerdictHost(cap=None),
                 {"forge_limited": "true", "ten_speedup": True,
                  "ten_batches": 1, "capacity_action": "dismantle"},
                 "✗ 刀位数量读不出来，不敢点火，收摊"),
                (_LimitedVerdictHost(enter=False),
                 {"forge_limited": "true", "ten_speedup": True, "ten_batches": 1},
                 "✗ 没有确认空闲炉和锻刀方式（炉子都在烧？），收摊"),
            ]
            for host, params, expected in cases:
                with self.subTest(params=params), \
                        patch("touken.flows.smith.time.sleep"):
                    gen = wf._run_node(
                        wf.NODE_REGISTRY["forge"], host, params, f"{td}/cfg.json")
                    lines = []
                    while True:
                        try:
                            lines.append(next(gen))
                        except StopIteration as stop:
                            ok, detail = stop.value
                            break
                    self.assertFalse(ok)
                    self.assertEqual(detail, expected)
                    self.assertTrue(detail.startswith("✗"))
                    self.assertFalse(any("判分·质检" in m for m in lines))

            with patch("touken.flows.smith.time.sleep"):
                gen = wf._run_node(
                    wf.NODE_REGISTRY["forge"], _ForgeVerdictHost(slot_action=None),
                    {"times": 3}, f"{td}/cfg.json")
                while True:
                    try:
                        next(gen)
                    except StopIteration as stop:
                        ok, detail = stop.value
                        break
            self.assertTrue(ok)
            self.assertEqual(detail, "✓ 收工：点了 0 炉")


if __name__ == "__main__":
    unittest.main()
