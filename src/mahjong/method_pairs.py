"""対子（同じ牌が2枚以上ある種類の数）を残す評価の部品。

設計: docs/features/ai-method-pairs.md
トランプやUNOの「同じ札をそろえる」考え方から、対子を残す打牌を高く評価する。
入力は自分の視点（StateView）だけで、相手の手牌は使わない。
部品は components.py の Component と同じ形（name と scores）を満たす。未登録（COMPONENTS には入れない）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView


# JSON-like comment
# {
#   "責務": { "count_pairs": "手牌の中で、2枚以上ある牌の種類の数（対子の数）を求める" },
#   "処理": [
#     "手牌の各種類の枚数を見て、枚数が2以上の種類を数える",
#     "同じ種類を3枚、4枚持っていても、対子は1つと数える"
#   ],
#   "引数": { "own_hand": "自分の手牌の枚数（長さ34）" },
#   "戻り値": { "count": "対子（2枚以上ある種類）の数" },
#   "補足": ["own_hand は変えない"]
# }
def count_pairs(own_hand: tuple) -> int:
    count = 0
    for copies in own_hand:
        # 2枚以上ある種類だけを対子として数える
        if copies >= 2:
            count += 1
    return count


# JSON-like comment
# {
#   "責務": { "pairs_after_discard": "手牌から1枚捨てた後の対子の数を求める" },
#   "処理": [
#     "捨てる種類だけ、1枚減らした後の枚数で判定する",
#     "各種類の枚数が2以上なら対子として数える"
#   ],
#   "引数": {
#     "own_hand": "自分の手牌の枚数（長さ34）",
#     "kind": "捨てる牌の種類（0〜33）"
#   },
#   "戻り値": { "count": "捨てた後の対子の数" },
#   "補足": ["own_hand は変えない（比較のための一時的な値だけを使う）"]
# }
def pairs_after_discard(own_hand: tuple, kind: int) -> int:
    count = 0
    for index, copies in enumerate(own_hand):
        # 捨てる種類だけ、1枚減らした後の枚数で判定する
        remaining = copies - 1 if index == kind else copies
        if remaining >= 2:
            count += 1
    return count


# JSON-like comment
# {
#   "責務": { "PairsComponent": "対子を残す打牌を評価する部品。打牌は対子の増減、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（pairs）" },
#   "処理": [
#     "打牌は、捨てた後の対子の数から捨てる前の対子の数を引いた値を点数にする",
#     "ツモ和了とロン和了は、大きな定数を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": [
#     "対子を崩す打牌は負の点数になり、対子に影響しない打牌は 0 になる",
#     "相手の手牌は使わない（StateView の自分の情報だけを使う）"
#   ]
# }
class PairsComponent:
    name = "pairs"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、対子の増減に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、捨てた後の対子の数から捨てる前の対子の数を引いた値を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        # 捨てる前の対子の数は、行動によらず一度だけ求める
        before = count_pairs(view.own_hand)
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                after = pairs_after_discard(view.own_hand, action["kind"])
                result[key] = float(after - before)
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
