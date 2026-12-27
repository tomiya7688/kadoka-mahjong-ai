"""トランプのカウンティング（場に出た札から残りの札の偏りを見る）の考え方に基づく評価の部品（CountComponent）。

麻雀では、見えている牌（自分の手牌、全家の捨て牌と副露、ドラ表示牌）を数え、まだ見えていない牌のうち自分の形を助ける種類の残り枚数を点数にする。
トランプのゲームは作らない。考え方だけを借りて、評価の部品の一つとして使う。
設計: docs/features/ai-method-count.md
EXTENDED_COMPONENTS に登録する。既定の COMPONENTS には入れない。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.shanten import ukeire as ukeire_kinds
from mahjong.state_view import StateView


# JSON-like comment
# {
#   "責務": { "_helpful_unseen": "打牌の候補を切った後の手で、形を助ける種類の、まだ見えていない牌の枚数の合計を求める" },
#   "処理": [
#     "手牌の該当種類の枚数を1枚減らし、捨てた後の13枚の手を作る（元の手牌は変えない）",
#     "その13枚の手の有効牌（形を助ける種類、shanten.ukeire）を求める",
#     "有効牌の種類ごとに、view.remaining（まだ見えていない枚数）を合計する"
#   ],
#   "引数": {
#     "view": "1家の視点の状態ビュー（自分の手牌と公開情報の残り枚数を使う）",
#     "kind": "捨てる牌の種類（0〜33）"
#   },
#   "戻り値": { "count": "捨てた後の、形を助ける種類のまだ見えていない牌の枚数の合計" },
#   "補足": ["副露の数は view.own_melds の長さを使う。相手の手牌は使わない"]
# }
def _helpful_unseen(view: StateView, kind: int) -> int:
    after = list(view.own_hand)
    after[kind] -= 1
    fixed = len(view.own_melds)
    total = 0
    for helpful in ukeire_kinds(after, fixed):
        total += view.remaining[helpful]
    return total


# JSON-like comment
# {
#   "責務": { "CountComponent": "カウンティングの部品。打牌は、捨てた後に形を助ける未見の牌の枚数の、候補の平均からの差を点数にし、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（count）" },
#   "処理": [
#     "打牌の候補ごとに、_helpful_unseen で未見の牌の枚数を求める",
#     "候補全体の平均を引き、基準をそろえた差を点数にする",
#     "ツモ和了とロン和了は、WIN_SCORE を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": [
#     "差は、同じ手の中で候補どうしを比べるための値。残り枚数が多い形を助ける牌を残す打牌ほど高くなる",
#     "打牌の候補が無ければ、点数の辞書は空になる"
#   ]
# }
class CountComponent:
    name = "count"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、見えていない牌のカウンティングに基づく点数を求める" },
    #   "処理": [
    #     "打牌の候補ごとに、捨てた後の形を助ける未見の牌の枚数を求める",
    #     "その枚数から、打牌の候補全体の平均を引いた値を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書（打牌の候補が無ければ和了などの分だけ）" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        # 打牌の候補ごとの枚数を、一度だけ求める（同じ候補を二度計算しない）
        counts: dict[int, int] = {}
        for action in view.legal:
            if action["type"] == "discard" and action["kind"] not in counts:
                counts[action["kind"]] = _helpful_unseen(view, action["kind"])
        # 候補が無ければ平均は使わない（0 除算を避ける）
        mean = sum(counts.values()) / len(counts) if counts else 0.0
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = float(counts[action["kind"]]) - mean
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
