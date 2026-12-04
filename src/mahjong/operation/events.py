"""入力イベントの定義と、行動から入力イベントへの変換。

イベントは、画面に送る入力の最小の単位（移動・ボタンの押し下げ・離す・キーを押す）。
送る先（OS の入力や記録）は backend が担う。ここは値だけを扱うので、どの OS でも試せる。
"""

from dataclasses import dataclass

from mahjong.operation.geometry import Rect, to_screen

BUTTON_LEFT = 1
BUTTON_RIGHT = 3


@dataclass(frozen=True)
class MouseMove:
    """マウスを画面の位置（x, y）へ動かす。画素で表す。"""

    x: int
    y: int


@dataclass(frozen=True)
class MouseClick:
    """マウスのボタンを押して離す。位置へは、直前に MouseMove で移動している前提。

    フィールド:
        x: クリックする x 座標（画素）
        y: クリックする y 座標（画素）
        button: ボタン番号（1 が左、3 が右）
    """

    x: int
    y: int
    button: int = BUTTON_LEFT


@dataclass(frozen=True)
class KeyTap:
    """キーを1回押して離す。key は X11 のキーシンボル名（例: "a"、"Return"、"Escape"）。"""

    key: str


# JSON-like comment
# {
#   "責務": { "click_events": "画像の上の1点を、画面の位置へ変換して、移動とクリックの列にする" },
#   "処理": ["to_screen で画面の位置を求める", "その位置へ移動し、同じ位置で左ボタンのクリックをする"],
#   "引数": {
#     "x": "画像の上の x 座標（画素）",
#     "y": "画像の上の y 座標（画素）",
#     "image_size": "画像の大きさ",
#     "region": "画像が映している画面の範囲"
#   },
#   "戻り値": { "events": "MouseMove と MouseClick の列" },
#   "エラー": { "OutOfRegionError": "変換できない位置" }
# }
def click_events(x: int, y: int, image_size: tuple[int, int], region: Rect) -> list:
    sx, sy = to_screen(x, y, image_size, region)
    return [MouseMove(sx, sy), MouseClick(sx, sy, BUTTON_LEFT)]
