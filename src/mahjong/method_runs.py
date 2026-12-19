"""五目並べの「連なりの長さ」に基づく、手牌の評価の部品。

設計: 連なりは、同じ色（萬子・筒子・索子）の数牌の種類のうち、差が1または2（隔て含む）でつながった並び。
連なりが長いほど重みが大きい。字牌は連なりに入れない。
この部品は未登録（COMPONENTS への登録は別の作業で行う）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 数牌の色ごとの先頭の種類（萬子 0、筒子 9、索子 18）
_SUIT_STARTS = (0, 9, 18)
# 同じ色の中で、連なりとしてつなぐ種類の差の上限（差が1は隣、差が2は隔て）
_MAX_LINK_GAP = 2


# JSON-like comment
# {
#   "責務": { "_chain_weight": "連なりに含まれる種類の数から、その連なりの重みを求める" },
#   "処理": [
#     "重みは L * (L - 1) / 2 とする（L は連なりの種類の数）",
#     "長さ 0 と 1 の連なりは重み 0（一つだけでは連なりにならない）",
#     "長いほど重みが急に大きくなる"
#   ],
#   "引数": { "length": "連なりに含まれる種類の数（0以上）" },
#   "戻り値": { "weight": "連なりの重み（0.0 以上）" }
# }
def _chain_weight(length: int) -> float:
    return float(length * (length - 1) // 2)


# JSON-like comment
# {
#   "責務": { "run_score": "34種類の枚数から、数牌の連なりの評価を求める（大きいほど連なりが多く長い）" },
#   "処理": [
#     "萬子・筒子・索子のそれぞれについて、枚数が1以上の種類を小さい順に並べる",
#     "隣り合う種類の差が2以下なら同じ連なりとし、差が3以上なら新しい連なりにする",
#     "各連なりの重み（_chain_weight）を合計する",
#     "字牌（27以上）は数えない"
#   ],
#   "引数": { "counts": "34種類の牌の枚数の列（種類は 0〜33、枚数は0以上）" },
#   "戻り値": { "score": "数牌の連なりの評価（0.0 以上）" },
#   "補足": ["枚数が2枚以上でも種類は1つとして数える（同じ牌の重複では連なりは変わらない）"]
# }
def run_score(counts: list[int]) -> float:
    total = 0.0
    for suit_start in _SUIT_STARTS:
        # 現在の連なりに含まれる種類の数と、直前に見た種類
        length = 0
        previous = None
        for kind in range(suit_start, suit_start + 9):
            if counts[kind] <= 0:
                continue
            if previous is not None and kind - previous <= _MAX_LINK_GAP:
                length += 1
            else:
                total += _chain_weight(length)
                length = 1
            previous = kind
        total += _chain_weight(length)
    return total


class RunsComponent:
    name = "runs"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、連なりの評価に基づく点数を求める" },
    #   "処理": [
    #     "手牌の連なりの評価（run_score）を、捨てる前に一度求める",
    #     "打牌は、その牌を1枚減らした後の連なりの評価から、捨てる前の評価を引いた差を点数にする（連なりを壊すと負になる）",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（runs）" },
    #   "引数": { "view": "1家の視点の状態ビュー（own_hand の枚数を使う）" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        hand = [int(count) for count in view.own_hand]
        before = run_score(hand)
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                after = list(hand)
                kind = action["kind"]
                if after[kind] > 0:
                    after[kind] -= 1
                result[key] = run_score(after) - before
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
