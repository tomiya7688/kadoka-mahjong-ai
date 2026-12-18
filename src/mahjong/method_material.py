"""駒価値（牌の種類ごとの価値）に基づく評価の部品。

設計: docs/features/ai-method-material.md
打牌は捨てる牌の駒価値の負の値を点数にする。駒価値が低い牌ほど捨てやすい。
この部品は未登録（COMPONENTS への登録は別の作業で行う）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.dora import dora_of
from mahjong.state_view import StateView

# 駒価値の値（役牌・ドラは2、幺九牌は1、中張牌は0）
_VALUE_YAKUHAI_OR_DORA = 2.0
_VALUE_YAOCHU = 1.0
_VALUE_CHUNCHAN = 0.0

# 幺九牌の牌の種類（一萬・九萬・一筒・九筒・一索・九索と東南西北）
_YAOCHU_KINDS = frozenset({0, 8, 9, 17, 18, 26, 27, 28, 29, 30})
# 三元牌（白・發・中）の牌の種類
_SANGEN_KINDS = (31, 32, 33)


# JSON-like comment
# {
#   "責務": { "piece_value": "牌の種類と視点から、その牌の駒価値を求める" },
#   "処理": [
#     "役牌（白・發・中、自風、場風）またはドラなら 2 を返す",
#     "幺九牌（1・9の数牌、東南西北）なら 1 を返す",
#     "それ以外（中張牌）は 0 を返す",
#     "判定は上から順に行い、重なる場合は高い方の値（2）を使う（加算しない）"
#   ],
#   "引数": {
#     "kind": "牌の種類（0〜33）",
#     "view": "1家の視点の状態ビュー（自風・場風・ドラ表示牌を使う）"
#   },
#   "戻り値": { "value": "駒価値（2.0、1.0、0.0 のいずれか）" },
#   "補足": ["ドラは表示牌の次の牌の種類（dora_of）で判定する"]
# }
def piece_value(kind: int, view: StateView) -> float:
    # 役牌は三元牌と、自風・場風の字牌
    yakuhai = set(_SANGEN_KINDS) | {27 + view.seat_wind, 27 + view.round_wind}
    # ドラは、公開されているドラ表示牌の次の牌
    dora = {dora_of(indicator) for indicator in view.dora_indicators}
    if kind in yakuhai or kind in dora:
        return _VALUE_YAKUHAI_OR_DORA
    if kind in _YAOCHU_KINDS:
        return _VALUE_YAOCHU
    return _VALUE_CHUNCHAN


class MaterialComponent:
    name = "material"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、駒価値に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、その牌の種類の駒価値の負の値を点数にする（同じ種類は同じ点数）",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（material）" },
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = -piece_value(action["kind"], view)
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
