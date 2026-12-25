"""オセロの「角と辺の安定性」に基づく評価の部品（OthelloComponent）。

オセロで、角や辺の石は裏返されにくい（安定している）ことに当てはめる。
麻雀では、数牌の端（1・9）と字牌を「安定した牌」とみなし、その枚数に応じて打牌の評価を上げる。
入力は自分の視点（StateView）の手牌だけを使い、相手の手牌は使わない。
部品は components.py の Component と同じ形（name と scores）を満たす。レジストリには登録しない（登録は別の作業で行う）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 数牌の種類の数（萬・筒・索のそれぞれ9種類、計27種類）
_NUMBER_KIND_COUNT = 27
# 数牌の中で端（1・9）にあたる、牌の種類を9で割った余り
_TERMINAL_OFFSETS = (0, 8)
# 字牌の先頭の牌の種類（27〜33 が字牌）
_HONOR_START = 27


# JSON-like comment
# {
#   "責務": { "_is_stable_kind": "牌の種類が、オセロの角や辺にあたる安定した牌（数牌の端か字牌）かどうかを判定する" },
#   "処理": [
#     "字牌（27〜33）なら真を返す",
#     "数牌（0〜26）は、種類を9で割った余りが 0（1）か 8（9）なら端牌として真を返す",
#     "それ以外（中張牌の 2〜8）は偽を返す"
#   ],
#   "引数": { "kind": "牌の種類（0〜33）" },
#   "戻り値": { "stable": "安定した牌（端牌か字牌）なら真" },
#   "補足": ["純粋な関数で、副作用はない。手牌や捨て牌は使わない"]
# }
def _is_stable_kind(kind: int) -> bool:
    if kind >= _HONOR_START:
        return True
    return kind % 9 in _TERMINAL_OFFSETS


# JSON-like comment
# {
#   "責務": { "_stable_hand_count": "自分の手牌にある安定した牌（端牌と字牌）の枚数の合計を求める" },
#   "処理": [
#     "手牌の各種類について、_is_stable_kind が真なら、その種類の枚数を合計に足す",
#     "安定しない中張牌は数えない"
#   ],
#   "引数": { "hand": "自分の手牌の枚数（長さ34）" },
#   "戻り値": { "count": "安定した牌の枚数の合計" },
#   "補足": ["hand は変えない。合計だけを返す"]
# }
def _stable_hand_count(hand: tuple) -> int:
    count = 0
    for kind, copies in enumerate(hand):
        if copies > 0 and _is_stable_kind(kind):
            count += copies
    return count


class OthelloComponent:
    name = "othello_edge"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、角と辺の安定性に基づく点数を求める" },
    #   "処理": [
    #     "打牌が安定した牌（端牌か字牌）なら、手牌の安定した牌の枚数を点数にする（枚数が多いほど評価が上がる）",
    #     "打牌が中張牌なら 0 を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（othello_edge）" },
    #   "引数": { "view": "1家の視点の状態ビュー（手牌を使う）" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" },
    #   "補足": [
    #     "合法な打牌ごとに必ず値を入れる（同じ種類の打牌は同じ点数）",
    #     "安定した牌の打牌は、手牌に安定した牌が1枚以上あれば 1 以上の点数になる"
    #   ]
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        stable_count = _stable_hand_count(view.own_hand)
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                if _is_stable_kind(action["kind"]):
                    result[key] = float(stable_count)
                else:
                    result[key] = 0.0
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
