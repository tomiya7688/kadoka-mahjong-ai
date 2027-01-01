"""遺伝的アルゴリズムによる重みの世代交代（学習の部品）。

重みの辞書の集団と、各個体の成績を受け取り、上位の半分を親にして次の世代を作る。
選択は成績の順、交叉は一様交叉、突然変異は小さな乱数の加算で行う。乱数は seed から作る生成器だけを使い、同じ seed なら同じ結果になる。I/O は行わない。
"""

import random

# 突然変異で足す乱数の範囲（±この値）
MUTATION_STEP = 0.1


# JSON-like comment
# {
#   "責務": { "evolve_population": "成績の上位の半分を親にし、一様交叉と突然変異で個体数を保ったまま次の世代の重みを作る" },
#   "処理": [
#     "集団が空なら空のリストを返す。成績と集団の長さが違う、または個体の部品名が揃わない場合は ValueError にする",
#     "成績の大きい順（同点は元の並び順）に並べ、上位の半分（1 以上）を親にする",
#     "個体数と同じ数だけ子を作る。毎回、親から2つを乱数で選ぶ",
#     "子の各部品名について、2つの親のどちらかの値を乱数で選ぶ（一様交叉）",
#     "各部品の値を確率 mutation_rate で選び、±MUTATION_STEP の一様乱数を足す（突然変異）"
#   ],
#   "引数": {
#     "population": "重みの辞書のリスト（部品名から重みへの辞書）",
#     "scores": "population と同じ長さの成績のリスト（大きいほど良い）",
#     "seed": "乱数の種",
#     "mutation_rate": "各部品に突然変異を入れる確率（0 以上 1 以下）"
#   },
#   "戻り値": { "population": "元と同じ個体数の、新しい重みの辞書のリスト" },
#   "副作用": "入力の辞書やリストは変えない。乱数は内部の random.Random(seed) だけを使う",
#   "エラー": {
#     "ValueError": "scores の長さが違う、部品名が揃っていない、mutation_rate が 0 から 1 の範囲外の場合"
#   },
#   "補足": [
#     "子の部品名は親と同じで、上位の親の値（突然変異を除く）だけが子に現れる",
#     "正規化や値の範囲の制限は行わない（呼び出し側で行う）",
#     "エリート保存は行わない（必要なら呼び出し側で上位の個体を残す）"
#   ]
# }
def evolve_population(
    population: list[dict[str, float]],
    scores: list[float],
    seed: int,
    mutation_rate: float = 0.1,
) -> list[dict[str, float]]:
    # 集団と成績の長さが違うと、どの個体の成績か分からなくなる
    if len(population) != len(scores):
        raise ValueError("population と scores の長さが違います")
    if not 0.0 <= mutation_rate <= 1.0:
        raise ValueError("mutation_rate は 0 以上 1 以下にしてください")
    # 空の集団は、次の世代も空になる
    if not population:
        return []
    # 部品名は全個体で揃っている必要がある（子の部品名を一つに決めるため）
    keys = set(population[0])
    if any(set(individual) != keys for individual in population):
        raise ValueError("個体の部品名が揃っていません")
    rng = random.Random(seed)
    # 成績の大きい順に並べる（sorted は安定なので、同点は元の並び順のまま）
    order = sorted(range(len(population)), key=lambda i: -scores[i])
    parents = [population[i] for i in order[: max(1, len(population) // 2)]]
    children: list[dict[str, float]] = []
    for _ in range(len(population)):
        # 親を2つ選び、部品ごとに、どちらかの値を一様に選ぶ
        first = rng.choice(parents)
        second = rng.choice(parents)
        child: dict[str, float] = {}
        for name in population[0]:
            value = first[name] if rng.random() < 0.5 else second[name]
            # 確率 mutation_rate で小さな乱数を足す
            if rng.random() < mutation_rate:
                value += rng.uniform(-MUTATION_STEP, MUTATION_STEP)
            child[name] = value
        children.append(child)
    return children
