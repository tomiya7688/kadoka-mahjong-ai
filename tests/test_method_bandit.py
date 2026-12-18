"""UCB1 による行動の選択のテスト。"""

import math

import pytest

from mahjong.method_bandit import ucb1_choose


def test_untried_action_is_preferred_in_sorted_order():
    # 試行回数0の行動が複数あるとき、並び順で最初のものを選ぶ
    stats = {"b": (0.0, 0), "a": (100.0, 5), "c": (0.0, 0)}
    assert ucb1_choose(stats, total=5) == "b"


def test_untried_action_wins_over_high_mean():
    # 平均報酬が高くても、未試行の行動を優先する
    stats = {"good": (10.0, 1), "new": (0.0, 0)}
    assert ucb1_choose(stats, total=1) == "new"


def test_higher_mean_is_chosen_when_counts_equal():
    # 試行回数が同じなら、平均報酬が高い行動を選ぶ（探索項は同じ）
    stats = {"x": (1.0, 4), "y": (3.0, 4), "z": (2.0, 4)}
    assert ucb1_choose(stats, total=12, c=0.0) == "y"


def test_exploration_term_can_override_mean():
    # 平均報酬は低いが試行回数が少ない行動を、探索項で選ぶ
    stats = {"often": (60.0, 100), "rare": (0.5, 2)}
    # often の平均は 0.6、rare の平均は 0.25。探索項が大きい係数で rare を選ぶ
    assert ucb1_choose(stats, total=102, c=1.41) == "rare"
    # 係数0では平均だけで決まるため often を選ぶ
    assert ucb1_choose(stats, total=102, c=0.0) == "often"


def test_tie_is_resolved_by_sorted_order():
    # 同点のときは識別子の並び順で最初のものを選ぶ（結果が決定的）
    stats = {"beta": (2.0, 4), "alpha": (2.0, 4)}
    assert ucb1_choose(stats, total=8, c=1.0) == "alpha"
    # 入力の順序を変えても結果は同じ
    stats_reversed = {"alpha": (2.0, 4), "beta": (2.0, 4)}
    assert ucb1_choose(stats_reversed, total=8, c=1.0) == "alpha"


def test_repeated_calls_are_deterministic():
    # 乱数を使わないため、同じ入力では何度呼んでも同じ結果になる
    stats = {"a": (1.0, 3), "b": (2.0, 5), "c": (0.5, 1)}
    results = {ucb1_choose(stats, total=9) for _ in range(20)}
    assert len(results) == 1


def test_total_one_gives_zero_exploration_term():
    # total が1のとき探索項は0になり、平均だけで選ぶ
    stats = {"a": (1.0, 1), "b": (3.0, 1)}
    assert ucb1_choose(stats, total=1, c=10.0) == "b"


def test_stats_is_not_modified():
    # 副作用がないことを確かめる
    stats = {"a": (1.0, 2), "b": (0.0, 0)}
    snapshot = dict(stats)
    ucb1_choose(stats, total=2)
    assert stats == snapshot


def test_empty_stats_raises_value_error():
    # 空の統計は ValueError
    with pytest.raises(ValueError):
        ucb1_choose({}, total=1)


@pytest.mark.parametrize("total", [0, -1])
def test_non_positive_total_raises_value_error(total):
    # total が0以下は ValueError
    with pytest.raises(ValueError):
        ucb1_choose({"a": (1.0, 1)}, total=total)


def test_negative_c_raises_value_error():
    # 係数が負は ValueError
    with pytest.raises(ValueError):
        ucb1_choose({"a": (1.0, 1)}, total=1, c=-0.1)


@pytest.mark.parametrize("reward", [math.nan, math.inf, -math.inf])
def test_non_finite_reward_raises_value_error(reward):
    # 報酬が有限でなければ ValueError
    with pytest.raises(ValueError):
        ucb1_choose({"a": (reward, 1)}, total=1)
