"""ドラの計算。表示牌から、ドラになる牌を求める。

王牌（山の最後の14枚）のうち、表示牌は王牌の先頭から数えて5番目（0から数えて4番目）、裏ドラ表示牌は6番目（0から数えて5番目）とする。
"""

from mahjong.tiles import KIND_COUNT
from mahjong.wall import DEAD_WALL_SIZE, tile_kind

# 王牌の中でドラ表示牌に使う位置（0から数える）
DORA_INDICATOR_INDEX = 4
# 王牌の中で裏ドラ表示牌に使う位置（0から数える）。立直のときだけ使う
URA_INDICATOR_INDEX = 5


# JSON-like comment
# {
#   "責務": { "dora_of": "表示牌の種類から、ドラになる牌の種類を求める" },
#   "処理": ["数牌は同じ色の次の数字にする（9の次は1）", "風牌は東→南→西→北→東の順にする", "三元牌は白→發→中→白の順にする"],
#   "引数": { "indicator": "表示牌の種類（0〜33）" },
#   "戻り値": { "kind": "ドラになる牌の種類" }
# }
def dora_of(indicator: int) -> int:
    if indicator < 27:
        suit, number = divmod(indicator, 9)
        return suit * 9 + (number + 1) % 9
    if indicator < 31:
        return 27 + (indicator - 27 + 1) % 4
    return 31 + (indicator - 31 + 1) % 3


# JSON-like comment
# {
#   "責務": { "indicators": "牌山の王牌から、表示牌と裏ドラ表示牌の種類を取り出す" },
#   "処理": ["王牌の先頭からの位置で表示牌と裏ドラ表示牌を取り出す"],
#   "引数": { "wall": "牌山（牌の種類の列、136枚）" },
#   "戻り値": { "dora": "表示牌の種類", "ura": "裏ドラ表示牌の種類" }
# }
def indicators(wall: tuple[int, ...]) -> tuple[int, int]:
    dead_start = len(wall) - DEAD_WALL_SIZE
    return tile_kind(wall[dead_start + DORA_INDICATOR_INDEX]), tile_kind(wall[dead_start + URA_INDICATOR_INDEX])


# JSON-like comment
# {
#   "責務": { "indicator_kinds": "槓の数に応じて、表示牌と裏ドラ表示牌の種類を並べる" },
#   "処理": [
#     "王牌の先頭4枚は嶺上牌に使う",
#     "表示牌は王牌の5番目から2枚ずつ、槓の数+1枚",
#     "裏ドラ表示牌は表示牌の1つずつ後ろ"
#   ],
#   "引数": { "wall": "牌山（136枚）", "kans": "槓の数（全員の合計）" },
#   "戻り値": { "dora": "表示牌の種類の列", "ura": "裏ドラ表示牌の種類の列" }
# }
def indicator_kinds(wall: tuple[int, ...], kans: int) -> tuple[list[int], list[int]]:
    dead_start = len(wall) - DEAD_WALL_SIZE
    dora = [tile_kind(wall[dead_start + DORA_INDICATOR_INDEX + 2 * i]) for i in range(kans + 1)]
    ura = [tile_kind(wall[dead_start + URA_INDICATOR_INDEX + 2 * i]) for i in range(kans + 1)]
    return dora, ura


# JSON-like comment
# {
#   "責務": { "count_dora": "手牌に含まれるドラの枚数（表と、立直なら裏を合わせた数）を求める" },
#   "処理": ["表示牌からドラを決める", "手牌の中のドラの枚数を数える", "立直なら裏ドラ表示牌からも数える"],
#   "引数": {
#     "counts": "手牌の牌の種類ごとの枚数（長さ34）",
#     "wall": "牌山（136枚）",
#     "riichi": "立直をしていれば真"
#   },
#   "戻り値": { "count": "ドラの枚数" },
#   "補足": ["赤ドラは未対応。赤ドラを入れるときは、ここで加える"]
# }
def count_dora(counts: list[int] | tuple[int, ...], wall: tuple[int, ...], riichi: bool, kans: int = 0) -> int:
    dora, ura = indicator_kinds(wall, kans)
    total = sum(counts[dora_of(kind)] for kind in dora)
    if riichi:
        total += sum(counts[dora_of(kind)] for kind in ura)
    return total
