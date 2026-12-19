"""降りの安全度（現物）に基づく評価の部品（SafetyComponent）。

麻雀の「現物」の考え方を使う。リーチ者が既に捨てた牌は、そのリーチ者への放銃の心配がないので、降りるときに安全とみなす。
EXTENDED_COMPONENTS に登録する。既定の COMPONENTS には入れない。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 座席の数（自分以外の席を調べるため）
_SEAT_COUNT = 4
# 安全（リーチ者の現物）の点数と、危険（現物でない）の点数
_SAFE_SCORE = 1.0
_UNSAFE_SCORE = 0.0


# JSON-like comment
# {
#   "責務": { "_riichi_seats": "自分以外の席のうち、立直している席の番号の列を求める" },
#   "処理": [
#     "0〜3の席のうち、自分の席（view.seat）以外で、view.riichi が真の席を集める",
#     "自分の立直は対象外（降りの判断は他家のリーチに対して行うため）"
#   ],
#   "引数": { "view": "1家の視点の状態ビュー" },
#   "戻り値": { "seats": "立直している他家の席の番号の列（いなければ空の列）" }
# }
def _riichi_seats(view: StateView) -> list[int]:
    return [
        seat for seat in range(_SEAT_COUNT) if seat != view.seat and view.riichi[seat]
    ]


# JSON-like comment
# {
#   "責務": { "_safety_score": "打牌の種類が、立直している他家の現物かどうかを点数にする" },
#   "処理": [
#     "立直している他家がいなければ、判断材料がないので 0 を返す",
#     "立直している他家のいずれか 1 人の捨て牌に kind が含まれれば 1 を返す",
#     "どの立直者の捨て牌にも含まれなければ 0 を返す"
#   ],
#   "引数": {
#     "view": "1家の視点の状態ビュー",
#     "kind": "打牌の牌の種類（0〜33）"
#   },
#   "戻り値": { "score": "現物なら 1.0、現物でない、またはリーチ者がいなければ 0.0" },
#   "補足": ["純粋な関数で、副作用はない"]
# }
def _safety_score(view: StateView, kind: int) -> float:
    riichi_seats = _riichi_seats(view)
    if not riichi_seats:
        return _UNSAFE_SCORE
    for seat in riichi_seats:
        if kind in view.discards[seat]:
            return _SAFE_SCORE
    return _UNSAFE_SCORE


class SafetyComponent:
    name = "safety"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、降りの安全度（リーチ者の現物）に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、立直している他家の捨て牌に含まれる種類（現物）なら 1、そうでなければ 0 を点数にする",
    #     "立直している他家がいなければ、全ての打牌を 0 にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（safety）" },
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" },
    #   "補足": ["自分の立直は対象外。立直している他家が複数いる場合は、いずれか 1 人の捨て牌に含まれれば現物とする"]
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = _safety_score(view, action["kind"])
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
