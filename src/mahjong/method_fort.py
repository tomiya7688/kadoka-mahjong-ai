"""玉の囲い（周りの守りの厚さ）の考え方に当たる評価の部品（FortComponent）。

将棋の「囲い」は、玉の周りを駒で固めて守りを厚くする考え方です。麻雀では、手牌の中で
隣の牌や同じ牌と支え合っている牌（孤立していない牌）を、守りの厚さとみなします。
孤立した牌を切ると守りは薄くならず、支え合っている牌を切ると守りが薄くなる、という評価です。
EXTENDED_COMPONENTS に登録する。既定の COMPONENTS には入れない。
将棋の手法は実装しない。考え方だけを麻雀の牌の並びに当てはめる。
設計: docs/features/ai-method-fort.md
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 数牌と字牌の境目（0〜26 が数牌、27 以上が字牌）。字牌は隣の牌を持たない
_NUMBER_KIND_LIMIT = 27
# 同じ数牌の種類（3 色ごとの 9 種）の大きさ
_SUIT_SIZE = 9


# JSON-like comment
# {
#   "責務": { "_fort_count": "手牌の中で孤立していない牌の枚数を数える（守りの厚さの量）" },
#   "処理": [
#     "手牌の各牌の種類について、枚数が 1 以上の種類だけを調べる",
#     "同じ種類が 2 枚以上ある（同じ牌がある）種類は、その枚数を全て孤立していないとして数える",
#     "同じ数牌の隣の種類（差が 1、同じ色の中）に枚数が 1 以上あれば、その種類の枚数を数える",
#     "どちらにも当たらない（孤立している）種類は数えない",
#     "字牌は隣の牌を持たないので、同じ牌が無ければ数えない"
#   ],
#   "引数": { "hand": "手牌の枚数（長さ34の列。添字は牌の種類、値は枚数）" },
#   "戻り値": { "count": "孤立していない牌の枚数の合計（0以上）" },
#   "補足": ["純粋な関数で、副作用はない。引数の手牌は変えない"]
# }
def _fort_count(hand) -> int:
    count = 0
    for kind in range(len(hand)):
        copies = hand[kind]
        if copies <= 0:
            continue
        # 同じ牌が手牌にあれば、支え合っている牌として数える
        if copies >= 2 or _has_neighbor(hand, kind):
            count += copies
    return count


# JSON-like comment
# {
#   "責務": { "_has_neighbor": "数牌の種類について、同じ色の隣（差が 1）に牌があるかを調べる" },
#   "処理": [
#     "字牌（27 以上）は、隣の牌を持たないので偽を返す",
#     "同じ色の中で、一つ小さい種類と一つ大きい種類のうち、範囲内にあり枚数が 1 以上のものがあれば真を返す"
#   ],
#   "引数": {
#     "hand": "手牌の枚数（長さ34の列）",
#     "kind": "調べる牌の種類（0〜33）"
#   },
#   "戻り値": { "found": "隣の牌があれば真、無ければ偽" },
#   "補足": ["同じ牌の有無は含めない（呼び出し側で判定する）"]
# }
def _has_neighbor(hand, kind: int) -> bool:
    if kind >= _NUMBER_KIND_LIMIT:
        return False
    position = kind % _SUIT_SIZE
    if position > 0 and hand[kind - 1] > 0:
        return True
    if position < _SUIT_SIZE - 1 and hand[kind + 1] > 0:
        return True
    return False


# JSON-like comment
# {
#   "責務": { "FortComponent": "玉の囲いの部品。打牌は、その牌を切った後の孤立していない牌の枚数の変化、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（fort）" },
#   "処理": [
#     "打牌は、捨てる前の手牌で孤立していない牌の枚数（守りの厚さ）を求める",
#     "打牌は、その牌を 1 枚減らした手牌で同じ数を求め、その差（捨てた後 − 捨てる前）を点数にする",
#     "和了（tsumo、ron）は WIN_SCORE を点数にする",
#     "それ以外（pass など）は 0 を点数にする"
#   ],
#   "補足": [
#     "孤立した牌を切ると差は 0、支え合っている牌を切ると差は負になるので、孤立した牌を切る打牌の点数が高くなる",
#     "オセロの囲いに当たる考え方。守りが厚く残る打牌ほど良い（点数は大きいほど良い）"
#   ]
# }
class FortComponent:
    name = "fort"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、玉の囲い（孤立していない牌の枚数の変化）に基づく点数を求める" },
    #   "処理": [
    #     "合法な行動が無ければ、空の辞書を返す",
    #     "捨てる前の孤立していない牌の枚数を一度だけ求める",
    #     "打牌は、その種類を 1 枚減らした手牌の孤立していない牌の枚数から、捨てる前の枚数を引いた値を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        if not view.legal:
            return result
        hand = list(view.own_hand)
        before = _fort_count(hand)
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                kind = action["kind"]
                # 捨てた後の手牌は、元の手牌を変えずに 1 枚減らした写しで求める
                after_hand = list(hand)
                if after_hand[kind] > 0:
                    after_hand[kind] -= 1
                result[key] = float(_fort_count(after_hand) - before)
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
