"""mahjong_app.credit（候補の平均順位から部品の成績を回帰で作る）のテスト。"""

import random

import pytest

from mahjong_app.credit import learn_credits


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
