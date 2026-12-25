"""テトリスの「まとまりと隙間」の考え方を使う、手牌の評価の部品（TetrisComponent）。

手牌の中の「孤立した牌」（前後の数字にも同じ牌がない単独の数牌と、字牌）の枚数を数え、少ないほど良いとみなす。
打牌ごとに、その牌を捨てた後の孤立牌の枚数を数え、枚数の負の値を点数にする。
この部品は未登録（COMPONENTS への登録は別の作業で行う）。
"""

from mahjong.components import WIN_SCORE, action_key
from mahjong.state_view import StateView

# 種類の数（数牌 27 種類と字牌 7 種類）
_KIND_COUNT = 34
# 字牌の先頭の種類（0〜26 が数牌、27〜33 が字牌）
_HONOR_START = 27
# 1 色の数字の種類の数（1〜9）
_SUIT_SIZE = 9


# JSON-like comment
# {
#   "責務": { "isolated_count": "34 種類の枚数の列から、孤立した牌の枚数の合計を数える" },
#   "処理": [
#     "枚数が 0 の種類は数えない",
#     "字牌（27〜33）は、1 枚以上あれば孤立した牌として、その枚数を足す",
#     "数牌は、同じ色の前の数字と後の数字（端の外側は無し）の両方に 1 枚以上の牌が無ければ、孤立した牌として、その枚数を足す"
#   ],
#   "引数": { "counts": "34 種類の枚数の列（長さ 34）" },
#   "戻り値": { "isolated": "孤立した牌の枚数の合計（0 以上）" },
#   "補足": ["色をまたいで隣の種類を見ないように、数字の位置（kind % 9）で端を判定する"]
# }
def isolated_count(counts: list[int]) -> int:
    isolated = 0
    for kind in range(_KIND_COUNT):
        count = counts[kind]
        if count == 0:
            continue
        if kind >= _HONOR_START:
            # 字牌は前後の数字の概念が無いため、持っていれば孤立とみなす
            isolated += count
            continue
        position = kind % _SUIT_SIZE
        # 同じ色の前の数字（1 の左側は無し）と後の数字（9 の右側は無し）を見る
        has_left = position > 0 and counts[kind - 1] > 0
        has_right = position < _SUIT_SIZE - 1 and counts[kind + 1] > 0
        if not has_left and not has_right:
            isolated += count
    return isolated


class TetrisComponent:
    name = "tetris_compact"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、孤立牌の少なさに基づく点数を求める" },
    #   "処理": [
    #     "打牌は、その牌を捨てた後の孤立牌の枚数の負の値を点数にする（孤立牌が少ないほど高い）",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "フィールド": { "name": "部品の名前（tetris_compact）" },
    #   "引数": { "view": "1家の視点の状態ビュー（own_hand は門前の牌の枚数、長さ 34）" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" },
    #   "補足": ["捨てた後の枚数は own_hand の写しから、その種類を 1 枚減らして作る（0 枚の種類は減らさない）"]
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        counts = list(view.own_hand)
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                after_counts = list(counts)
                kind = action["kind"]
                if after_counts[kind] > 0:
                    after_counts[kind] -= 1
                result[key] = -float(isolated_count(after_counts))
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
