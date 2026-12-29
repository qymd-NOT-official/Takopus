"""日服独立窗口的网页排版和原有识别坐标之间的换算。"""
from __future__ import annotations

import base64
import threading
import time

from .runtime_paths import BUNDLE_ROOT

# 2026-12-30 日服本丸实测。仅排版网页外层，保留原游戏框及登录流程。
# 页面没有匹配的游戏框时，不遮住登录、维护等网页提示。
_INSTALL = r"""
(() => {
  if (!matchMedia('(display-mode: standalone)').matches ||
      !['play.games.dmm.com', 'pc-play.games.dmm.com'].includes(location.hostname) ||
      !/^\/(play|game)\/tohken\/?$/.test(location.pathname)) return false;
  const frame = document.querySelector('iframe#game_frame');
  if (!frame || !frame.src || frame.offsetWidth !== 1136 || frame.offsetHeight < 640)
    return false;
  const src = new URL(frame.src);
  if (src.protocol !== 'https:' ||
      !['osapi.dmm.com','osapi.games.dmm.com'].includes(src.hostname) ||
      !src.pathname.startsWith('/gadgets/')) return false;
  if (frame.hasAttribute('data-takopus')) return true;
  const style = document.createElement('style');
  style.textContent = `
    html:has(#game_frame[data-takopus]) {overflow:hidden!important}
    body:has(#game_frame[data-takopus])::before {
      content:""; position:fixed; inset:0; background:#121720; z-index:2147483646;
    }
    iframe#game_frame[data-takopus] {
      position:fixed!important; top:50%!important; left:50%!important;
      margin:0!important; border:none!important; z-index:2147483647!important;
      transform-origin:0 0!important;
      transform:scale(var(--takopus-fit)) translate(-568px,-320px)!important;
      clip-path:inset(0 0 calc(100% - 640px) 0)!important;
    }`;
  document.head.append(style);
  const fit = () => frame.style.setProperty('--takopus-fit',
      Math.min(innerWidth / 1136, innerHeight / 640));
  fit();
  frame.setAttribute('data-takopus','');
  if (getComputedStyle(frame).position !== 'fixed') {
    frame.removeAttribute('data-takopus');
    style.remove();
    return false;
  }
  const oldTitle = document.title;
  document.title = '刀剣乱舞 ONLINE';
  const icon = document.createElement('link');
  icon.rel = 'icon';
  const png = '__ICON__';
  if (png && !png.startsWith('_')) {
    icon.href = 'data:image/png;base64,' + png;
    document.head.append(icon);
  }
  addEventListener('resize',fit);
  const observer = new MutationObserver(() => {
    if (frame.isConnected) return;
    observer.disconnect();
    icon.remove();
    if (document.title === '刀剣乱舞 ONLINE') document.title = oldTitle;
    removeEventListener('resize',fit);
    style.remove();
  });
  observer.observe(document.body,{childList:true,subtree:true});
  return true;
})()
"""

MEASURE = """(() => {
  const f = document.querySelector('iframe#game_frame[data-takopus]');
  if (!f) return null;
  const r = f.getBoundingClientRect();
  return [innerWidth,innerHeight,r.left,r.top,r.width,r.width*640/1136];
})()"""


def _follow_window():
    """独立窗口可由玩家单独使用。登录完成、刷新后重新排版。"""
    from . import jp_browser_probe, jp_listener
    from websocket import WebSocketException

    try:
        icon = (BUNDLE_ROOT / 'launcher/assets/fox_idle.png').read_bytes()
    except OSError:
        icon = b''
    install = _INSTALL.replace('__ICON__', base64.b64encode(icon).decode('ascii'))
    deadline = time.monotonic() + 30
    while True:
        time.sleep(1)
        targets = jp_listener._http_json('/json/list')
        if not targets:
            if time.monotonic() > deadline:
                return
            continue
        deadline = time.monotonic() + 5
        pages = [p for p in targets if jp_browser_probe.is_game_page(p)]
        if len(pages) != 1:
            continue
        try:
            socket = jp_listener._CdpSocket(pages[0]['webSocketDebuggerUrl'])
            try:
                socket.call('Page.enable')
                while True:
                    installed = socket.call('Runtime.evaluate', {
                        'expression': install, 'returnByValue': True,
                    }).get('result', {}).get('value')
                    if not installed:
                        time.sleep(1)
                        break
                    # 排版由网页随窗口大小调整。只在页面重新加载时再安装。
                    while True:
                        event = socket.backlog.pop(0) if socket.backlog else socket.recv()
                        if event and event.get('method') == 'Page.frameNavigated':
                            break
            finally:
                socket.close()
        except (RuntimeError, TimeoutError, OSError, WebSocketException):
            continue


def follow_window():
    threading.Thread(target=_follow_window, name='jp-window', daemon=True).start()


# 旧运行帧 1508×1003 中游戏左上角 (35,80)，原图 1420×800。
# 玩家看到完整游戏，识别用图补回边距，点按/拖动/滚动走逆变换。
WIDTH, HEIGHT = 1508, 1003
LEFT, TOP, GAME_W, GAME_H = 35, 80, 1420, 800


def restore_frame(image, rect):
    from PIL import Image
    w, h, x, y, width, height = rect
    sx, sy = image.width / w, image.height / h
    box = (round(x * sx), round(y * sy), round((x + width) * sx), round((y + height) * sy))
    result = Image.new('RGB', (WIDTH, HEIGHT), 'white')
    result.paste(image.crop(box).resize((GAME_W, GAME_H)), (LEFT, TOP))
    return result


def map_input(params, rect):
    _, _, x, y, width, height = rect
    u, v = (params['x'] - LEFT) / GAME_W, (params['y'] - TOP) / GAME_H
    if not (0 <= u < 1 and 0 <= v < 1):
        raise ValueError('点击位置在游戏画面之外')
    return {**params, 'x': x + width * u, 'y': y + height * v}
