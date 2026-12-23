"""学習の採用判定（decide_adoption）のテスト。

改善で adopt、悪化・同値で reject、min_gain の境界、不正入力の ValueError を確かめる。
"""

import pytest

from mahjong_app.adoption import ADOPT, REJECT, decide_adoption


def test_improvement_is_adopted():
    # 平均順位が 2.5 から 2.0 へ良くなった（改善量 0.5）
    assert decide_adoption(2.5, 2.0) == ADOPT


def test_worsening_is_rejected():
    # 平均順位が 2.0 から 2.5 へ悪くなった
    assert decide_adoption(2.0, 2.5) == REJECT


def test_equal_rank_is_rejected_even_with_zero_min_gain():
    # 同値は改善していないので、min_gain が 0 でも reject
    assert decide_adoption(2.25, 2.25) == REJECT
    assert decide_adoption(2.25, 2.25, min_gain=0.0) == REJECT


def test_min_gain_boundary_is_inclusive():
    # 改善量がちょうど min_gain（0.25）の時は adopt
    assert decide_adoption(2.5, 2.25, min_gain=0.25) == ADOPT


def test_improvement_below_min_gain_is_rejected():
    # 改善量 0.2 は min_gain 0.25 に届かないので reject
    assert decide_adoption(2.5, 2.3, min_gain=0.25) == REJECT


def test_integer_inputs_are_accepted():
    assert decide_adoption(3, 2) == ADOPT
    assert decide_adoption(2, 3) == REJECT


@pytest.mark.parametrize(
    "before, after",
    [
        (True, 2.0),
        (2.0, False),
        ("2.0", 2.0),
        (None, 2.0),
        (float("nan"), 2.0),
        (2.0, float("inf")),
        (float("-inf"), 2.0),
    ],
)
def test_invalid_rank_raises_value_error(before, after):
    with pytest.raises(ValueError):
        decide_adoption(before, after)


@pytest.mark.parametrize("min_gain", [-0.1, True, "0.1", float("nan"), float("inf")])
def test_invalid_min_gain_raises_value_error(min_gain):
    with pytest.raises(ValueError):
        decide_adoption(2.5, 2.0, min_gain=min_gain)
