"""手牌の並びの偏り（テトリスの穴の数と列の高さのばらつき）に基づく評価の部品（SmoothComponent）。

テトリスの評価の考え方（穴の数・列の高さのばらつき）だけを借りる。テトリスは実装しない。
麻雀では、同じ種類（萬・筒・索）の 9 つの数牌を「列」、その枚数を「高さ」とみなす。
高さがばらついていたり、途中に空の列（穴）があったりすると、順子・刻子の候補が偏っている。
EXTENDED_COMPONENTS に登録する。既定の COMPONENTS には入れない。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 数牌の色の数（萬・筒・索）と、1色の列の数（1〜9）
_SUIT_COUNT = 3
_SUIT_SIZE = 9
# 偏りの重み（列の高さの分散と、穴の数の重みの和。どちらも 1.0 で同じ強さにする）
_VARIANCE_WEIGHT = 1.0
_HOLE_WEIGHT = 1.0


# JSON-like comment
# {
#   "責務": { "_suit_unevenness": "1色の9列の高さ（枚数）から、列の高さのばらつきと穴の数の合計を求める" },
#   "処理": [
#     "高さの平均を求め、各列の高さと平均の差の二乗の平均（分散）を求める",
#     "最初に高さがある列から最後に高さがある列までの間で、高さが 0 の列の数を穴の数として数える",
#     "分散に _VARIANCE_WEIGHT、穴の数に _HOLE_WEIGHT を掛けて足す"
#   ],
#   "引数": { "heights": "1色の9列の高さ（長さ9の枚数の列）" },
#   "戻り値": { "unevenness": "その色の偏りの値（小さいほど揃っている）" },
#   "補足": ["高さが全て 0 の色は 0.0 を返す（分散も穴も無い）"]
# }
def _suit_unevenness(heights: list[int]) -> float:
    total = sum(heights)
    if total == 0:
        return 0.0
    mean = total / _SUIT_SIZE
    variance = sum((height - mean) ** 2 for height in heights) / _SUIT_SIZE
    # 最初と最後の高さのある列の間にある、高さ 0 の列が穴
    occupied = [index for index, height in enumerate(heights) if height > 0]
    first, last = occupied[0], occupied[-1]
    holes = sum(1 for index in range(first, last + 1) if heights[index] == 0)
    return _VARIANCE_WEIGHT * variance + _HOLE_WEIGHT * holes


# JSON-like comment
# {
#   "責務": { "_hand_unevenness": "手牌（34 種の枚数）全体の偏りを、数牌の3色の偏りの合計として求める" },
#   "処理": [
#     "萬・筒・索の各色について、牌の種類の枚数を9列の高さとして _suit_unevenness に渡す",
#     "字牌（27 以上）は順子・刻子の並びを作らないので数えない",
#     "3色の偏りを足した値を返す"
#   ],
#   "引数": { "hand": "自分の手牌の枚数（長さ34、牌の種類ごと）" },
#   "戻り値": { "unevenness": "手牌全体の偏りの値（小さいほど並びが揃っている）" },
#   "補足": ["純粋な関数で、副作用はない。同じ手牌には同じ値を返す"]
# }
def _hand_unevenness(hand: tuple) -> float:
    total = 0.0
    for suit in range(_SUIT_COUNT):
        start = suit * _SUIT_SIZE
        heights = [int(hand[start + index]) for index in range(_SUIT_SIZE)]
        total += _suit_unevenness(heights)
    return total


# JSON-like comment
# {
#   "責務": { "_smooth_gain": "打牌の種類を1枚切ったときに、手牌の偏りがどれだけ減るかを求める" },
#   "処理": [
#     "手牌の偏りを求める（現在の値）",
#     "打牌の種類の枚数が 1 以上なら、その種類を 1 枚減らした手牌の偏りを求める。0 枚なら変わらないとする",
#     "現在の偏りから切った後の偏りを引いた値（減少分）を返す。正なら偏りが減る"
#   ],
#   "引数": {
#     "hand": "自分の手牌の枚数（長さ34、牌の種類ごと）",
#     "kind": "打牌の牌の種類（0〜33）"
#   },
#   "戻り値": { "gain": "偏りの減少分（大きいほど、その牌を切ると並びが揃う。0 なら変わらない）" },
#   "補足": ["手牌は変更しない（減らした枚数は新しい列で計算する）"]
# }
def _smooth_gain(hand: tuple, kind: int) -> float:
    before = _hand_unevenness(hand)
    if hand[kind] <= 0:
        return 0.0
    after = list(hand)
    after[kind] -= 1
    return before - _hand_unevenness(tuple(after))


class SmoothComponent:
    name = "smooth"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、手牌の並びの偏りの減少に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、その牌を切った後に偏りが減る量（_smooth_gain）を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（smooth）" },
    #   "引数": { "view": "1家の視点の状態ビュー（自分の手牌だけを使う）" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書（合法な行動が空なら空の辞書）" },
    #   "補足": ["他家の手牌は使わない（ADR-0022）。偏りが減る打牌ほど点数が高い"]
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = _smooth_gain(view.own_hand, action["kind"])
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
