"""mahjong.learning のテスト。"""

import random

import pytest

from mahjong.learning import evolve, mutate, random_weights

NAMES = ["a", "b", "c"]


def _fit(w: dict[str, float]) -> float:
    return w["a"]


def test_random_weights_range() -> None:
    w = random_weights(NAMES, random.Random(1))
    assert list(w) == NAMES
    assert all(0 <= v <= 1 for v in w.values())


def test_mutate_keeps_names_and_range() -> None:
    src = {"a": 0.0, "b": 1.0, "c": 0.5}
    out = mutate(src, random.Random(2), 0.5)
    assert list(out) == NAMES
    assert all(0 <= v <= 1 for v in out.values())
    assert src == {"a": 0.0, "b": 1.0, "c": 0.5}


def test_evolve_improves_and_normalized() -> None:
    best, score, hist = evolve(NAMES, _fit, 30, 10, 0)
    assert sum(best.values()) == pytest.approx(1.0)
    assert score == best["a"] == hist[-1]
    assert len(hist) == 31
    assert all(x <= y for x, y in zip(hist, hist[1:]))
    assert hist[-1] >= hist[0]


def test_evolve_deterministic() -> None:
    assert evolve(NAMES, _fit, 5, 6, 7) == evolve(NAMES, _fit, 5, 6, 7)


def test_evolve_zero_generations() -> None:
    _, _, hist = evolve(NAMES, _fit, 0, 4, 1)
    assert len(hist) == 1


@pytest.mark.parametrize(
    "names,gen,pop", [([], 1, 4), (["a", "a"], 1, 4), (NAMES, 1, 1), (NAMES, -1, 4)]
)
def test_evolve_invalid(names: list[str], gen: int, pop: int) -> None:
    with pytest.raises(ValueError):
        evolve(names, _fit, gen, pop, 0)
