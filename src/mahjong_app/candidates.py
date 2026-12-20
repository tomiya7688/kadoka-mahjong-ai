"""学習の候補重みセットを作る純関数を置く。

世代と件数、部品名から、候補の AI 名と乱数で作った重みの組を並べる。
ファイルや台帳は読まず、副作用は rng の状態が進むことだけ。
"""

import random

from mahjong.learning import random_weights
from mahjong_app.candidate_names import candidate_name


# JSON-like comment
# {
#   "責務": { "make_candidates": "学習の世代の候補重みセットを count 件作る" },
#   "処理": [
#     "generation が負、count が 1 未満、names が空なら ValueError を出す",
#     "i を 0 から count-1 まで順に回す",
#     "candidate_name(generation, i) と random_weights(names, rng) の組を作る",
#     "名前の形式の検査は candidate_name に任せ、ここでは再実装しない"
#   ],
#   "引数": {
#     "generation": "学習の世代（0 以上の整数）",
#     "count": "作る候補の件数（1 以上）",
#     "names": "部品名のリスト（空でないこと）",
#     "rng": "乱数生成器（random.Random）"
#   },
#   "戻り値": {
#     "candidates": "(候補の AI 名, 部品名から重みへの辞書（正規化前）) のリスト、長さ count"
#   },
#   "エラー": {
#     "ValueError": "generation が負、count が 1 未満、names が空。generation の型違反は candidate_name が出す"
#   },
#   "副作用": "rng の状態が進む（random_weights を count 回呼ぶため）"
# }
def make_candidates(
    generation: int,
    count: int,
    names: list[str],
    rng: random.Random,
) -> list[tuple[str, dict[str, float]]]:
    # 引数の範囲を先に確かめ、乱数を消費する前に失敗させる。
    if generation < 0:
        raise ValueError("generation は 0 以上である必要があります")
    if count < 1:
        raise ValueError("count は 1 以上である必要があります")
    if not names:
        raise ValueError("部品名が空です")
    candidates: list[tuple[str, dict[str, float]]] = []
    for i in range(count):
        # 名前の作成と検査は candidate_name に任せる。
        name = candidate_name(generation, i)
        candidates.append((name, random_weights(names, rng)))
    return candidates
