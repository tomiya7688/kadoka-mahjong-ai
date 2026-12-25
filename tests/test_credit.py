"""mahjong_app.credit（候補の平均順位から部品の成績を回帰で作る）のテスト。"""

import math
import random

import pytest

from mahjong_app.credit import _normalize_candidate, learn_credits


# JSON-like comment
# {
#   "責務": { "_synthetic": "部品 a, b, c の重みをもつ候補と、その平均順位を作る（seed 固定）" },
#   "処理": [
#     "候補名 c000 から c029 までの 30 個を、乱数（seed 固定）の重みで作る",
#     "平均順位は 10 - 2·a + 1·b + 0·c（正規化した重みで計算）にする"
#   ],
#   "戻り値": { "candidates": "候補名から部品の重み", "ranks": "候補名から平均順位" }
# }
def _synthetic():
    rng = random.Random(0)
    candidates = {}
    ranks = {}
    for index in range(30):
        name = f"c{index:03d}"
        weights = {part: rng.random() for part in ("a", "b", "c")}
        total = sum(weights.values())
        normalized = {part: value / total for part, value in weights.items()}
        candidates[name] = weights
        ranks[name] = (
            10 - 2 * normalized["a"] + 1 * normalized["b"] + 0 * normalized["c"]
        )
    return candidates, ranks


# JSON-like comment
# {
#   "責務": { "test_recovers_part_credits": "合成データで、a が最大、b が最小（符号が逆）、c が a と b の間で、絶対値が最小になることを確かめる" },
#   "処理": [
#     "平均順位は b が悪くする（+1）ので、b の成績は負になる",
#     "a の成績（+2 側）が最大、c（0 側）が中間、b が最小となることを確かめる",
#     "依頼文の「b が次」は符号を誤った表現だったため、順序は数式どおり a > c > b とする"
#   ]
# }
def test_recovers_part_credits():
    candidates, ranks = _synthetic()
    credits = learn_credits(candidates, ranks)
    assert set(credits) == {"a", "b", "c"}
    assert credits["a"] == max(credits.values())
    assert credits["b"] == min(credits.values())
    assert credits["b"] < credits["c"] < credits["a"]
    assert abs(credits["c"]) < min(abs(credits["a"]), abs(credits["b"]))


# JSON-like comment
# {
#   "責務": { "test_missing_part_is_zero_weight": "候補に無い部品は重み 0 として扱われ、結果に全部品が入ることを確かめる" },
#   "処理": ["部品 d を一部の候補にだけ入れ、結果に d が含まれて有限であることを確かめる"]
# }
def test_missing_part_is_zero_weight():
    candidates, ranks = _synthetic()
    candidates["c000"] = {"a": 1.0, "d": 1.0}
    credits = learn_credits(candidates, ranks)
    assert set(credits) == {"a", "b", "c", "d"}
    assert all(abs(value) < float("inf") for value in credits.values())


# JSON-like comment
# {
#   "責務": { "test_mismatched_names_raise": "候補名と平均順位の名前が一致しないなら ValueError になることを確かめる" },
#   "処理": ["平均順位の名前を 1 つ欠かす、余分に足すの両方を確かめる"]
# }
def test_mismatched_names_raise():
    candidates, ranks = _synthetic()
    missing = dict(ranks)
    del missing["c000"]
    with pytest.raises(ValueError, match="一致しません"):
        learn_credits(candidates, missing)
    extra = dict(ranks)
    extra["zzz"] = 1.0
    with pytest.raises(ValueError, match="一致しません"):
        learn_credits(candidates, extra)


# JSON-like comment
# {
#   "責務": { "test_empty_raises": "候補が空なら ValueError になることを確かめる" }
# }
def test_empty_raises():
    with pytest.raises(ValueError, match="空"):
        learn_credits({}, {})


# JSON-like comment
# {
#   "責務": { "test_ridge_must_be_positive": "ridge が 0 以下、または有限でないなら ValueError になることを確かめる" }
# }
def test_ridge_must_be_positive():
    candidates, ranks = _synthetic()
    for ridge in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            learn_credits(candidates, ranks, ridge=ridge)


# JSON-like comment
# {
#   "責務": { "test_zero_total_weight_raises": "重みの合計が 0 の候補があれば ValueError になることを確かめる" }
# }
def test_zero_total_weight_raises():
    candidates, ranks = _synthetic()
    candidates["c000"] = {"a": 0.0, "b": 0.0}
    with pytest.raises(ValueError, match="合計"):
        learn_credits(candidates, ranks)


# JSON-like comment
# {
#   "責務": { "test_overflowing_sum_is_normalized_by_scale": "各値は有限でも和が inf になる重みを、最大値でスケールを揃えて同じ比率に正規化することを確かめる" },
#   "処理": [
#     "{material: 1e308, safety: 1e308} は和が inf になるが、1:1 の比率なので {0.5, 0.5} になる",
#     "{a: 1.7e308, b: 0.85e308} は 2:1 の比率なので、{2/3, 1/3} になる"
#   ]
# }
def test_overflowing_sum_is_normalized_by_scale():
    equal = _normalize_candidate("x", {"material": 1e308, "safety": 1e308})
    assert equal == pytest.approx({"material": 0.5, "safety": 0.5})
    ratio = _normalize_candidate("y", {"a": 1.7e308, "b": 0.85e308})
    assert ratio == pytest.approx({"a": 2 / 3, "b": 1 / 3})
    assert all(math.isfinite(value) for value in ratio.values())


# JSON-like comment
# {
#   "責務": { "test_tiny_ridge_is_accepted": "ridge が 1e-13 のように小さくても、特異と誤判定せず有限の成績を返すことを確かめる" },
#   "処理": [
#     "a と b の重みを全候補で同じ値にし、列が共線の行列を作る",
#     "ridge=1e-13 で learn_credits を呼び、ValueError にならず全部品の成績が有限であることを確かめる"
#   ]
# }
def test_tiny_ridge_is_accepted():
    rng = random.Random(1)
    candidates = {}
    ranks = {}
    for index in range(10):
        name = f"c{index:03d}"
        same = rng.random()
        candidates[name] = {"a": same, "b": same, "c": rng.random()}
        ranks[name] = 1.0 + 3.0 * rng.random()
    credits = learn_credits(candidates, ranks, ridge=1e-13)
    assert set(credits) == {"a", "b", "c"}
    assert all(abs(value) < float("inf") for value in credits.values())


# JSON-like comment
# {
#   "責務": { "test_non_number_ridge_raises": "ridge が文字列・bool・None なら、TypeError ではなく ValueError になることを確かめる" },
#   "処理": ["ridge に \"1\"、True、None を渡し、いずれも ValueError になることを確かめる"]
# }
def test_non_number_ridge_raises():
    candidates, ranks = _synthetic()
    for ridge in ("1", True, None):
        with pytest.raises(ValueError):
            learn_credits(candidates, ranks, ridge=ridge)


# JSON-like comment
# {
#   "責務": { "test_non_number_weight_raises": "候補の重みが文字列・None・bool なら、TypeError ではなく ValueError になることを確かめる" },
#   "処理": ["重みに \"x\"、None、True を 1 つずつ入れ、いずれも ValueError になることを確かめる"]
# }
def test_non_number_weight_raises():
    candidates, ranks = _synthetic()
    for bad in ("x", None, True):
        broken = dict(candidates)
        broken["c000"] = {"a": bad, "b": 1.0}
        with pytest.raises(ValueError):
            learn_credits(broken, ranks)


# JSON-like comment
# {
#   "責務": { "test_non_number_rank_raises": "平均順位が文字列なら、TypeError ではなく ValueError になることを確かめる" }
# }
def test_non_number_rank_raises():
    candidates, ranks = _synthetic()
    ranks["c000"] = "1"
    with pytest.raises(ValueError):
        learn_credits(candidates, ranks)


# JSON-like comment
# {
#   "責務": { "test_huge_int_raises_value_error": "float に変換できない巨大な int（10**309）の重みや平均順位・ridge は、OverflowError ではなく ValueError になることを確かめる" },
#   "処理": [
#     "重みに 10**309 を入れると、learn_credits と _normalize_candidate の両方が ValueError を出すことを確かめる",
#     "平均順位に 10**309 を入れると ValueError になることを確かめる",
#     "ridge に 10**309 を渡すと ValueError になることを確かめる"
#   ]
# }
def test_huge_int_raises_value_error():
    candidates, ranks = _synthetic()
    with pytest.raises(ValueError):
        _normalize_candidate("x", {"a": 10**309, "b": 1})
    broken = dict(candidates)
    broken["c000"] = {"a": 10**309, "b": 1.0}
    with pytest.raises(ValueError):
        learn_credits(broken, ranks)
    huge_rank = dict(ranks)
    huge_rank["c000"] = 10**309
    with pytest.raises(ValueError):
        learn_credits(candidates, huge_rank)
    with pytest.raises(ValueError):
        learn_credits(candidates, ranks, ridge=10**309)


# JSON-like comment
# {
#   "責務": { "test_non_finite_values_raise_value_error": "重みや平均順位が inf・nan なら、ValueError になることを確かめる" },
#   "処理": [
#     "重みに inf と nan を 1 つずつ入れ、いずれも ValueError になることを確かめる",
#     "平均順位に inf と nan を 1 つずつ入れ、いずれも ValueError になることを確かめる"
#   ]
# }
def test_non_finite_values_raise_value_error():
    candidates, ranks = _synthetic()
    for bad in (float("inf"), float("nan")):
        broken = dict(candidates)
        broken["c000"] = {"a": bad, "b": 1.0}
        with pytest.raises(ValueError):
            learn_credits(broken, ranks)
        bad_rank = dict(ranks)
        bad_rank["c000"] = bad
        with pytest.raises(ValueError):
            learn_credits(candidates, bad_rank)


# JSON-like comment
# {
#   "責務": { "test_huge_int_weight_with_normal_values_is_rejected": "巨大な int の重みが他の正常な重みと混ざっても、OverflowError を出さずに ValueError になることを確かめる" },
#   "処理": ["重みが {a: 10**309, b: 5} の候補を _normalize_candidate に渡し、ValueError になることを確かめる"]
# }
def test_huge_int_weight_with_normal_values_is_rejected():
    with pytest.raises(ValueError, match="有限"):
        _normalize_candidate("x", {"a": 10**309, "b": 5})
