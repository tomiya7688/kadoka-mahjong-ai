"""深さ1のミニマックスの評価の部品（MinimaxComponent）。

設計: docs/features/ai-method-search.md
打牌は、捨てた後に相手が和了できるかで点数を決める（和了できる相手がいれば低い点数）。
相手の手牌は見ない。見えている情報（StateView）だけで相手の和了を判定できない場合は、判定せず 0 を点数にする。
この部品は未登録（COMPONENTS への登録は別の作業で行う）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView


# JSON-like comment
# {
#   "責務": { "_opponent_wins_after_discard": "捨てた後に相手が和了できるかを、見えている情報だけで判定する" },
#   "処理": [
#     "相手の手牌は StateView に含まれないため、和了形の判定に必要な情報（相手の門前の牌）が無い",
#     "判定に必要な情報が無いので、判定しない（None を返す）",
#     "将来、相手の手牌を見えている情報から作る場合は、ここで ron_check（src/mahjong/ron.py）を使って判定する"
#   ],
#   "引数": {
#     "view": "1家の視点の状態ビュー",
#     "kind": "捨てる牌の種類（0〜33）"
#   },
#   "戻り値": { "wins": "相手が和了できると判定したら真、和了できないと判定したら偽、判定できなければ None" },
#   "補足": [
#     "見えている情報（捨て牌、副露、ドラ表示牌、残り枚数）だけでは、相手の手の形は分からない",
#     "そのため、現状では常に None を返す。None の打牌は点数 0 になる",
#     "相手の手牌を推測して判定しない（非公開情報の隔離、ADR-0022）"
#   ]
# }
def _opponent_wins_after_discard(view: StateView, kind: int) -> bool | None:
    # 相手の門前の牌は見えていないため、和了の判定はできない
    return None


class MinimaxComponent:
    name = "minimax"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、深さ1のミニマックスの点数を求める" },
    #   "処理": [
    #     "打牌は、捨てた後に相手が和了できると判定できたら -WIN_SCORE を点数にする",
    #     "打牌で相手が和了できると判定できない（判定に必要な情報が無い）なら 0 を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（minimax）" },
    #   "引数": { "view": "1家の視点の状態ビュー（相手の手牌は含まれない）" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" },
    #   "補足": ["判定できない打牌は 0 にする（推測で相手の手牌を作らない）"]
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                wins = _opponent_wins_after_discard(view, action["kind"])
                result[key] = -WIN_SCORE if wins else 0.0
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
