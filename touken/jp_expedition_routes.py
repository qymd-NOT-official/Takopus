"""日服普通远征。A1～A4 对照游戏，后续路线参考 https://wikiwiki.jp/toulove/遠征 。"""
import re

ROUTES = {
    "A1": ("鳥羽・伏見の戦い", "00:10"), "A2": ("世直し一揆", "00:30"),
    "A3": ("甲州勝沼の戦い", "00:20"), "A4": ("白河戦線", "01:00"),
    "B1": ("公武合体運動", "01:30"), "B2": ("加役方人足寄場", "03:00"),
    "B3": ("享保の大飢饉", "02:00"), "B4": ("天下泰平", "02:30"),
    "C1": ("美濃国の決戦", "04:00"), "C2": ("反旗を翻した原因", "03:00"),
    "C3": ("安土城の警備", "10:00"), "C4": ("天下布武", "08:00"),
    "D1": ("長篠城攻城戦", "02:00"), "D2": ("西上作戦", "05:00"),
    "D3": ("甲相駿三国同盟", "12:00"), "D4": ("比叡山延暦寺", "06:00"),
    "E1": ("鎌倉防衛戦", "12:00"), "E2": ("元寇防塁", "18:00"),
    "E3": ("流鏑馬揃え", "15:00"), "E4": ("奥州合戦", "20:00"),
}


def kanji(text):
    return re.sub(r"[^一-鿿]", "", text)


def route_params(code):
    if not isinstance(code, str) or code not in ROUTES:
        raise ValueError("请选择有效的日服远征路线")
    return "ABCDE".index(code[0]) + 1, int(code[1]), ROUTES[code][0]


def check_name(era, slot, name):
    expected = ROUTES["ABCDE"[era-1] + str(slot)][0]
    if kanji(name) != kanji(expected) and not (
            (era, slot) == (1, 1) and kanji(name) == "鳥羽伏見"):
        raise ValueError(f"远征图名与所选位置不符，请确认是否要去「{expected}」")
    return expected


def preserve_route(params):
    """旧设置没有路线编号，保留原卡位和图名，不能套用新表单的 A1。"""
    if isinstance(params, dict) and "route" not in params and params.keys() & {"era", "map_slot", "map_name"}:
        params["route"] = "manual"
