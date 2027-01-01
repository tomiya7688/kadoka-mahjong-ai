"""五目並べの「連なりを作る」考え方に基づく、打牌の評価の部品（GomokuComponent）。

設計: 連なりは、同じ色（萬子・筒子・索子）の数牌で、種類の差が1（隣り合う数字）でつながった並び。
打牌ごとに、その牌を捨てた後の手牌で連なりの強さを求め、連なりが長いほど高く評価する。
字牌は連なりに入れない。この部品は未登録（COMPONENTS への登録は別の作業で行う）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 数牌の色ごとの先頭の種類（萬子 0、筒子 9、索子 18）
_SUIT_STARTS = (0, 9, 18)
# 同じ色の中で、連なりとしてつなぐ種類の差の上限（差が1は隣り合う数字だけ）
_MAX_LINK_GAP = 1


# JSON-like comment
# {
#   "責務": { "_line_weight": "連なりの長さから、その連なりの強さを求める（五目並べのように長いほど急に強くする）" },
#   "処理": [
#     "強さは L * L とする（L は連なりに含まれる種類の数）",
#     "長さ 0 の連なりは強さ 0 とする"
#   ],
#   "引数": { "length": "連なりに含まれる種類の数（0以上）" },
#   "戻り値": { "weight": "連なりの強さ（0.0 以上）" }
# }
def _line_weight(length: int) -> float:
    return float(length * length)


# JSON-like comment
# {
#   "責務": { "line_score": "34種類の枚数から、数牌の連なりの強さの合計を求める（大きいほど長い連なりが多い）" },
#   "処理": [
#     "萬子・筒子・索子のそれぞれについて、枚数が1以上の種類を小さい順に見る",
#     "隣り合う種類の差が1なら同じ連なりとし、差が2以上なら新しい連なりにする",
#     "各連なりの強さ（_line_weight）を合計する",
#     "字牌（27以上）は数えない"
#   ],
#   "引数": { "counts": "34種類の牌の枚数の列（種類は 0〜33、枚数は0以上）" },
#   "戻り値": { "score": "数牌の連なりの強さの合計（0.0 以上）" },
#   "補足": ["枚数が2枚以上でも種類は1つとして数える（同じ牌の重複では連なりは変わらない）"]
# }
def line_score(counts: list[int]) -> float:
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
                total += _line_weight(length)
                length = 1
            previous = kind
        total += _line_weight(length)
    return total


class GomokuComponent:
    name = "gomoku_line"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、打牌の後の連なりの強さに基づく点数を求める" },
    #   "処理": [
    #     "打牌は、その牌を1枚減らした後の手牌の連なりの強さ（line_score）を点数にする（連なりを崩すと低くなる）",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（gomoku_line）" },
    #   "引数": { "view": "1家の視点の状態ビュー（own_hand の枚数を使う）" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        hand = [int(count) for count in view.own_hand]
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                after = list(hand)
                kind = action["kind"]
                if after[kind] > 0:
                    after[kind] -= 1
                result[key] = line_score(after)
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
