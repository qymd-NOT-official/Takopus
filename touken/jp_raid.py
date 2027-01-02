"""日服冬季連隊戦。仅游戏内单圈自动行军，不补手形、不使用道具。"""
from __future__ import annotations

import time

import numpy as np

from . import jp_ocr, jp_party, jp_raid_report, jp_sally, jp_sortie, jp_vision
from .device_adapter import Point
from .flows.raid_loop import RaidLoopMixin
from .flows.report_judge import Verdict
from .jp_sally import SallyStop

# jp-raid 的手形、首圈归来后的第六个空槽、周回锁、说明气泡边缘和箭头均裁自 2026-12-30
# 日服冬季联队战 JpGameDevice.screenshot(force=True) 原帧 1508×1003。
DIFFICULTIES = ('易', '普', '難', '超難')
RAN_TITLES = ('昼戦の乱', '夜戦の乱', '昼夜の乱', '遠戦の乱', '堅牢の乱')


def _read(image, box):
    return ''.join(x[0] for x in jp_ocr.read_tokens(image.crop(box)) if x[1] >= .75)


def _clear_title(image, difficulty):
    title = _read(image, (200, 305, 1300, 475))
    title = ''.join(title.split()).replace('·', '・')
    level = DIFFICULTIES[difficulty-1]
    if f'難易度・{level}クリア' in title:
        return True
    # 乱替代原图位，结算可能只显示乱的名字。若同时标有普通难度，仍须相符。
    if any(f'難易度・{other}' in title for other in DIFFICULTIES if other != level):
        return False
    return any(f'{name}クリア' in title for name in ('難易度・乱', *RAN_TITLES))


def _guide(image, *, on_map=False):
    if not jp_vision.find(image, 'jp-raid/arrow', roi=(.72, .49, .08, .1), threshold=.92):
        return False
    edges = ('map-bubble',) if on_map else ('bubble', 'win-bubble')
    return any(jp_vision.find(image, 'jp-raid/' + edge, roi=(.40, .32, .1, .1), threshold=.92)
               for edge in edges)


def _loop_off(image):
    # 从同一张实测图中单独核对左侧滑块和右侧「切」。已解锁时锁标会消失，
    # 开关对比度也会变化；不能只凭锁或按钮底色判断。
    if image.size != (1508, 1003):
        return False
    switch = jp_vision.load_template('jp-raid/loop-locked')
    area = image.crop((740, 230, 994, 370))
    knob = jp_vision.match(area, switch.crop((72, 25, 128, 74)), threshold=.90)
    label = jp_vision.match(area, switch.crop((143, 29, 188, 69)), threshold=.90)
    return (knob is not None and label is not None
            and abs((label.nx - knob.nx) * area.width - 65.5) <= 3
            and abs((label.ny - knob.ny) * area.height) <= 3)


def _winter(image):
    return (image.size == (1508, 1003)
            and '連隊戦' in _read(image, (486, 142, 748, 220))
            and '部隊選択' in _read(image, (1280, 730, 1450, 844))
            and '御' in _read(image, (880, 304, 1200, 356)))


def _selected(image, difficulty):
    # 选中卡片有亮绿下边，未选中和说明气泡背后的灰暗底色不算。
    x = 125 + 332 * (difficulty - 1)
    r, g, b = np.asarray(image.crop((x+20, 537, x+260, 547)))[:, :, :3].T
    return ((g > 220) & (r < 185) & (b < 145)).mean() > .25


class NoPasses(Exception):
    """只在六个手形槽都已确认为空时正常收工。"""


def _passes(image):
    if not _winter(image):
        raise SallyStop('未确认冬季联队战，无法核对手形')
    count = 0
    for slot in range(6):
        x = 316 + round(61.3 * slot)
        cell = image.crop((x - 30, 302, x + 30, 359))
        if jp_vision.match(cell, jp_vision.load_template('jp-raid/pass'), threshold=.90):
            if count != slot:
                raise SallyStop('手形栏显示不完整，停止出阵')
            count += 1
        elif not jp_vision.match(cell, jp_vision.load_template('jp-raid/empty-pass'), threshold=.90):
            raise SallyStop('看不清剩余手形，停止出阵')
    return count


class JpRaid(jp_sortie.JpSortie):
    def open_event(self):
        scene = self._goto_sortie()
        image = self.device.screenshot(force=True)
        if scene == 'map' and _winter(image):
            return image
        if scene not in ('era', 'map') or _read(image, (35, 388, 95, 540)) != '催物':
            raise SallyStop('没有认出催物入口，请回本丸后重试')
        self.device.click(Point(62, 460))
        time.sleep(1.3)
        for _ in range(20):
            image = self.device.screenshot(force=True)
            if (_guide(image, on_map=True)
                    and '連隊戦' in _read(image, (486, 142, 748, 220))):
                self.device.click(Point(950, 465))
                time.sleep(1.7)
                continue
            if _winter(image):
                return image
            time.sleep(.7)
        raise SallyStop('未确认冬季联队战，请查看本期活动或首次说明')

    def open_team(self, difficulty):
        image = self.device.screenshot(force=True)
        if not _passes(image):
            raise NoPasses
        x = 125 + 332 * (difficulty - 1)
        # 普通与乱共用同一图位，点选前后均由 _passes 确认活动页。
        if not _selected(image, difficulty):
            self.device.click(Point(x+152, 445))
            time.sleep(1)
        image = self.device.screenshot(force=True)
        if not _passes(image):
            raise NoPasses
        if [slot for slot in range(1, 5) if _selected(image, slot)] != [difficulty]:
            raise SallyStop('没有核实联队战难度，请先看完活动说明')
        self.device.click(Point(1360, 790))
        self._wait({'team'}, jp_sally.NAV_TIMEOUT, {'loading', 'map', 'unknown'}, '联队战部队选择')

    def _configure_march(self, auto_march):
        image = self.device.screenshot(force=True)
        if self.classify(image) != 'team':
            raise SallyStop('没有确认联队战部队页')
        active = self._automarch_active(image)
        self._click_hit('team/automarch-active' if active else 'edo/march-auto',
                        '自动行军设置', image=image)
        self._wait({'automarch_dialog'}, 12, {'loading', 'team'}, '核对自动行军')
        # 等弹窗动画结束，连续两帧确认，避免把切换中的滑块当成已关闭。
        previous_off = False
        for _ in range(5):
            image = self.device.screenshot(force=True)
            off = self.classify(image) == 'automarch_dialog' and _loop_off(image)
            if off and previous_off:
                break
            previous_off = off
            time.sleep(.3)
        else:
            self._save_debug(image)
            raise SallyStop('未确认自動周回为「切」，请关闭周回后重试，未出阵')
        if not active:
            if _read(image, (790, 711, 1016, 792)) != '依頼する':
                raise SallyStop('未确认单圈行军委托按钮')
            self._click_near('dialog/automarch-request', jp_sally.AUTOMARCH_CONFIRM_OFFSET,
                             '委托自动行军', image=image)
            time.sleep(1.3)
        image = self.device.screenshot(force=True)
        if self.classify(image) == 'automarch_dialog':
            if not _loop_off(image):
                self._save_debug(image)
                raise SallyStop('委托后未确认自動周回为「切」，停止出阵')
            self._click_near('dialog/automarch-request', jp_sally.DIALOG_CLOSE_OFFSET,
                             '关闭自动行军设置', image=image)
        self._wait({'team'}, 12, {'automarch_dialog', 'loading'}, '返回选队页')

    def _depart(self):
        self._click_hit('team/depart', '联队战出阵')
        time.sleep(1.5)
        image = self.device.screenshot(force=True)
        self.require_prompt(image)

    def require_prompt(self, image):
        if not _prompt(image):
            self._save_debug(image)
            raise SallyStop('未确认联队战手形、道具或出阵提示，已停止，未点击确认')


def _has_pass(image):
    return jp_vision.find(image, 'jp-raid/pass', threshold=.90,
                          roi=(.37, 181/image.height, .26, 56/image.height)) is not None


def _prompt(image):
    if (not _has_pass(image)
            or _read(image, (693, 115, 803, 165)) != '出陣'
            or _read(image, (425, 235, 1080, 298)).rstrip('？?') != '通行手形を消費して出陣してもよろしいですか'
            or _read(image, (636, 763, 855, 832)) != '決定'):
        return False
    # 三个倍率道具的勾选框必须均为空，行标题避免误认其他活动的手形窗。
    for y, name in zip((398, 540, 683), ('二十倍枡', '十倍枡', '三倍枡')):
        if _read(image, (524, y-69, 702, y-29)) != name:
            return False
        inside = np.asarray(image.crop((323, y-9, 342, y+9)))
        if inside.min() < 200 or np.ptp(inside) > 22:
            return False
    return True


def _empty_warning(image):
    return (_read(image, (630, 240, 856, 294)) == '出陣警告'
            and _read(image, (458, 345, 1032, 501)) ==
            'いずれかの部隊に刀装を装備していない刀剣がいますこのまま出陣しますか？'
            and _read(image, (812, 620, 990, 681)) == 'はい')


class RaidDeparture(jp_sortie._Departure, RaidLoopMixin):
    config = {'raid': {'auto_buy_ticket': False}}

    def __init__(self, nav, watch, team, allow_empty=False):
        super().__init__(nav, watch, team, 19, True, 'heavy')
        self.allow_empty = allow_empty
        self.completed = 0
        self.started = None
        self.return_after = None
        self.device.raid_first_get = []
        self.story_names = []

    def _round_details(self, *, cleared):
        details = dict(team_no=self.team, first_get=list(self.device.raid_first_get),
                       story_names=list(self.story_names))
        if self.started is not None:
            details['elapsed'] = round(time.monotonic() - self.started, 1)
        before = getattr(self, 'expected_payload', None)
        if not isinstance(before, dict):
            return details
        after = None
        if cleared and self.return_after is not None:
            try:
                latest = self.nav._await_party_data(self.watch, after=self.return_after)
                if latest and latest[0] > self.return_after:
                    after = latest[1]
            except Exception as exc:
                self.nav.log(f'[联队战] 归来同步未完成（{type(exc).__name__}）')
        try:
            details['training'] = jp_raid_report.training(before, after, self.team)
        except Exception as exc:
            self.nav.log(f'[联队战] 练级明细未能核对（{type(exc).__name__}），保留本圈记录')
        return details

    def record_event(self, event_type, **payload):
        if event_type == 'raid.round_completed' and self.started is not None:
            payload.update(self._round_details(cleared=True))
            self.started = None
        result = self.nav.record_event(event_type, **payload)
        if event_type == 'raid.round_completed':
            if not result:
                self.nav.log('[联队战] 本圈通关记录未能写入账本')
            first = payload.get('first_get', [])
            stories = payload.get('story_names', [])
            ordinary = [name for name in stories if name not in first]
            if ordinary:
                self.nav.log('[联队战] 入手演出：' + '、'.join(ordinary))
            if 'training' in payload:
                report = payload['training']
                self.nav.log(f"[联队战] 第 {payload['sequence']} 圈 · {payload['elapsed']} 秒 · "
                             + jp_raid_report.describe(report))
                names = '、'.join(i['name'] for i in report.get('newly_seen', [])
                                 if i['name'] not in first and i['name'] not in stories)
                if names:
                    self.nav.log(f'[联队战] 名单新增观察：{names}（掉落来源未确认）')
        if event_type == 'raid.round_completed' and 'shells_total' in payload:
            gain = f"本圈 +{payload['shells']:,}，" if 'shells' in payload else ''
            self.nav.log(f"[联队战] 御岁魂 {gain}累计 {payload['shells_total']:,}")
        return result

    def run(self, rounds, difficulty):
        try:
            return (yield from self._run(rounds, difficulty))
        except (Exception, GeneratorExit) as exc:
            if self.started is not None:
                reason = str(exc) if isinstance(exc, SallyStop) else (
                    '任务停止' if isinstance(exc, GeneratorExit) else type(exc).__name__)
                try:
                    self.nav.record_event('raid.round_interrupted', difficulty=difficulty,
                                          sequence=self.completed + 1, reason=reason,
                                          **self._round_details(cleared=False))
                except Exception:
                    self.nav.log('[联队战] 未能记录中止明细')
            raise

    def _run(self, rounds, difficulty):
        try:
            result = yield from self.raid_stream(
                max_rounds=rounds, team_no=self.team, difficulty_no=difficulty,
                use_triple=False, auto_buy_ticket=False, max_buys=0,
                auto_march=True, rotate_captain=False)
        except NoPasses:
            status = f'现有手形用完，完成 {self.completed}/{rounds} 圈，不补票'
            yield f'[联队战] {status}'
            result = Verdict(True, status)
        if not result.ok:
            raise SallyStop(result.status or '联队战未完成')
        self.nav._go_home()
        return result

    def _raid_team_error(self, team):
        return None if team == self.team and 1 <= team <= 5 else '部队编号不符'

    def _raid_enter_stream(self, cfg):
        yield '[联队战] 只用现有手形，不使用倍率道具'
        self.nav._go_home()
        self.party_after = time.time()
        self.nav.open_event()
        return '冬季联队战'

    def set_progress(self, text):
        self.nav.log(text)

    def _raid_march_config(self, cfg, entered):
        return {'single': True}

    def _raid_auto_march_stream(self, cfg):
        # 选队后由共享 _click_depart 核验实际委托状态，无法委托即停。
        yield '[联队战] 核对单圈自动行军'
        return True

    def _expedition_takeover_requested(self):
        return False

    def _read_shells_total(self, cfg):
        image = self.device.screenshot(force=True)
        if _winter(image):
            value = _read(image, (1018, 308, 1216, 353)).replace(',', '')
            if value.isdecimal():
                return int(value)
        return None

    def _raid_open_team_stream(self, cfg, difficulty):
        self.difficulty = difficulty
        yield f'[联队战] {DIFFICULTIES[difficulty - 1]} · 部队{self.team}'
        if self.completed:
            if not _passes(self.device.screenshot(force=True)):
                raise NoPasses
            self.nav._go_home()
            # 上圈战斗中及归城时的更新不能作为本圈的验伤依据。
            self.party_after = time.time()
            self.nav.open_event()
        count = _passes(self.device.screenshot(force=True))
        if not count:
            raise NoPasses
        yield f'[联队战] 现有手形 {count} 张，核对本圈部队状态'
        self.nav.open_team(difficulty)
        if not self.nav._await_party_data(self.watch, after=self.party_after):
            raise SallyStop('未收到本圈部队状态，停止出阵')
        return True

    def _raid_departure_config_stream(self, cfg, entered):
        yield '[联队战] 核对部队伤势和气力'
        return {'confirm_ui': True}

    def _save_raid_failure_frame(self, reason):
        self.nav._save_debug(self.device.screenshot(force=True))

    def _match_departure_prompt(self, cfg):
        self.nav.require_prompt(self.device.screenshot(force=True))
        return True

    def _deny_heavy_injury_warning(self, cfg):
        # 只接受特定手形确认页，其余（包括重伤警告）均已拦截。
        return False

    def _match_departure_button(self, cfg):
        self.nav.require_prompt(self.device.screenshot(force=True))
        self.device.raid_first_get = []
        self.story_names.clear()
        self.started = time.monotonic()
        self.return_after = None
        return Point(745, 798)

    def _raid_watch_round_stream(self, delegated):
        if not delegated:
            raise SallyStop('单圈自动行军未启用')
        deadline = time.monotonic() + 900
        seen_battle = warned = cleared = False
        guides = story = 0
        last_story_tap = None
        last_points = pending_points = None
        while time.monotonic() < deadline:
            # 入手演出后结算画面短暂，多采几帧，不增加剧情点击频率。
            settling = (last_story_tap is not None and not cleared
                        and time.monotonic() - last_story_tap < 15)
            time.sleep(.4 if settling else 2)
            frame_time = time.time()
            image = self.device.screenshot(force=True)
            if image.size != (1508, 1003):
                raise SallyStop('游戏画面尺寸已改变，请检查游戏')
            marching = '自動行軍中' in _read(image, (640, 146, 880, 207))
            if marching and _guide(image):
                guides += 1
                if guides > 22:
                    raise SallyStop('首次出阵说明没有结束，请手动查看')
                self.device.click(Point(950, 465))
                continue
            # 结算标题和行军标记、计数区各自过渡，不能要求三者同时读对。
            if marching and not cleared:
                self.return_after = frame_time
            if not cleared and (seen_battle or marching):
                cleared = _clear_title(image, self.difficulty)
                if cleared and not marching:
                    continue
            if marching:
                seen_battle = True
                points = _read(image, (310, 118, 403, 153))
                # 数字翻动时可能多读一位。仅播报稳定值，记账仍取活动页前后差。
                if points.isdecimal() and points == pending_points and points != last_points:
                    yield f'[联队战] 行军中，本圈御岁魂 {points}'
                    last_points = points
                pending_points = points
                continue
            pending_points = None
            if not seen_battle and not warned and _empty_warning(image):
                if not self.allow_empty:
                    raise SallyStop('游戏提示有刀剑未装备刀装，请人工确认')
                warned = True
                yield '[联队战] 按本次设置保留原装备'
                if not _empty_warning(self.device.screenshot(force=True)):
                    raise SallyStop('空装提醒已变化，停止确认')
                self.device.click(Point(902, 650))
                continue
            screen = self.nav.classify(image)
            if seen_battle and screen == 'story':
                if settling and time.monotonic() - last_story_tap < 2:
                    continue
                story += 1
                if story > jp_sally.STORY_TAP_LIMIT:
                    raise SallyStop('获得刀剑演出未结束，请查看游戏')
                from .first_get import jp_story_name
                try:
                    name = jp_story_name(image)
                    if name and name not in self.story_names:
                        self.story_names.append(name)
                except Exception:
                    self.nav.log('[联队战] 未读清入手名牌，跳过本帧记录')
                self.nav._tap_story(story)
                last_story_tap = time.monotonic()
                continue
            if screen == 'dialog':
                raise SallyStop('遇到未确认的提示，已停止，请查看游戏')
            if seen_battle and _winter(image):
                if not cleared:
                    raise SallyStop('已返回联队战，未确认通关，停止后续圈次')
                self.completed += 1
                return True, 0
        self._save_raid_failure_frame('timeout')
        raise SallyStop('未确认联队战结算，停止出阵')


def run_script(config_path=None, params=None):
    from . import jp_browser, jp_game_device
    from .flow_control import FlowAborted

    params = params or {}
    numbers = []
    for key, limit in (('team_no', 5), ('difficulty', 4), ('rounds', 6)):
        value = params.get(key, 1)
        if str(value) not in {str(i) for i in range(1, limit + 1)}:
            raise ValueError('请检查部队、难度和圈数')
        numbers.append(int(value))
    team, difficulty, rounds = numbers
    try:
        with jp_game_device.JpGameDevice(jp_browser.JpBrowser()) as device, jp_party.PartyWatch() as watch:
            nav = JpRaid(device)
            device.first_get_source = f"冬季联队战 · {DIFFICULTIES[difficulty - 1]}"
            runner = RaidDeparture(nav, watch, team, params.get('allow_empty') is True)
            return (yield from runner.run(rounds, difficulty))
    except (jp_party.PartyWatchError, jp_vision.TemplateNotFound, SallyStop) as exc:
        raise FlowAborted(str(exc)) from exc
