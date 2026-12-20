"""重みを進化的に探索する学習器（純関数のみ）。

リーグの結果から作った適応度を受け取り、部品の重みを探索する。
I/O・リーグ実行・ファイル保存は行わない。
"""

import random
from collections.abc import Callable

from mahjong.weighting import normalize_weights


# JSON-like comment
# {
#   "責務": { "random_weights": "部品名ごとに [0,1] の一様乱数の重みを作る" },
#   "処理": ["names の順に rng.random() を呼んで辞書にする"],
#   "引数": { "names": "部品名のリスト", "rng": "乱数生成器" },
#   "戻り値": { "weights": "部品名から重みへの辞書（正規化前）" },
#   "副作用": "rng の状態が進む"
# }
def random_weights(names: list[str], rng: random.Random) -> dict[str, float]:
    return {name: rng.random() for name in names}


# JSON-like comment
# {
#   "責務": { "mutate": "重みに正規分布の揺らぎを足した新しい辞書を作る" },
#   "処理": ["各重みに rng.gauss(0, scale) を足し、[0,1] に収める"],
#   "引数": { "weights": "元の重み", "rng": "乱数生成器", "scale": "揺らぎの標準偏差" },
#   "戻り値": { "weights": "同じ部品名の新しい辞書（正規化前）" },
#   "副作用": "rng の状態が進む（入力の辞書は変えない）"
# }
def mutate(
    weights: dict[str, float], rng: random.Random, scale: float = 0.1
) -> dict[str, float]:
    return {
        name: min(1.0, max(0.0, value + rng.gauss(0.0, scale)))
        for name, value in weights.items()
    }


# JSON-like comment
# {
#   "責務": { "_safe_normalize": "全部 0 の重みでも正規化できるようにする" },
#   "処理": ["合計が 0 なら全部を 1 にしてから normalize_weights を呼ぶ"],
#   "引数": { "weights": "正規化前の重み" },
#   "戻り値": { "weights": "正規化済みの重み" }
# }
def _safe_normalize(weights: dict[str, float]) -> dict[str, float]:
    if max(weights.values()) <= 0:
        weights = {name: 1.0 for name in weights}
    return normalize_weights(weights)


# JSON-like comment
# {
#   "責務": { "evolve": "エリート保存つきの進化的探索で、適応度が高い重みを探す" },
#   "処理": [
#     "入力を検証し、random.Random(seed) を 1 つ作る",
#     "初期集団を random_weights で作り、正規化して評価する",
#     "毎世代、上位の半分を残し、残りは残した個体の mutate で作る",
#     "各世代の最良の適応度を history に入れる"
#   ],
#   "引数": {
#     "names": "部品名のリスト",
#     "fitness": "正規化済みの重みを受け取り、大きいほど良い値を返す関数",
#     "generations": "世代数（0 以上）",
#     "population": "集団の大きさ（2 以上）",
#     "seed": "乱数の種"
#   },
#   "戻り値": { "result": "(最良の正規化済み重み, その適応度, 各世代の最良適応度（長さ generations+1）)" },
#   "エラー": { "ValueError": "names が空・重複、population < 2、generations < 0" },
#   "補足": ["seed が同じなら結果は同じ", "最良個体は必ず次世代に残る"]
# }
def evolve(
    names: list[str],
    fitness: Callable[[dict[str, float]], float],
    generations: int,
    population: int,
    seed: int,
) -> tuple[dict[str, float], float, list[float]]:
    if not names:
        raise ValueError("部品名が空です")
    if len(set(names)) != len(names):
        raise ValueError("部品名に重複があります")
    if population < 2:
        raise ValueError("集団の大きさは 2 以上にしてください")
    if generations < 0:
        raise ValueError("世代数は 0 以上にしてください")
    rng = random.Random(seed)
    # 個体は正規化済みの重みとし、適応度とともに持つ
    scored: list[tuple[float, dict[str, float]]] = []
    for _ in range(population):
        w = _safe_normalize(random_weights(names, rng))
        scored.append((fitness(w), w))
    scored.sort(key=lambda item: -item[0])
    history = [scored[0][0]]
    keep = max(1, population // 2)
    for _ in range(generations):
        survivors = scored[:keep]
        children = list(survivors)
        i = 0
        while len(children) < population:
            parent = survivors[i % keep][1]
            w = _safe_normalize(mutate(parent, rng))
            children.append((fitness(w), w))
            i += 1
        # 安定ソートなので、同点なら先頭の個体（エリート）が残る
        children.sort(key=lambda item: -item[0])
        scored = children
        history.append(scored[0][0])
    return scored[0][1], scored[0][0], history
