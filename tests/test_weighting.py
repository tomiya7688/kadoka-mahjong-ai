"""部品の重み付けの純関数（重みの正規化と、部品ごとの点数の重み付き合計）のテスト。

設計: docs/features/ai-weighting.md
"""

import copy
import math

import pytest

from mahjong.weighting import normalize_weights, weighted_scores


def test_normalize_weights_sums_to_one():
    # 正規化後の合計が 1 になり、比率は元の重みと同じになる
    result = normalize_weights({"shanten": 2.0, "ukeire": 1.0, "position": 1.0})
    assert sum(result.values()) == pytest.approx(1.0)
    assert result == pytest.approx({"shanten": 0.5, "ukeire": 0.25, "position": 0.25})


def test_normalize_weights_handles_overflowing_sum():
    # 有限な重みの合計がオーバーフローしても、各値は 0.5 に近く、合計は 1 に近い
    result = normalize_weights({"a": 1e308, "b": 1e308})
    assert result["a"] == pytest.approx(0.5)
    assert result["b"] == pytest.approx(0.5)
    assert sum(result.values()) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "weights",
    [
        {},
        {"shanten": -1.0, "ukeire": 2.0},
        {"shanten": 0.0, "ukeire": 0.0},
        {"shanten": math.nan},
        {"shanten": math.inf},
        {"shanten": -math.inf, "ukeire": 1.0},
    ],
)
def test_normalize_weights_rejects_invalid_input(weights):
    # 空、負、合計が 0、有限でない値は ValueError にする
    with pytest.raises(ValueError):
        normalize_weights(weights)


def test_normalize_weights_does_not_mutate_input():
    # 入力の辞書は変えず、新しい辞書を返す
    original = {"shanten": 2.0, "ukeire": 2.0}
    snapshot = copy.deepcopy(original)
    result = normalize_weights(original)
    assert original == snapshot
    assert result is not original


def test_weighted_scores_sums_weighted_part_scores():
    # 部品ごとの点数に重みを掛けて、行動ごとに足し合わせる
    scores = {
        "shanten": {"discard:1": -2.0, "discard:2": -1.0},
        "position": {"discard:1": -3.0, "discard:2": -4.0},
    }
    result = weighted_scores(scores, {"shanten": 1.0, "position": 0.5})
    assert result == pytest.approx({"discard:1": -3.5, "discard:2": -3.0})


def test_weighted_scores_ignores_parts_not_in_weights():
    # 重みに無い部品は無視する
    scores = {
        "shanten": {"discard:1": -2.0},
        "ukeire": {"discard:1": 100.0},
    }
    result = weighted_scores(scores, {"shanten": 1.0})
    assert result == pytest.approx({"discard:1": -2.0})


def test_weighted_scores_excludes_zero_weight_parts():
    # 重みが 0 の部品は計算に入れない（その部品にしか無い行動も結果に入らない）
    scores = {
        "shanten": {"discard:1": -2.0},
        "ukeire": {"discard:1": 100.0, "discard:9": 50.0},
    }
    result = weighted_scores(scores, {"shanten": 1.0, "ukeire": 0.0})
    assert result == pytest.approx({"discard:1": -2.0})
    assert "discard:9" not in result


def test_weighted_scores_treats_missing_actions_as_zero():
    # 部品ごとに行動の集合が違っても、どれか一つの部品にあれば結果に入り、欠けた分は 0 扱いになる
    scores = {
        "shanten": {"discard:1": -2.0},
        "position": {"discard:9": -5.0},
    }
    result = weighted_scores(scores, {"shanten": 1.0, "position": 2.0})
    assert result == pytest.approx({"discard:1": -2.0, "discard:9": -10.0})


def test_weighted_scores_rejects_negative_weight():
    # 負の重みは ValueError にする
    with pytest.raises(ValueError):
        weighted_scores({"shanten": {"discard:1": 1.0}}, {"shanten": -0.1})


@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_weighted_scores_rejects_non_finite_weight(bad):
    # 有限でない重みは ValueError にする
    with pytest.raises(ValueError):
        weighted_scores({"shanten": {"discard:1": 1.0}}, {"shanten": bad})


def test_weighted_scores_does_not_mutate_inputs():
    # 入力の辞書（部品の点数と重み）は変更しない
    scores = {"shanten": {"discard:1": -2.0}, "position": {"discard:1": -3.0}}
    weights = {"shanten": 1.0, "position": 0.5}
    scores_before = copy.deepcopy(scores)
    weights_before = copy.deepcopy(weights)
    weighted_scores(scores, weights)
    assert scores == scores_before
    assert weights == weights_before
