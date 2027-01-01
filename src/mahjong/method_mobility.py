"""可動性（動ける先の数）に基づく評価の部品（MobilityComponent）。

設計: docs/features/ai-method-mobility.md
チェスの「駒の働き（可動性＝動ける先の数）」の考え方を使う。手牌の中の「面子や搭子の候補になりうる組み合わせ」の数を、駒の動ける先の数に見立てる。
入力は自分の視点（StateView）だけで、相手の手牌は使わない。
部品は components.py の Component と同じ形（name と scores）を満たす。未登録（COMPONENTS には入れない）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 数牌の種類の数（萬子・筒子・索子の各 9 種）と、数牌の種類の総数（27 種）
_NUMBER_KIND_LIMIT = 27
_SUIT_SIZE = 9


# JSON-like comment
# {
#   "責務": { "count_mobility": "手牌の中で、面子や搭子の候補になりうる組み合わせの数（可動性）を求める" },
#   "処理": [
#     "同じ牌が2枚以上ある種類を1つずつ数える（対子の候補）",
#     "同じ数牌の種類で、隣り合う数字（差が1）の両方が1枚以上ある組を1つずつ数える（隣の搭子の候補）",
#     "字牌は隣の数牌と組まないので、隣の搭子の候補には数えない",
#     "二つの数を足して、可動性とする"
#   ],
#   "引数": { "own_hand": "自分の手牌の枚数（長さ34）" },
#   "戻り値": { "count": "対子の候補と隣の搭子の候補の数の合計" },
#   "補足": ["own_hand は変えない。同じ入力なら同じ値になる"]
# }
def count_mobility(own_hand: tuple) -> int:
    count = 0
    for kind, copies in enumerate(own_hand):
        # 同じ牌が2枚以上ある種類は、対子（面子の候補）として数える
        if copies >= 2:
            count += 1
        # 数牌で、同じ数牌の種類の隣（差が1）の両方が1枚以上ある組を数える
        is_number = kind < _NUMBER_KIND_LIMIT and kind % _SUIT_SIZE < _SUIT_SIZE - 1
        if is_number and copies >= 1 and own_hand[kind + 1] >= 1:
            count += 1
    return count


# JSON-like comment
# {
#   "責務": { "mobility_after_discard": "手牌から1枚捨てた後の可動性の数を求める" },
#   "処理": [
#     "捨てる種類だけ1枚減らした枚数で、count_mobility と同じ数え方をする",
#     "手牌の枚数の列は変えず、比較のための一時的な列を作って使う"
#   ],
#   "引数": {
#     "own_hand": "自分の手牌の枚数（長さ34）",
#     "kind": "捨てる牌の種類（0〜33）"
#   },
#   "戻り値": { "count": "捨てた後の可動性の数" },
#   "補足": ["own_hand は変えない"]
# }
def mobility_after_discard(own_hand: tuple, kind: int) -> int:
    after = list(own_hand)
    # 捨てる種類だけ、1枚減らした後の枚数で数える
    after[kind] -= 1
    return count_mobility(tuple(after))


# JSON-like comment
# {
#   "責務": { "MobilityComponent": "可動性を保つ打牌を評価する部品。打牌は可動性の増減、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（mobility）" },
#   "処理": [
#     "打牌は、捨てた後の可動性から捨てる前の可動性を引いた値を点数にする",
#     "ツモ和了とロン和了は、大きな定数を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": [
#     "搭子や対子を崩す打牌は負の点数になり、組み合わせに関係ない打牌は 0 になる",
#     "相手の手牌は使わない（StateView の自分の情報だけを使う）"
#   ]
# }
class MobilityComponent:
    name = "mobility"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、可動性の増減に基づく点数を求める" },
    #   "処理": [
    #     "合法な行動が無ければ、空の辞書を返す",
    #     "捨てる前の可動性は、行動によらず一度だけ求める",
    #     "打牌は、捨てた後の可動性から捨てる前の可動性を引いた値を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書（合法な行動が無ければ空の辞書）" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        if not view.legal:
            return result
        # 捨てる前の可動性は、行動によらず一度だけ求める
        before = count_mobility(view.own_hand)
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                after = mobility_after_discard(view.own_hand, action["kind"])
                result[key] = float(after - before)
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
