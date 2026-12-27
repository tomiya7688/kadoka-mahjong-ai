"""チェスの「駒の価値と働き」を応用した、手牌の価値の評価の部品。

トランプやUNOの「札の強さ」ではなく、チェスの駒の価値（ポーンは弱く、クイーンは強い）に倣う。
中張（4〜6）は働きが大きいので高く、端は中間、字牌は低い価値とする。
打牌ごとに、その牌を捨てた後の手牌の価値の合計を点数にする。
入力は自分の視点（StateView）だけで、相手の手牌は使わない。
部品は components.py の Component と同じ形（name と scores）を満たす。未登録（COMPONENTS には入れない）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 中張（4〜6）の駒の価値（働きが大きいので高い）
_VALUE_MIDDLE = 3.0
# 2・3・7・8 の駒の価値（中張に近い値）
_VALUE_NEAR_MIDDLE = 2.5
# 端（1・9）の駒の価値（中間の値）
_VALUE_END = 2.0
# 字牌の駒の価値（働きが小さいので低い）
_VALUE_HONOR = 1.0
# 数牌の数字（1〜9）ごとの駒の価値。添字は数字から1を引いた値
_NUMBER_VALUE = (
    _VALUE_END,
    _VALUE_NEAR_MIDDLE,
    _VALUE_NEAR_MIDDLE,
    _VALUE_MIDDLE,
    _VALUE_MIDDLE,
    _VALUE_MIDDLE,
    _VALUE_NEAR_MIDDLE,
    _VALUE_NEAR_MIDDLE,
    _VALUE_END,
)


# JSON-like comment
# {
#   "責務": { "CHESS_VALUE": "牌の種類（0〜33）ごとの駒の価値の表（チェスの駒の価値に当たる）" },
#   "処理": [
#     "数牌（0〜26）は、kind % 9 の位置を _NUMBER_VALUE で引く（数字 1〜9 に対応）",
#     "字牌（27〜33）は _VALUE_HONOR とする"
#   ],
#   "フィールド": { "CHESS_VALUE": "長さ34のタプル。添字は牌の種類、値は駒の価値（大きいほど働きが大きい）" },
#   "補足": ["値の並びは 中張（4〜6）が 3.0、2・3・7・8 が 2.5、端（1・9）が 2.0、字牌が 1.0"]
# }
CHESS_VALUE: tuple[float, ...] = tuple(
    _VALUE_HONOR if kind >= 27 else _NUMBER_VALUE[kind % 9] for kind in range(34)
)


# JSON-like comment
# {
#   "責務": { "hand_value": "手牌の全ての牌の駒の価値の合計を求める" },
#   "処理": [
#     "各種類の枚数に、その種類の駒の価値を掛けて合計する",
#     "手牌の枚数が0なら 0 を返す"
#   ],
#   "引数": { "own_hand": "自分の手牌の枚数（長さ34）" },
#   "戻り値": { "value": "手牌の駒の価値の合計" },
#   "補足": ["own_hand は変えない"]
# }
def hand_value(own_hand: tuple) -> float:
    total = 0.0
    for kind, copies in enumerate(own_hand):
        total += copies * CHESS_VALUE[kind]
    return total


# JSON-like comment
# {
#   "責務": { "value_after_discard": "手牌から1枚捨てた後の、手牌の駒の価値の合計を求める" },
#   "処理": [
#     "捨てる前の手牌の価値の合計から、捨てる牌の駒の価値を引く",
#     "捨てる牌の枚数が1枚未満の場合は、そのまま捨てる前の合計を返す（不正な打牌への保護）"
#   ],
#   "引数": {
#     "own_hand": "自分の手牌の枚数（長さ34）",
#     "kind": "捨てる牌の種類（0〜33）"
#   },
#   "戻り値": { "value": "捨てた後の手牌の駒の価値の合計" },
#   "補足": ["own_hand は変えない（比較のための一時的な値だけを使う）"]
# }
def value_after_discard(own_hand: tuple, kind: int) -> float:
    total = hand_value(own_hand)
    if own_hand[kind] < 1:
        return total
    return total - CHESS_VALUE[kind]


# JSON-like comment
# {
#   "責務": { "ChessComponent": "駒の価値に基づく手牌の評価の部品。打牌は捨てた後の手牌の価値の合計、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（chess_value）" },
#   "処理": [
#     "打牌は、捨てた後の手牌の駒の価値の合計を点数にする（価値の合計が高いほど評価が高い）",
#     "ツモ和了とロン和了は、大きな定数を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": [
#     "中張を捨てると合計が下がり低い点数になり、字牌を捨てると合計が上がり高い点数になる",
#     "相手の手牌は使わない（StateView の自分の情報だけを使う）"
#   ]
# }
class ChessComponent:
    name = "chess_value"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、捨てた後の手牌の駒の価値に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、捨てた後の手牌の駒の価値の合計を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = value_after_discard(view.own_hand, action["kind"])
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
