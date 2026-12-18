"""手牌の種類数（多様さ）の評価の部品。

設計: docs/features/ai-method-diversity.md
打牌の点数は、捨てた後の手牌に残る異なる牌の種類の数にする（多様なほど大きい）。
部品は components.py の Component と同じ形（name と scores）を満たす。未登録（COMPONENTS には入れない）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView


# JSON-like comment
# {
#   "責務": { "distinct_kinds_after_discard": "手牌から1枚捨てた後に残る、異なる牌の種類の数を求める" },
#   "処理": [
#     "手牌の各種類の枚数を見て、枚数が1以上の種類を数える",
#     "捨てる種類は、枚数が1枚減った後の枚数で判定する（残りが0になれば数えない）",
#     "同じ種類を複数持っていても、種類は1と数える"
#   ],
#   "引数": {
#     "own_hand": "自分の手牌の枚数（長さ34）",
#     "kind": "捨てる牌の種類（0〜33）"
#   },
#   "戻り値": { "count": "捨てた後に残る異なる牌の種類の数" },
#   "補足": ["own_hand は変えない（比較のための一時的な値だけを使う）"]
# }
def distinct_kinds_after_discard(own_hand: tuple, kind: int) -> int:
    count = 0
    for index, copies in enumerate(own_hand):
        # 捨てる種類だけ、1枚減らした後の枚数で判定する
        remaining = copies - 1 if index == kind else copies
        if remaining > 0:
            count += 1
    return count


# JSON-like comment
# {
#   "責務": { "DiversityComponent": "手牌の種類数の部品。打牌は捨てた後に残る異なる牌の種類の数、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（diversity）" },
#   "処理": [
#     "打牌は、捨てた後の手牌に残る異なる牌の種類の数を点数にする",
#     "ツモ和了とロン和了は、WIN_SCORE を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": ["多様な手牌ほど点数が大きい。点数は大きいほど良い（他の部品と同じ向き）"]
# }
class DiversityComponent:
    name = "diversity"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、手牌の種類数に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、distinct_kinds_after_discard の値を点数にする",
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
                result[key] = float(distinct_kinds_after_discard(view.own_hand, action["kind"]))
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
