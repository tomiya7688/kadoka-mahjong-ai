"""遺伝的アルゴリズムによる世代交代のテスト。"""

import pytest

from mahjong.method_genetic import evolve_population


def _population() -> list[dict[str, float]]:
    # 個体ごとに値が違うので、どの親から来たかを追える
    return [{"a": 0.1 * i, "b": 1.0 - 0.1 * i, "c": 0.05 * i} for i in range(6)]


def test_population_size_is_kept():
    # 子の数は元の個体数と同じになる
    population = _population()
    scores = [float(i) for i in range(6)]
    children = evolve_population(population, scores, seed=1)
    assert len(children) == len(population)
    assert all(set(child) == {"a", "b", "c"} for child in children)


def test_same_seed_gives_same_result():
    # seed が同じなら、交叉と突然変異の結果も同じになる
    population = _population()
    scores = [0.3, 0.9, 0.1, 0.5, 0.7, 0.2]
    first = evolve_population(population, scores, seed=42, mutation_rate=0.5)
    second = evolve_population(population, scores, seed=42, mutation_rate=0.5)
    assert first == second


def test_only_top_half_parent_values_appear_without_mutation():
    # 突然変異がなければ、子の値は上位の半分の親の値だけから来る
    population = _population()
    scores = [0.3, 0.9, 0.1, 0.5, 0.7, 0.2]
    # 成績の上位3個体（インデックス 1, 4, 3）が親になる
    top = [population[i] for i in (1, 4, 3)]
    children = evolve_population(population, scores, seed=7, mutation_rate=0.0)
    for child in children:
        for name, value in child.items():
            allowed = {parent[name] for parent in top}
            assert value in allowed


def test_empty_population_returns_empty():
    # 空の集団からは子を作れないので、空のリストを返す
    assert evolve_population([], [], seed=0) == []


def test_length_mismatch_raises():
    # 集団と成績の長さが違えばエラーにする
    with pytest.raises(ValueError):
        evolve_population(_population(), [1.0, 2.0], seed=0)
