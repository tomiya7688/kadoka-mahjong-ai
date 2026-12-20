import pytest

from mahjong_app.candidate_names import candidate_name


# JSON-like comment
# {
#   "責務": { "test_normal_format": "正常な値で gen{世代:03d}-c{番号:03d} の形式になることを確かめる" },
#   "引数": {},
#   "処理": ["代表的な値を与え、期待する文字列と比べる"],
#   "戻り値": {}
# }
def test_normal_format():
    assert candidate_name(2, 7) == "gen002-c007"
    assert candidate_name(12, 345) == "gen012-c345"


# JSON-like comment
# {
#   "責務": { "test_zero_is_padded": "0 は 000 として埋められ、桁の省略にならないことを確かめる" },
#   "引数": {},
#   "処理": ["両方 0 の場合と片方だけ 0 の場合を比べる"],
#   "戻り値": {}
# }
def test_zero_is_padded():
    assert candidate_name(0, 0) == "gen000-c000"
    assert candidate_name(0, 5) == "gen000-c005"
    assert candidate_name(9, 0) == "gen009-c000"


# JSON-like comment
# {
#   "責務": { "test_negative_raises": "負数を ValueError で拒否することを確かめる" },
#   "引数": {},
#   "処理": ["generation と index のそれぞれに負数を与える"],
#   "戻り値": {}
# }
@pytest.mark.parametrize(("generation", "index"), [(-1, 0), (0, -1), (-3, -3)])
def test_negative_raises(generation, index):
    with pytest.raises(ValueError):
        candidate_name(generation, index)


# JSON-like comment
# {
#   "責務": { "test_bool_raises": "bool（True・False）を整数として扱わず ValueError にすることを確かめる" },
#   "引数": {},
#   "処理": ["generation と index のそれぞれに bool を与える"],
#   "戻り値": {}
# }
@pytest.mark.parametrize(("generation", "index"), [(True, 0), (0, False), (True, True)])
def test_bool_raises(generation, index):
    with pytest.raises(ValueError):
        candidate_name(generation, index)


# JSON-like comment
# {
#   "責務": { "test_non_int_raises": "文字列や浮動小数点数を ValueError で拒否することを確かめる" },
#   "引数": {},
#   "処理": ["generation と index のそれぞれに文字列と float を与える"],
#   "戻り値": {}
# }
@pytest.mark.parametrize(("generation", "index"), [("2", 7), (2, "7"), (1.0, 0), (0, 1.5)])
def test_non_int_raises(generation, index):
    with pytest.raises(ValueError):
        candidate_name(generation, index)
