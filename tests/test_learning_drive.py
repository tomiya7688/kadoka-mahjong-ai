"""mahjong.learning_drive のテスト。"""

import math

import pytest

from mahjong.learning_drive import step_generation

CUR = {"a": 0.5, "b": 0.3, "c": 0.2}
SC = {"a": 1.0, "b": 3.0, "c": 2.0}


def test_same_seed_same_result():
    assert step_generation(CUR, SC, 1) == step_generation(CUR, SC, 1)


def test_empty_inputs_raise():
    with pytest.raises(ValueError):
        step_generation(CUR, {}, 1)
    with pytest.raises(ValueError):
        step_generation({}, SC, 1)


def test_mismatched_names_raise():
    with pytest.raises(ValueError):
        step_generation(CUR, {"a": 1.0}, 1)


def test_nonfinite_score_raises():
    with pytest.raises(ValueError):
        step_generation(CUR, {"a": 1.0, "b": math.nan, "c": 2.0}, 1)


def test_output_finite_and_normalized():
    out = step_generation(CUR, SC, 7)
    assert set(out) == set(CUR)
    assert all(math.isfinite(v) and v >= 0 for v in out.values())
    assert math.isclose(sum(out.values()), 1.0, rel_tol=1e-9)


def test_equal_scores_ok():
    out = step_generation(CUR, {"a": 1.0, "b": 1.0, "c": 1.0}, 3)
    assert math.isclose(sum(out.values()), 1.0, rel_tol=1e-9)
