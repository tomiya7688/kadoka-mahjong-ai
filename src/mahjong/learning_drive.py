"""学習ループの最小の駆動（重みを1世代進める純関数）。"""

import math

from mahjong.learning import evolve
from mahjong.weighting import normalize_weights


# JSON-like comment
# {
#   "責務": { "step_generation": "部品ごとの成績から、重みを1世代だけ進める" },
#   "処理": [
#     "入力を検証する（空、名前の不一致、非有限値は ValueError）",
#     "成績を [0,1] に最小最大正規化し、現在の重みを正規化する",
#     "適応度 = 重みと成績の内積 - 0.5 * 現在の重みとの L1 距離 として evolve を呼ぶ",
#     "最良の重みを返す"
#   ],
#   "引数": {
#     "current": "現在の重み（部品名から重み）",
#     "scores": "部品名から成績（高いほど良い）",
#     "seed": "乱数の種"
#   },
#   "戻り値": { "weights": "正規化済み（合計1・有限）の新しい重み" },
#   "エラー": { "ValueError": "current か scores が空、部品名が一致しない、成績が有限でない" },
#   "補足": ["seed が同じなら結果は同じ", "L1 距離の項で、1世代の変化を穏やかにする"]
# }
def step_generation(
    current: dict[str, float], scores: dict[str, float], seed: int
) -> dict[str, float]:
    if not current:
        raise ValueError("重みが空です")
    if not scores:
        raise ValueError("成績が空です")
    if set(current) != set(scores):
        raise ValueError("重みと成績の部品名が一致しません")
    for name, value in scores.items():
        if not math.isfinite(value):
            raise ValueError(f"成績が有限ではありません: {name}")
    base = normalize_weights(current)
    names = sorted(base)
    low = min(scores.values())
    span = max(scores.values()) - low
    unit = {n: ((scores[n] - low) / span if span > 0 else 0.0) for n in names}

    def fitness(w: dict[str, float]) -> float:
        gain = sum(w[n] * unit[n] for n in names)
        move = sum(abs(w[n] - base[n]) for n in names)
        return gain - 0.5 * move

    best, _, _ = evolve(names, fitness, generations=10, population=8, seed=seed)
    return best
