# -*- coding: utf-8 -*-
"""日服远征收取的画面适配与结算流水账。

收取公共循环（expedition_collect.py）只调用本层的 _collect_* 钩子；
日服画面素材（日语 OCR 词/ROI/点击点/本丸模板）、结算屏指纹去重和
日服本地流水账都收在这里。公共循环不直接访问 device、模板或像素坐标。

素材标定状态（诚实声明）：
- 本丸模板 home/catalog：已标定（resource/base/image/jp/，来自运行帧）。
- A1 归来实机标定标题、队名、图名与点击点。横幅要求「遠征」「帰」同时出现。
  认不出的过场只等待，不点击或再派。
- 日服收据通道（JSON 收据仲裁）未建：_collection_facts 恒返回 []，
  结算一律走视觉流水账（JP_DATA_DIR/collect_journal.jsonl，认不出
  的字段诚实记 unknown，不臆造）。再派核对原图记录、结算或归来前状态和归来后状态。
"""
from __future__ import annotations

import hashlib
import json
import time
import numpy as np

from contextlib import ExitStack

from .. import jp_browser, jp_expedition, jp_game_device, jp_ocr, jp_party, jp_sally
from ..jp_expedition_routes import ROUTES, check_name, kanji, route_params
from ..device_adapter import Point, Region
from ..runtime_paths import JP_DATA_DIR
from .expedition_collect import ExpeditionCollectMixin

# 结算标题（顶部居中）与归来横幅（中部书法字）的 ROI：国服
# touken_config.example.json 的 [x1,y1,x2,y2] 换算成 (x,y,w,h) 比例，
# 运行时乘日服基准尺寸（jp_vision.base_size() 锁存的标定空间）。
_SETTLEMENT_TITLE_ROI = (0.375, 0.0, 0.25, 0.1111)   # 国服 [480,0,800,80]
_BANNER_ROI = (0.2969, 0.25, 0.4062, 0.4167)         # 国服 [380,180,900,480]
_TAP_POINT = (0.5, 0.55)  # 日服 1508×1088 基准的下方有页外内容，点场景中部

# 日语 OCR 词（标定状态见模块 docstring）
_SETTLEMENT_TITLE_WORD = "遠征結果"
# 横幅可能拆字，归来相关字样须同时出现，不能仅凭「帰」自动点击。
_BANNER_WORD = "帰"

_HOME_TEMPLATE = "home/catalog"

# 结算屏指纹采样区（中部主体，避开四角动态元素），用于同屏去重
_FINGERPRINT_CROP = (0.25, 0.15, 0.75, 0.85)


def _settlement_details(frame):
    """只接受标准部队名和完整路线。改名或布局不明时不靠单张图续派。"""
    if frame is None or frame.width != 1508 or frame.height < 880:
        return None

    def text(box):
        tokens = jp_ocr.read_tokens(frame.crop(box))
        return tokens[0][0].strip() if len(tokens) == 1 and tokens[0][1] >= .95 else ''

    try:
        team = text((35, 135, 260, 210))
        # 部队名可以自定义，额外比对队长卡左侧的部队编号。
        number = frame.crop((84, 221, 114, 260)).resize((90, 117))
        readings, _ = jp_ocr._get_engine().text_rec([np.asarray(number.convert("RGB"))])
        if len(readings) != 1:
            return None
        numeral, confidence = readings[0]
        if confidence < .95 or numeral not in tuple("一二三四五") or team != f"第{numeral}部隊":
            return None
        route = kanji(text((907, 79, 1455, 144)))
        result = text((806, 120, 1060, 221))
    except (ValueError, RuntimeError, TypeError, ImportError, AttributeError):
        return None
    codes = [code for code, (name, _) in ROUTES.items() if route.endswith(kanji(name))]
    if len(codes) != 1:
        return None
    outcome = {"大成功": "大成功", "成功": "成功", "失敗": "失败"}.get(result, "unknown")
    return ("一二三四五".index(numeral) + 1, *route_params(codes[0]), outcome)


def _visible_route(details, records):
    if not details:
        return None
    team, era, slot, name, _ = details
    saved = records.get(str(team))
    if (not isinstance(saved, dict) or type(saved.get('era')) is not int
            or type(saved.get('slot')) is not int or (saved['era'], saved['slot']) != (era, slot)):
        return None
    try:
        if not isinstance(saved.get('map_name'), str) or check_name(era, slot, saved['map_name']) != name:
            return None
    except ValueError:
        return None
    return team, (era, slot, name)


def _confirmed_original_routes(before, after, records, settlements):
    returned = {team for team in range(1, 6)
                if jp_party.party_status(before, team) == 2
                and jp_party.party_status(after, team) == 1}
    if not returned or len(returned) != settlements:
        return {}
    summary = before.get("conquest_summary")
    if isinstance(summary, dict):
        summary = list(summary.values())
    if not isinstance(summary, list):
        return {}
    routes = {}
    for team in sorted(returned):
        rows = [row for row in summary
                if isinstance(row, dict) and str(row.get("party_no")) == str(team)]
        saved = records.get(str(team))
        if len(rows) != 1 or not isinstance(saved, dict):
            continue
        era, slot, name = saved.get("era"), saved.get("slot"), saved.get("map_name")
        if (type(era) is not int or era not in range(1, 6)
                or type(slot) is not int or slot not in range(1, 5)
                or not isinstance(name, str) or not name.strip()):
            continue
        if str(rows[0].get("field_id")) == str((era - 1) * 4 + slot):
            routes[team] = (era, slot, name)
    return routes


class JpExpeditionCollectViewMixin:
    """日服远征收取的画面钩子与结算流水账。宿主需提供 device。"""

    # ==================== 公共循环钩子 ====================

    def _collect_gate(self):
        """设备门：日服收取只依赖浏览器帧通道，没有就趁早炸。"""
        if getattr(self, "device", None) is None:
            return "[收菜] 日服设备通道未连接，请从まあ丸打开游戏后重试"
        return None

    # 日服自动播放归来，过场中只等，不点未识别的弹窗。
    _collect_skip_transition = False

    def _return_visible(self, scene):
        if scene not in ('home', 'unknown', 'dialog'):
            return False
        return self._collect_at_settlement() or (scene != 'dialog' and self._collect_at_banner())

    def _collect_trigger_return_animation(self):
        if getattr(self, "_return_on_screen", False):
            self._return_on_screen = False
            yield "[收菜] 接续自动归来的远征"
            return True
        frame = self.device.screenshot(force=True)
        scene = self.classify(frame)
        watch = getattr(self, "watch", None)
        self._before_collection = {}
        self._settlement_count = 0
        self._visible_settlement = None
        if self._return_visible(scene):
            yield "[收菜] 远征已自动归来，直接接续结算"
            if watch is not None:
                latest = watch.latest()
                if latest and 0 <= time.time() - latest[0] <= jp_sally.PARTY_DATA_MAX_AGE:
                    self._before_collection = latest[1]
            return True
        verify_route = watch is not None and (JP_DATA_DIR / "state" / "expeditions.json").is_file()
        if scene == 'home' and not verify_route:
            yield "[收菜] 已在本丸，检查自动归来的部队"
            return True

        # 刚派完停在远征列表时，新开的收取任务没有进入列表时的队伍状态。
        # 从目录重进一次，避免提前回本丸把归来队伍结算掉。
        if verify_route and scene == 'expedition':
            self._click_hit('home/catalog', '远征页目录', image=frame)
            self._wait(frozenset({'directory'}), jp_sally.NAV_TIMEOUT,
                       frozenset({'expedition', 'unknown', 'loading'}), '打开目录')
            scene = 'directory'
        boundary = time.time()
        if scene == 'shiki_menu' or (verify_route and scene != 'expedition'):
            if verify_route:
                yield "[收菜] 再派前核对远征部队和原图"
            yield from self.navigate_to_stream("远征")
            frame = self.device.screenshot(force=True)
            scene = self.classify(frame)
            if self._return_visible(scene):
                return True
            if scene != 'expedition':
                raise jp_sally.SallyStop('没确认到远征列表，已停止')
        if scene == 'expedition':
            if verify_route:
                self._before_collection = self._fresh_party(boundary)
            self._click_hit('common/back', '远征页返回箭头', image=frame)
        elif scene == 'formation':
            self._click_near('formation/label', jp_sally.BACK_ARROW_OFFSET, '编成页返回箭头', image=frame)
        else:
            if scene in ('era', 'map', 'team'):
                self._click_hit('home/catalog', '目録', image=frame)
                self._wait(frozenset({'directory'}), jp_sally.NAV_TIMEOUT,
                           frozenset({scene, 'unknown', 'loading'}), '打开目录')
                scene = 'directory'
            if scene != 'directory':
                raise jp_sally.SallyStop('未确认回本丸入口或远征归来画面，已停止')
            self._click_hit('directory/home', '目录本丸瓦')
        deadline = time.monotonic() + jp_sally.NAV_TIMEOUT
        while time.monotonic() < deadline:
            frame = self.device.screenshot(force=True)
            scene = self.classify(frame)
            if scene == 'home' or self._return_visible(scene):
                self.current_location = "本丸"
                return True
            time.sleep(self.poll)
        self._save_debug(frame)
        raise jp_sally.SallyStop('返回后没确认本丸或归来画面')

    def _collect_refresh_frame(self):
        self.device.screenshot(force=True)

    def _collect_at_settlement(self) -> bool:
        return bool(self.device.ocr(expected=_SETTLEMENT_TITLE_WORD,
                                    roi=self._roi(_SETTLEMENT_TITLE_ROI)))

    def _collect_at_banner(self) -> bool:
        roi = self._roi(_BANNER_ROI)
        return bool(self.device.ocr(expected=_BANNER_WORD, roi=roi)
                    and self.device.ocr(expected="遠征", roi=roi)
                    and not self.device.ocr(expected="強制", roi=roi))

    def _collect_at_home(self) -> bool:
        return bool(self.device.template_match(_HOME_TEMPLATE))

    def _collect_tap(self):
        width, height = self.device.base_size
        self.device.click(Point(round(width * _TAP_POINT[0]),
                                round(height * _TAP_POINT[1])))

    def _collection_facts(self, after, exclude=()):
        """日服收据通道未建（/conquest 归来报文未样本化）：恒返回 []，
        公共循环自动落到视觉流水账。不借默认值装出有收据。"""
        return []

    def _forget_collected_records(self, receipts):
        """日服无收据通道，公共循环拿到空收据就不会走到这；防御性保留。"""

    # ==================== 结算观察与流水账 ====================

    def observe_expedition_settlement(self, via: str, seen: list = None,
                                      sequence: int = None, record: bool = True) -> dict | None:
        """
        日服远征结算屏观察哨。当前画面是结算屏时把能确认的事实记下来，
        返回观察记录；不是结算屏返回 None。

        诚实契约与国服一致：只观察、不点击；认不出的一律记 unknown——
        部队号读不出不会默认成某队，结果读不出不会默认成「成功」。
        seen 是调用方持有的像素指纹列表：同一屏没翻动时凭指纹只报一次新。
        队伍与地图需两帧一致，奖励明细仍保留 unknown。
        """
        if not self._collect_at_settlement():
            return None
        # 转场半途保护（与国服同款）：标题连看两帧都在才认，防读进翻页动画
        first = self.device.screenshot()
        time.sleep(0.4)
        self._collect_refresh_frame()
        if not self._collect_at_settlement():
            return None

        fingerprint = self._settlement_fingerprint(self.device.screenshot())
        if fingerprint and seen is not None:
            if fingerprint in seen:
                return {"new": False}
            seen.append(fingerprint)

        details = _settlement_details(first)
        if details and details != _settlement_details(self.device.screenshot()):
            details = None
        self._visible_settlement = details
        team, era, slot, name, result = details or (None, None, None, None, "unknown")
        return {"new": True, "via": via, "sequence": sequence,
                "team_no": team, "era": era, "slot": slot, "map_name": name,
                "result": result, "rewards": "unknown",
                "fingerprint": fingerprint, "observed_at": int(time.time())}

    def _record_visual_settlement(self, obs: dict, sequence: int):
        """视觉结算记账：写日服本地流水账 JSONL（诚实 unknown，不臆造）。"""
        record = {"ts": int(time.time()), "server": "jp", "via": obs.get("via"),
                  "sequence": sequence, "team_no": obs.get("team_no"),
                  "era": obs.get("era"), "slot": obs.get("slot"),
                  "map_name": obs.get("map_name"),
                  "result": obs.get("result", "unknown"),
                  "rewards": obs.get("rewards", "unknown"),
                  "fingerprint": obs.get("fingerprint")}
        JP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(JP_DATA_DIR / "collect_journal.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._settlement_count = sequence

    def _fresh_party(self, since):
        deadline = time.monotonic() + jp_sally.PARTY_DATA_WAIT
        while time.monotonic() < deadline:
            latest = self.watch.latest()
            if latest and latest[0] >= since:
                return latest[1]
            time.sleep(.3)
        return {}

    def redispatch_stream(self, sakura_before_dispatch=False):
        if not getattr(self, "_settlement_count", 0):
            return
        before = getattr(self, "_before_collection", {})
        details = getattr(self, "_visible_settlement", None) if self._settlement_count == 1 else None
        if details and details[-1] == "失败":
            yield "[收菜] 本次远征失败，不重复派遣"
            return
        if not before and (not details or details[-1] not in ("成功", "大成功")):
            yield "[收菜] 未确认收取前的远征队伍，本次跳过再派"
            return
        try:
            records = json.loads((JP_DATA_DIR / "state" / "expeditions.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            records = {}
        if not isinstance(records, dict) or not records:
            yield "[收菜] 没有可核对的原图记录，本次跳过再派"
            return
        visible = _visible_route(details, records)
        if details and not visible:
            yield "[收菜] 结算画面与上次派遣记录不符，本次跳过再派"
            return
        boundary = time.time()
        yield from self.navigate_to_stream("远征")
        after = self._fresh_party(boundary)
        routes = _confirmed_original_routes(before, after, records, self._settlement_count)
        if visible:
            team, route = visible
            if not before and jp_party.party_status(after, team) == 1:
                routes = {team: route}
            elif team not in routes:
                routes = {}
        if not routes:
            yield "[收菜] 没有同时核对上归来队伍和原图，本次跳过再派"
            return
        if len(routes) < self._settlement_count:
            yield "[收菜] 有归来队伍的原图未核实，只再派核对成功的队伍"
        for team, (era, slot, name) in routes.items():
            yield f"[收菜] 部队{team}确认归来，派回「{name}」"
            from ..jp_expedition_sakura import before_dispatch
            yield from before_dispatch(self, team, sakura_before_dispatch)
            if not (yield from jp_expedition.dispatch_stream(self, team, era, slot, name)):
                raise jp_sally.SallyStop(f'部队{team}再派未确认成功')

    # ==================== 内部 ====================

    def _roi(self, rel) -> Region:
        """比例 ROI → 基准像素 Region。"""
        width, height = self.device.base_size
        return Region(round(width * rel[0]), round(height * rel[1]),
                      round(width * rel[2]), round(height * rel[3]))

    @staticmethod
    def _settlement_fingerprint(frame):
        """结算屏像素指纹：中部主体降采样哈希。不同队伍/地图的结算屏
        文字不同则指纹不同；同一张屏在 CDP 取帧下像素确定，指纹稳定。"""
        if frame is None:
            return None
        w, h = frame.size
        body = frame.crop((int(w * _FINGERPRINT_CROP[0]), int(h * _FINGERPRINT_CROP[1]),
                           int(w * _FINGERPRINT_CROP[2]), int(h * _FINGERPRINT_CROP[3])))
        body = body.convert("L").resize((64, 48))
        return hashlib.md5(body.tobytes()).hexdigest()


class JpExpeditionCollect(JpExpeditionCollectViewMixin,
                          jp_expedition.JpExpedition,
                          ExpeditionCollectMixin):
    """日服远征收取宿主：JpExpedition 的导航/设备/屏幕识别 +
    日服画面钩子 + 公共循环。"""


def run_script(config_path=None, params: dict | None = None):
    """面板脚本入口。打开再派时才同步队伍，收取失败时不派。"""
    from ..flow_control import FlowAborted
    params = params or {}
    redispatch = params.get("redispatch") in (True, "same")
    try:
        with (jp_game_device.JpGameDevice(jp_browser.JpBrowser()) as device,
              ExitStack() as stack):
            watch = None
            if redispatch:
                try:
                    watch = stack.enter_context(jp_party.PartyWatch())
                except jp_party.PartyWatchError:
                    yield "[收菜] 日服队伍数据未连上，本次只收远征"
            host = JpExpeditionCollect(device, watch=watch)
            completed = yield from host.collect_expedition_stream()
            if completed is False:
                raise FlowAborted('日服远征收取未确认')
            if watch is not None:
                yield from host.redispatch_stream(params.get('sakura_before_dispatch', False))
    except jp_sally.SallyStop as exc:
        raise FlowAborted(str(exc)) from exc


def clear_return(nav, scene, *, defer=False):
    """本丸导航时只接续明确的归来画面，不主动换页或再派。"""
    if scene not in ('home', 'unknown', 'dialog') or not callable(getattr(type(nav.device), 'ocr', None)):
        return False
    host = JpExpeditionCollect(nav.device, log=nav.log)
    if not host._return_visible(scene):
        return False
    if defer:
        return True
    host._return_on_screen = True
    stream = host.collect_expedition_stream()
    while True:
        try:
            line = next(stream)
        except StopIteration as done:
            if not done.value:
                raise jp_sally.SallyStop("远征归来后没能确认回到本丸")
            return True
        nav.log(line)
