"""役の形（面子・対子・搭子の塊）の伸びに基づく評価の部品（ConnectComponent）。

五目並べの「連の数」の考え方を使う。自分の連（塊）を伸ばし、形を完成に近づける打牌を高く評価する。
相手の手牌は見ず、自分の門前の手牌だけを使う（ADR-0022）。
EXTENDED_COMPONENTS に登録する。既定の COMPONENTS には入れない。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 同じ数牌の種類の中で、順子を作れる最後の位置（7 の位置は index 6 まで、9 の位置は index 8）
_SEQUENCE_LAST_POS = 6
# 隣の牌（1つ違い）との搭子を作れる最後の位置（8 の位置は index 7 まで）
_ADJACENT_LAST_POS = 7
# 字牌の先頭の種類番号（字牌は連を作らない）
_HONOR_START = 27


# JSON-like comment
# {
#   "責務": { "_max_blocks": "手牌の枚数の並びから、面子・対子・搭子の塊の最大数を求める" },
#   "処理": [
#     "先頭の牌（枚数が 1 以上の最も小さい種類）を基準に、捨てる・刻子・対子・順子・隣の搭子・間の搭子のどれかに使う",
#     "各分岐で、使った牌の枚数を減らして再帰し、塊の数を 1 増やす（捨てる分岐は増やさない）",
#     "同じ枚数の並びの結果は辞書に覚えて、再計算を避ける",
#     "字牌は順子と搭子に使わない"
#   ],
#   "引数": { "counts": "牌の種類ごとの枚数の列（長さ34のタプル）" },
#   "戻り値": { "blocks": "塊（面子・対子・搭子）の最大数" },
#   "補足": ["塊の重なりを許すので、対子と搭子の数は手の形の伸びを測る目安になる（純粋な関数で、副作用はない）"]
# }
def _max_blocks(counts: tuple) -> int:
    memo: dict[tuple, int] = {}

    def rec(state: tuple) -> int:
        if state in memo:
            return memo[state]
        # 先頭の牌（枚数が 1 以上の最も小さい種類）を探す
        first = next((i for i, n in enumerate(state) if n > 0), -1)
        if first < 0:
            return 0
        best = 0
        # 先頭の牌を塊に使わず捨てる分岐
        best = max(best, rec(_take(state, [first])))
        # 刻子（同じ牌 3 枚）
        if state[first] >= 3:
            best = max(best, 1 + rec(_take(state, [first, first, first])))
        # 対子（同じ牌 2 枚）
        if state[first] >= 2:
            best = max(best, 1 + rec(_take(state, [first, first])))
        if first < _HONOR_START:
            pos = first % 9
            # 順子（同じ数牌の連続した 3 種類）
            if (
                pos <= _SEQUENCE_LAST_POS
                and state[first + 1] > 0
                and state[first + 2] > 0
            ):
                best = max(best, 1 + rec(_take(state, [first, first + 1, first + 2])))
            # 隣の搭子（連続した 2 種類）
            if pos <= _ADJACENT_LAST_POS and state[first + 1] > 0:
                best = max(best, 1 + rec(_take(state, [first, first + 1])))
            # 間の搭子（1つ空けた 2 種類）
            if pos <= _SEQUENCE_LAST_POS and state[first + 2] > 0:
                best = max(best, 1 + rec(_take(state, [first, first + 2])))
        memo[state] = best
        return best

    def _take(state: tuple, kinds: list[int]) -> tuple:
        # 指定した種類の牌を 1 枚ずつ取り除いた新しい並びを返す（元の並びは変えない）
        new = list(state)
        for kind in kinds:
            new[kind] -= 1
        return tuple(new)

    return rec(tuple(counts))


# JSON-like comment
# {
#   "責務": { "_blocks_after_discard": "手牌から1枚切った後の塊の数の増減を求める" },
#   "処理": [
#     "手牌の枚数の列の打牌の種類を 1 枚減らした並びを作る（0 未満にはしない）",
#     "切った後の塊の最大数から、切る前の塊の最大数を引く"
#   ],
#   "引数": {
#     "hand": "自分の門前の手牌の枚数の列（長さ34）",
#     "kind": "切る牌の種類（0〜33）"
#   },
#   "戻り値": { "delta": "切った後の塊の数から切る前の塊の数を引いた値（増えるほど大きい）" },
#   "補足": ["純粋な関数で、副作用はない"]
# }
def _blocks_after_discard(hand: tuple, kind: int) -> int:
    after = list(hand)
    after[kind] = max(0, after[kind] - 1)
    return _max_blocks(tuple(after)) - _max_blocks(tuple(hand))


class ConnectComponent:
    name = "connect"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、塊（面子・対子・搭子）の伸びに基づく点数を求める" },
    #   "処理": [
    #     "打牌は、その牌を切った後の塊の数の増減を点数にする（増えるほど大きい）",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（connect）" },
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" },
    #   "補足": ["同じ入力なら同じ結果になる。候補が無ければ空の辞書を返す"]
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        hand = tuple(view.own_hand)
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = float(_blocks_after_discard(hand, action["kind"]))
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
