"""トランプの「組の作り方」（同じ数字の組を作る考え方）を使う評価の部品。

設計: docs/features/ai-method-pairs.md
トランプ（ポーカー）の「同じ数字の組（ペア・刻子）を作る」考え方から、打牌の後に手牌へ残る組が多い打牌を高く評価する。
入力は自分の視点（StateView）だけで、相手の手牌は使わない。
部品は components.py の Component と同じ形（name と scores）を満たす。未登録（COMPONENTS には入れない）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView


# JSON-like comment
# {
#   "責務": { "count_groups": "手牌の中で、同じ牌が2枚以上ある種類の数（組の数）を求める" },
#   "処理": [
#     "手牌の各種類の枚数を見て、枚数が2以上の種類を数える",
#     "同じ種類を3枚、4枚持っていても、組は1つと数える"
#   ],
#   "引数": { "own_hand": "自分の手牌の枚数（長さ34）" },
#   "戻り値": { "count": "組（2枚以上ある種類）の数" },
#   "補足": ["own_hand は変えない"]
# }
def count_groups(own_hand: tuple) -> int:
    count = 0
    for copies in own_hand:
        # 2枚以上ある種類だけを組として数える
        if copies >= 2:
            count += 1
    return count


# JSON-like comment
# {
#   "責務": { "groups_after_discard": "手牌から1枚捨てた後に残る組の数を求める" },
#   "処理": [
#     "捨てる種類だけ、1枚減らした後の枚数で判定する",
#     "各種類の枚数が2以上なら組として数える"
#   ],
#   "引数": {
#     "own_hand": "自分の手牌の枚数（長さ34）",
#     "kind": "捨てる牌の種類（0〜33）"
#   },
#   "戻り値": { "count": "捨てた後に残る組の数" },
#   "補足": ["own_hand は変えない（比較のための一時的な値だけを使う）"]
# }
def groups_after_discard(own_hand: tuple, kind: int) -> int:
    count = 0
    for index, copies in enumerate(own_hand):
        # 捨てる種類だけ、1枚減らした後の枚数で判定する
        remaining = copies - 1 if index == kind else copies
        if remaining >= 2:
            count += 1
    return count


# JSON-like comment
# {
#   "責務": { "TrumpComponent": "打牌の後に残る組の数が多い打牌を高く評価する部品。打牌は残る組の数を点数にし、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（trump_pair）" },
#   "処理": [
#     "打牌は、捨てた後に残る組の数を点数にする（組が多いほど大きい）",
#     "ツモ和了とロン和了は、大きな定数を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": [
#     "組を崩す打牌は、組の数が減るので低い点数になる",
#     "相手の手牌は使わない（StateView の自分の情報だけを使う）"
#   ]
# }
class TrumpComponent:
    name = "trump_pair"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、打牌の後に残る組の数に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、捨てた後に残る組の数を点数にする",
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
                # 捨てた後に手牌へ残る組の数を点数にする（多いほど高い）
                result[key] = float(groups_after_discard(view.own_hand, action["kind"]))
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
