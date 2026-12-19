"""テトリスの「穴と高さ」の考え方を使う、手牌の評価の部品（GapsComponent）。

数牌の各色（萬子・筒子・索子）の 9 種類の枚数の並びを「列」とみなし、穴と孤立牌の数で手の形を評価する。
穴が多いほど、孤立牌が多いほど点数が下がる。字牌は列に含めないため、穴・孤立の対象外。
この部品は未登録（COMPONENTS への登録は別の作業で行う）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 数牌の色の数（萬子・筒子・索子）と、1色の種類の数（1〜9）
_SUIT_COUNT = 3
_SUIT_SIZE = 9
# 穴 1 つの減点（テトリスの穴に当たる。両隣に牌があるのに自分が 0 枚の種類）
GAP_PENALTY = 1.0
# 孤立牌 1 つの減点（前後の種類が両方 0 で、自分が 1 枚以上ある種類）
ISOLATED_PENALTY = 0.5


# JSON-like comment
# {
#   "責務": { "_suit_rows": "34 種類の枚数の列から、数牌の各色の 9 種類の枚数の列を取り出す" },
#   "処理": [
#     "萬子（0〜8）、筒子（9〜17）、索子（18〜26）の順に、各色の 9 種類を切り出す",
#     "字牌（27〜33）は含めない"
#   ],
#   "引数": { "counts": "34 種類の枚数の列" },
#   "戻り値": { "rows": "色ごとの 9 種類の枚数の列（長さ 3 の列）" },
#   "補足": ["色をまたいで隣の種類を見ないように、色ごとに分けて扱う"]
# }
def _suit_rows(counts: list[int]) -> list[list[int]]:
    return [
        list(counts[suit * _SUIT_SIZE : (suit + 1) * _SUIT_SIZE])
        for suit in range(_SUIT_COUNT)
    ]


# JSON-like comment
# {
#   "責務": { "_count_gaps_and_isolated": "1 色の 9 種類の枚数の列から、穴の数と孤立牌の数を数える" },
#   "処理": [
#     "穴: 端を除く各種類について、自分が 0 枚で、両隣の種類がどちらも 1 枚以上なら 1 つ数える",
#     "孤立牌: 自分が 1 枚以上で、前後の種類がどちらも 0 枚なら 1 つ数える",
#     "列の外（端の外側）は 0 枚として扱う。よって端の種類は、片側だけ 0 でも孤立牌になりうる",
#     "端の種類は穴の対象外（片側にしか隣が無いため）"
#   ],
#   "引数": { "row": "1 色の 9 種類の枚数の列" },
#   "戻り値": { "gaps": "穴の数", "isolated": "孤立牌の数" }
# }
def _count_gaps_and_isolated(row: list[int]) -> tuple[int, int]:
    gaps = 0
    isolated = 0
    last = _SUIT_SIZE - 1
    for index in range(_SUIT_SIZE):
        left = row[index - 1] if index > 0 else 0
        right = row[index + 1] if index < last else 0
        if row[index] == 0:
            # 穴は端を除く（両隣が存在する）種類だけ数える
            if 0 < index < last and left > 0 and right > 0:
                gaps += 1
        elif left == 0 and right == 0:
            isolated += 1
    return gaps, isolated


# JSON-like comment
# {
#   "責務": { "board_score": "手牌の枚数から、穴と孤立牌に基づく形の点数を求める（大きいほど良い）" },
#   "処理": [
#     "数牌の各色について、穴の数と孤立牌の数を数える",
#     "全色の穴の数に GAP_PENALTY、孤立牌の数に ISOLATED_PENALTY を掛けて合計する",
#     "合計の負の値を点数にする（穴と孤立が多いほど低い）"
#   ],
#   "引数": { "counts": "34 種類の枚数の列（字牌は穴・孤立の対象外）" },
#   "戻り値": { "score": "形の点数（穴も孤立もなければ 0.0、減点は負の値）" },
#   "補足": ["純粋な関数で、副作用はない"]
# }
def board_score(counts: list[int]) -> float:
    total_gaps = 0
    total_isolated = 0
    for row in _suit_rows(counts):
        gaps, isolated = _count_gaps_and_isolated(row)
        total_gaps += gaps
        total_isolated += isolated
    return -(GAP_PENALTY * total_gaps + ISOLATED_PENALTY * total_isolated)


class GapsComponent:
    name = "gaps"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、穴と孤立牌に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、捨てた後の形の点数から捨てる前の形の点数を引いた差を点数にする（穴や孤立を増やす打牌は下がる）",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（gaps）" },
    #   "引数": { "view": "1家の視点の状態ビュー（own_hand は門前の牌の枚数、長さ 34）" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" },
    #   "補足": ["捨てた後の枚数は own_hand の写しから、その種類を 1 枚減らして作る（0 枚の種類は減らさない）"]
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        counts = list(view.own_hand)
        before = board_score(counts)
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                kind = action["kind"]
                after_counts = list(counts)
                if after_counts[kind] > 0:
                    after_counts[kind] -= 1
                result[key] = board_score(after_counts) - before
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
