"""和了形の判定と牌の名前変換のテスト。"""

import pytest

from mahjong.agari import is_agari
from mahjong.tiles import KIND_COUNT, kind_name, kind_of_name


def counts_from(names: list[str]) -> list[int]:
    # JSON-like comment
    # {
    #   "責務": { "counts_from": "牌の名前の列を、枚数の列（長さ34）に変換するテスト用の補助関数" },
    #   "引数": { "names": "牌の名前（例: 1m）の列" },
    #   "戻り値": { "counts": "牌の種類ごとの枚数（長さ34）" }
    # }
    counts = [0] * KIND_COUNT
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


def test_kind_name_round_trip():
    # 34種すべてで、名前から番号、番号から名前へ戻せること
    for kind in range(KIND_COUNT):
        assert kind_of_name(kind_name(kind)) == kind


def test_kind_name_examples():
    assert kind_name(0) == "1m"
    assert kind_name(8) == "9m"
    assert kind_name(9) == "1p"
    assert kind_name(18) == "1s"
    assert kind_name(27) == "1z"
    assert kind_name(33) == "7z"


def test_invalid_names_are_rejected():
    for bad in ["0m", "10m", "1x", "8z", "", "123"]:
        with pytest.raises(ValueError):
            kind_of_name(bad)


def test_standard_agari():
    # 111m 234m 567m 888p 99s は4面子1雀頭の和了形
    hand = ["1m", "1m", "1m", "2m", "3m", "4m", "5m", "6m", "7m", "8p", "8p", "8p", "9s", "9s"]
    assert is_agari(counts_from(hand))


def test_chiitoi_agari():
    # 異なる7種の対子は七対子として和了
    hand = ["1m", "1m", "3m", "3m", "5p", "5p", "7p", "7p", "1s", "1s", "2s", "2s", "東", "東"]
    hand = [h.replace("東", "1z") for h in hand]
    assert is_agari(counts_from(hand))


def test_four_of_a_kind_is_not_two_pairs_for_chiitoi():
    # 同じ牌4枚は七対子の2組として数えない（採用ルール）。ほかの形でも和了しない
    hand = ["1m", "1m", "1m", "1m", "3m", "3m", "5p", "5p", "7p", "7p", "1s", "1s", "2s", "2s"]
    assert not is_agari(counts_from(hand))


def test_not_agari():
    # 面子も雀頭も作れない形
    hand = ["1m", "2m", "4m", "5m", "7m", "8m", "1p", "3p", "5p", "7p", "9p", "1s", "3s", "5s"]
    assert not is_agari(counts_from(hand))


def test_wrong_tile_count_is_not_agari():
    hand = ["1m", "1m", "1m", "2m", "3m", "4m", "5m", "6m", "7m", "8p", "8p", "8p", "9s"]
    assert not is_agari(counts_from(hand))
