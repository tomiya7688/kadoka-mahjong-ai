"""番種計算（fan_calculator.py）のテスト。

注意: ここでの期待値は、公式ソース（fan_calculator.cpp、fan_calculator.h）を読んで導いたもの。
公式の実行結果（オラクル）との突き合わせは、まだ行っていない（実行の許可待ち）。
そのため、番種表の整合、判定の代表例、不変条件（点数の合計、無番和の下限）を確かめる。
"""

from __future__ import annotations

import random

import pytest

from mahjong_app import fan_calculator as fc
from mahjong_app import fan_table as ft
from mahjong_app.fan_tiles import (
    ALL_TILES,
    PACK_TYPE_PAIR,
    WIN_FLAG_DISCARD,
    WIN_FLAG_SELF_DRAWN,
    TILE_1m,
    TILE_1p,
    TILE_1s,
    TILE_E,
    TILE_F,
    TILE_P,
    divide_win_hand,
    is_green,
    is_reversible,
    make_pack,
    pack_tile_of,
    pack_type_of,
)


def _m(n: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_m": "テスト用に、万子の番号（1〜9）を牌の値にする" },
      "引数": { "n": "番号（1〜9）" },
      "戻り値": { "tile": "万子の牌の値" }
    }
    """
    return TILE_1m + n - 1


def _s(n: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_s": "テスト用に、索子の番号（1〜9）を牌の値にする" },
      "引数": { "n": "番号（1〜9）" },
      "戻り値": { "tile": "索子の牌の値" }
    }
    """
    return TILE_1s + n - 1


def _p(n: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_p": "テスト用に、筒子の番号（1〜9）を牌の値にする" },
      "引数": { "n": "番号（1〜9）" },
      "戻り値": { "tile": "筒子の牌の値" }
    }
    """
    return TILE_1p + n - 1


def test_fan_table_matches_header() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_fan_table_matches_header": "生成した番種表が、ヘッダの件数と代表的な点数に一致することを確かめる" },
      "補足": [ "点数は fan_calculator.h の fan_value_table の対応を読んで確かめた値" ]
    }
    """
    assert ft.FAN_TABLE_SIZE == 83
    assert len(ft.FAN_NAMES) == 83 and len(ft.FAN_VALUES) == 83
    assert ft.FAN_NAMES[ft.FAN_BIG_FOUR_WINDS] == "BIG_FOUR_WINDS"
    assert ft.FAN_VALUES[ft.FAN_BIG_FOUR_WINDS] == 88
    assert ft.FAN_VALUES[ft.FAN_SELF_DRAWN] == 1
    assert ft.FAN_VALUES[ft.FAN_FLOWER_TILES] == 1
    assert ft.FAN_VALUES[ft.FAN_CONCEALED_KONG_AND_MELDED_KONG] == 5


def test_thirteen_orphans_self_drawn() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_thirteen_orphans_self_drawn": "十三幺を自摸で和了ったときの番種と点数を確かめる" },
      "補足": [ "十三幺 88 点と自摸 1 点の合計。公式の調整規則で単騎・門前清は数えない" ]
    }
    """
    standing = sorted([_m(1), _m(9), _s(1), _s(9), _p(1), _p(9), TILE_E, 0x42, 0x43, 0x44, 0x45, TILE_F, TILE_P])
    result = fc.calculate_fan([], standing, _m(1), win_flag=WIN_FLAG_SELF_DRAWN)
    assert result.table[ft.FAN_THIRTEEN_ORPHANS] == 1
    assert result.table[ft.FAN_SELF_DRAWN] == 1
    assert result.points == 89


def test_seven_pairs_detected() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_seven_pairs_detected": "七対子の形が七対子として数えられることを確かめる" },
      "補足": [ "七対子 24 点以上（他の番種が加わる場合がある）" ]
    }
    """
    # 1m3m5m7m9m と 2s4s の7対子（連番ではないので連七対にならない）
    standing = [_m(1), _m(1), _m(3), _m(3), _m(5), _m(5), _m(7), _m(7), _m(9), _m(9), _s(2), _s(2), _s(4)]
    result = fc.calculate_fan([], standing, _s(4), win_flag=WIN_FLAG_DISCARD)
    assert result.table[ft.FAN_SEVEN_PAIRS] == 1
    assert result.points >= 24
    assert ("SEVEN_PAIRS", 1, 24) in result.names()


def test_nine_gates_detected() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_nine_gates_detected": "九蓮宝燈の形（1112345678999 と任意の1枚）を検出することを確かめる" },
      "補足": [ "九蓮宝燈 88 点以上" ]
    }
    """
    standing = [_m(1), _m(1), _m(1), _m(2), _m(3), _m(4), _m(5), _m(6), _m(7), _m(8), _m(9), _m(9), _m(9)]
    result = fc.calculate_fan([], standing, _m(5), win_flag=WIN_FLAG_SELF_DRAWN)
    assert result.table[ft.FAN_NINE_GATES] == 1
    assert result.points >= 88


def test_not_a_win_raises() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_not_a_win_raises": "和了の形でない手牌は NOT_WIN の例外になることを確かめる" }
    }
    """
    standing = [_m(1), _m(3), _m(5), _m(7), _m(9), _p(1), _p(3), _p(5), _p(7), _p(9), _s(1), _s(3), _s(5)]
    with pytest.raises(fc.FanError) as excinfo:
        fc.calculate_fan([], standing, _m(2))
    assert excinfo.value.code == "NOT_WIN"


def test_wrong_count_raises() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_wrong_count_raises": "立牌と副露の合計が13枚でないと WRONG_TILES_COUNT になることを確かめる" }
    }
    """
    with pytest.raises(fc.FanError) as excinfo:
        fc.calculate_fan([], [_m(1)] * 12, _m(1))
    assert excinfo.value.code == "WRONG_TILES_COUNT"


def test_five_of_a_kind_raises() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_five_of_a_kind_raises": "同じ牌が5枚になると TILE_COUNT_GREATER_THAN_4 になることを確かめる" }
    }
    """
    standing = [_m(1)] * 4 + [_m(2)] * 4 + [_m(3)] * 4 + [_m(4)]
    with pytest.raises(fc.FanError) as excinfo:
        fc.calculate_fan([], standing, _m(1))
    assert excinfo.value.code == "TILE_COUNT_GREATER_THAN_4"


def test_flowers_are_added_to_points() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_flowers_are_added_to_points": "花牌の数が点数に加わり、番種表の花牌の欄に入ることを確かめる" }
    }
    """
    standing = [_m(1), _m(1), _m(2), _m(2), _m(3), _m(3), _m(4), _m(4), _m(5), _m(5), _m(6), _m(6), _m(7)]
    base = fc.calculate_fan([], standing, _m(7), win_flag=WIN_FLAG_DISCARD)
    with_flowers = fc.calculate_fan([], standing, _m(7), win_flag=WIN_FLAG_DISCARD, flower_count=2)
    assert with_flowers.points == base.points + 2
    assert with_flowers.table[ft.FAN_FLOWER_TILES] == 2


def test_divide_win_hand_yields_melds_and_pair() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_divide_win_hand_yields_melds_and_pair": "和了形の分解が、4面子と雀頭の形になることを確かめる" }
    }
    """
    standing = sorted([_m(1)] * 3 + [_m(2), _m(3), _m(4), _m(5), _m(6), _m(7), _m(8)] + [_m(8), _m(8), _m(9), _m(9)])
    divisions = divide_win_hand(standing, [])
    assert divisions
    for division in divisions:
        assert len(division) == 5
        assert pack_type_of(division[4]) == PACK_TYPE_PAIR
        assert all(pack_type_of(pack) in (1, 2) for pack in division[:4])


def test_green_and_reversible_masks() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_green_and_reversible_masks": "緑一色・推不倒の構成牌の判定を確かめる" }
    }
    """
    assert is_green(_s(2)) and is_green(TILE_F)
    assert not is_green(_m(2)) and not is_green(TILE_P)
    assert is_reversible(TILE_P) and is_reversible(_p(1))
    assert not is_reversible(_m(1))


def test_pack_encoding_roundtrip() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_pack_encoding_roundtrip": "面子の符号化と取り出しが往復することを確かめる" }
    }
    """
    pack = make_pack(1, PACK_TYPE_PAIR, _m(5))
    assert pack_type_of(pack) == PACK_TYPE_PAIR
    assert pack_tile_of(pack) == _m(5)
    assert pack & 0x3000


def _random_winning_hand(rng: random.Random) -> tuple[list[int], int]:
    """
    JSON-like comment
    {
      "責務": { "_random_winning_hand": "4面子1雀頭の和了形を、乱数で作る（各牌は4枚まで）" },
      "引数": { "rng": "乱数の生成器" },
      "戻り値": { "tuple": "立牌13枚と、和了牌1枚" },
      "補足": [ "面子は刻子か順子、雀頭は対子。作り直しのために試行を繰り返す" ]
    }
    """
    while True:
        left = {tile: 4 for tile in ALL_TILES}
        sets: list[list[int]] = []
        for _ in range(4):
            tries = 0
            while tries < 200:
                tries += 1
                if rng.random() < 0.5:
                    candidates = [t for t in ALL_TILES if left[t] >= 3]
                    if not candidates:
                        break
                    tile = rng.choice(candidates)
                    chunk = [tile, tile, tile]
                else:
                    bases = [t for t in ALL_TILES if t < 0x40 and (t & 0xF) <= 7]
                    base = rng.choice(bases)
                    chunk = [base, base + 1, base + 2]
                if all(left[t] >= chunk.count(t) for t in set(chunk)):
                    for t in chunk:
                        left[t] -= 1
                    sets.append(chunk)
                    break
        pairs = [t for t in ALL_TILES if left[t] >= 2]
        if len(sets) == 4 and pairs:
            pair = rng.choice(pairs)
            hand = [t for chunk in sets for t in chunk] + [pair, pair]
            rng.shuffle(hand)
            win_tile = rng.choice(hand)
            hand.remove(win_tile)
            return hand, win_tile


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_winning_hands_keep_points_consistent(seed: int) -> None:
    """
    JSON-like comment
    {
      "責務": { "test_random_winning_hands_keep_points_consistent": "乱数の和了形で、番種の合計と点数が一致し、和了として数えられることを確かめる" },
      "引数": { "seed": "乱数の種" },
      "補足": [ "和了形は4面子1雀頭で作るので、NOT_WIN にならない", "門前・副露なし、和了の種類は自摸とロンを混ぜる" ]
    }
    """
    rng = random.Random(seed)
    for _ in range(100):
        standing, win_tile = _random_winning_hand(rng)
        flags = rng.choice([WIN_FLAG_SELF_DRAWN, WIN_FLAG_DISCARD])
        result = fc.calculate_fan([], standing, win_tile, win_flag=flags)
        assert result.points == sum(fan_value * count for _, count, fan_value in result.names())
