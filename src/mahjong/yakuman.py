"""役満の判定。副露の有無に応じて、役満の単位（ダブル役満は2）を返す。

国士無双・九蓮宝燈は形で判定し、その他の役満は面子と雀頭の分解から判定する。
採点（点数の計算）は scoring.py が行う。この関数は副作用を持たない。
"""

from mahjong.tiles import KIND_COUNT

# 么九牌（1・9の数牌と字牌）
TERMINALS = frozenset({0, 8, 9, 17, 18, 26})
HONORS = frozenset(range(27, 34))
TERMINAL_OR_HONOR = TERMINALS | HONORS
# 緑一色に使える牌（2s3s4s6s8s と發）
GREEN = frozenset({19, 20, 21, 23, 25, 32})
# 風牌と三元牌
WINDS = (27, 28, 29, 30)
DRAGONS = (31, 32, 33)
# 九蓮宝燈の基本の形（1が3枚、2〜8が1枚、9が3枚）
CHUUREN_BASE = (3, 1, 1, 1, 1, 1, 1, 1, 3)


# JSON-like comment
# {
#   "責務": { "standard_units": "面子と雀頭の分解から、役満の単位を列挙する" },
#   "処理": [
#     "四暗刻は門前の刻子が4つのとき（単騎なら2単位）",
#     "大三元、大四喜（2単位）、小四喜は三元牌と風牌の刻子・雀頭で判定する",
#     "字一色、清老頭、緑一色は使われている牌の種類で判定する"
#   ],
#   "引数": {
#     "pair": "雀頭の種類",
#     "triplets": "刻子の種類の列（副露のポンを含む）",
#     "seqs": "順子の始まりの種類の列（副露のチーを含む）",
#     "concealed_triplets": "門前の刻子の数（ロンで明刻になったものを除く）",
#     "closed": "門前（副露なし）なら真",
#     "tanki": "待ちが単騎（雀頭の待ち）なら真"
#   },
#   "戻り値": { "units": "(役満の名前, 単位) の列" }
# }
def standard_units(pair, triplets, seqs, concealed_triplets, closed, tanki):
    units: list[tuple[str, int]] = []
    kinds = {pair} | set(triplets)
    for start in seqs:
        kinds.update((start, start + 1, start + 2))
    if closed and concealed_triplets == 4:
        units.append(("四暗刻単騎", 2) if tanki else ("四暗刻", 1))
    if set(DRAGONS) <= set(triplets):
        units.append(("大三元", 1))
    wind_triplets = set(WINDS) & set(triplets)
    if len(wind_triplets) == 4:
        units.append(("大四喜", 2))
    elif len(wind_triplets) == 3 and pair in WINDS:
        units.append(("小四喜", 1))
    if kinds <= HONORS:
        units.append(("字一色", 1))
    if kinds <= TERMINALS:
        units.append(("清老頭", 1))
    if kinds <= GREEN:
        units.append(("緑一色", 1))
    return units


# JSON-like comment
# {
#   "責務": { "kokushi_units": "国士無双の形（13種の么九牌を全て1枚以上、どれか1種が2枚）かを判定する" },
#   "処理": ["14枚のうち、么九牌13種が全て1枚以上あるか確かめる", "和了牌が対子になっていれば13面待ちで2単位"],
#   "引数": { "counts": "手牌の枚数（長さ34、和了牌を含む）", "win_kind": "和了牌の種類" },
#   "戻り値": { "units": "(役満の名前, 単位) の列。国士でなければ空" }
# }
def kokushi_units(counts, win_kind: int):
    if sum(counts) != 14 or any(counts[kind] == 0 for kind in TERMINAL_OR_HONOR):
        return []
    if counts[win_kind] == 2:
        return [("国士無双十三面待ち", 2)]
    return [("国士無双", 1)]


# JSON-like comment
# {
#   "責務": { "chuuren_units": "九蓮宝燈の形（1つの数牌の色で基本の形に1枚が加わる）かを判定する" },
#   "処理": [
#     "14枚が1つの数牌の色だけであり、基本の形（1が3枚、2〜8が各1枚、9が3枚）を満たすか調べる",
#     "和了牌を除いた13枚が基本の形そのものなら純正九蓮宝燈で2単位"
#   ],
#   "引数": { "counts": "手牌の枚数（長さ34、和了牌を含む）", "win_kind": "和了牌の種類" },
#   "戻り値": { "units": "(役満の名前, 単位) の列。九蓮宝燈でなければ空" }
# }
def chuuren_units(counts, win_kind: int):
    if sum(counts) != 14:
        return []
    for suit in range(3):
        base_index = 9 * suit
        suit_counts = counts[base_index:base_index + 9]
        if sum(suit_counts) != 14:
            continue
        if all(suit_counts[i] >= CHUUREN_BASE[i] for i in range(9)):
            pre = list(counts)
            pre[win_kind] -= 1
            pure = all(pre[base_index + i] == CHUUREN_BASE[i] for i in range(9))
            return [("純正九蓮宝燈", 2)] if pure else [("九蓮宝燈", 1)]
    return []


# JSON-like comment
# {
#   "責務": { "units_total": "役満の単位の合計を数える" },
#   "引数": { "units": "(役満の名前, 単位) の列" },
#   "戻り値": { "total": "単位の合計" }
# }
def units_total(units) -> int:
    return sum(n for _, n in units)
