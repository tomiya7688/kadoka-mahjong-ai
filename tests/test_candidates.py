import random

import pytest

from mahjong_app.candidate_names import candidate_name
from mahjong_app.candidates import make_candidates

NAMES = ["shanten", "safety", "value"]


# JSON-like comment
# {
#   "責務": { "test_count_and_order": "件数が count と一致し、番号が 0 から順に付くことを確かめる" },
#   "引数": {},
#   "処理": ["count=3 で作り、件数と各名前の並びを確かめる"],
#   "戻り値": {}
# }
def test_count_and_order():
    result = make_candidates(1, 3, NAMES, random.Random(0))
    assert len(result) == 3
    assert [name for name, _ in result] == [
        "gen001-c000",
        "gen001-c001",
        "gen001-c002",
    ]


# JSON-like comment
# {
#   "責務": { "test_name_matches_candidate_name": "各名前が candidate_name の結果と一致することを確かめる" },
#   "引数": {},
#   "処理": ["世代を変えて作り、各要素の名前を candidate_name と比べる"],
#   "戻り値": {}
# }
@pytest.mark.parametrize("generation", [0, 2, 12])
def test_name_matches_candidate_name(generation):
    result = make_candidates(generation, 4, NAMES, random.Random(1))
    for i, (name, _) in enumerate(result):
        assert name == candidate_name(generation, i)


# JSON-like comment
# {
#   "責務": { "test_weight_keys_match_names": "各候補の重みのキーが names と一致することを確かめる" },
#   "引数": {},
#   "処理": ["作った各候補の重みのキー集合を names の集合と比べる"],
#   "戻り値": {}
# }
def test_weight_keys_match_names():
    result = make_candidates(0, 5, NAMES, random.Random(2))
    for _, weights in result:
        assert set(weights) == set(NAMES)
        assert all(0.0 <= value <= 1.0 for value in weights.values())


# JSON-like comment
# {
#   "責務": { "test_same_seed_same_result": "同じ seed なら同じ結果になることを確かめる" },
#   "引数": {},
#   "処理": ["同じ seed の rng で 2 回作り、結果を比べる"],
#   "戻り値": {}
# }
def test_same_seed_same_result():
    first = make_candidates(3, 4, NAMES, random.Random(42))
    second = make_candidates(3, 4, NAMES, random.Random(42))
    assert first == second


# JSON-like comment
# {
#   "責務": { "test_invalid_args_raise": "不正な引数を ValueError で拒否することを確かめる" },
#   "引数": {},
#   "処理": ["count が 0、generation が負、names が空の場合を与える"],
#   "戻り値": {}
# }
@pytest.mark.parametrize(
    ("generation", "count", "names"),
    [
        (0, 0, NAMES),
        (0, -1, NAMES),
        (-1, 2, NAMES),
        (0, 2, []),
    ],
)
def test_invalid_args_raise(generation, count, names):
    with pytest.raises(ValueError):
        make_candidates(generation, count, names, random.Random(0))
