"""確定石（崩されない位置）の考え方に基づく評価の部品（StableComponent）。

オセロの確定石（もう裏返されない石）を、麻雀の「公開されて安全に残る牌」に当てはめる。
入力は自分の視点（StateView）だけで、相手の手牌は使わない（ADR-0022）。
部品は components.py の Component と同じ形（name と scores）を満たす。EXTENDED_COMPONENTS に登録する。既定の COMPONENTS には入れない。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView


# JSON-like comment
# {
#   "責務": { "_is_stable_kind": "牌の種類が、公開されていて同じ牌がもう出ていない（安全な）種類かどうかを判定する" },
#   "処理": [
#     "全家の捨て牌（view.discards）のいずれかに kind があれば、公開されていると判定する",
#     "view.remaining[kind] が 0 なら、同じ牌がもう出ていない（残りが無い）と判定する",
#     "公開されていて、残りが 0 の両方を満たすときだけ真を返す"
#   ],
#   "引数": {
#     "view": "1家の視点の状態ビュー",
#     "kind": "牌の種類（0〜33）"
#   },
#   "戻り値": { "stable": "安全な種類なら真" },
#   "補足": ["純粋な関数で、副作用はない。view.remaining は自分の手牌と公開情報から求めた残り枚数"]
# }
def _is_stable_kind(view: StateView, kind: int) -> bool:
    published = any(kind in discards for discards in view.discards)
    return published and view.remaining[kind] == 0


# JSON-like comment
# {
#   "責務": { "_stable_hand_count": "自分の手牌にある安全な牌の枚数（種類ごとの枚数の合計）を求める" },
#   "処理": [
#     "手牌の各種類について、_is_stable_kind が真なら、その種類の枚数を合計に足す",
#     "安全でない種類は数えない"
#   ],
#   "引数": {
#     "view": "1家の視点の状態ビュー",
#     "hand": "自分の手牌の枚数（長さ34）"
#   },
#   "戻り値": { "count": "安全な牌の枚数の合計" },
#   "補足": ["hand は変えない。打牌の前後の比較に使う"]
# }
def _stable_hand_count(view: StateView, hand: tuple) -> int:
    count = 0
    for kind, copies in enumerate(hand):
        if copies > 0 and _is_stable_kind(view, kind):
            count += copies
    return count


# JSON-like comment
# {
#   "責務": { "_stable_delta": "打牌の種類を切った後に、手牌の安全な牌の数がどれだけ減るかを求める" },
#   "処理": [
#     "切る前の手牌の安全な牌の数を求める",
#     "手牌から kind を 1 枚減らした後の安全な牌の数を求める",
#     "切る前から切った後を引いた値（減った枚数）を返す。安全な牌を切れば 1、そうでなければ 0"
#   ],
#   "引数": {
#     "view": "1家の視点の状態ビュー",
#     "kind": "打牌の牌の種類（0〜33）"
#   },
#   "戻り値": { "delta": "安全に残る牌の数の減少分（0 または 1）" },
#   "補足": ["own_hand は変えない（比較のための一時的な値だけを使う）"]
# }
def _stable_delta(view: StateView, kind: int) -> float:
    hand = list(view.own_hand)
    before = _stable_hand_count(view, tuple(hand))
    # 切る1枚を減らした手牌で、安全な牌の数を比べる（手牌は変えない）
    if hand[kind] > 0:
        hand[kind] -= 1
    after = _stable_hand_count(view, tuple(hand))
    return float(before - after)


class StableComponent:
    name = "stable"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、確定石（公開されて安全に残る牌）の考え方に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、切った後に安全に残る牌の数の減少分（_stable_delta）を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（stable）" },
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" },
    #   "補足": [
    #     "安全な種類は、全家の捨て牌に出ていて同じ牌がもう出ていない種類と定義する（簡単な定義）",
    #     "安全な牌を切る打牌ほど点数が高くなる。安全な牌が無い、または安全でない牌を切る打牌は 0"
    #   ]
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = _stable_delta(view, action["kind"])
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
