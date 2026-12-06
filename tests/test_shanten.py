"""向聴数・有効牌・待ちのテスト（既知の形の値で確かめる）。

設計: docs/features/ai-interface.md
"""

import pytest

from mahjong.shanten import discard_shanten, shanten, ukeire, waits
from mahjong.tiles import kind_of_name


def counts_of(names):
    # JSON-like comment
    # {
    #   "責務": { "counts_of": "牌の名前の列から、種類ごとの枚数の列を作る" },
    #   "引数": { "names": "牌の名前の列（例: 2m、5z）" },
    #   "戻り値": { "counts": "枚数の列（長さ34）" }
    # }
    counts = [0] * 34
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


def hand(text):
    # JSON-like comment
    # {
    #   "責務": { "hand": "空白で区切った牌の名前の文字列から、枚数の列を作る" },
    #   "引数": { "text": "例: 1m 2m 3p" },
    #   "戻り値": { "counts": "枚数の列（長さ34）" }
    # }
    return counts_of(text.split())


def test_complete_hand_is_minus_one():
    # 123m 456m 789m 111p 22p は和了形（14枚）
    assert shanten(hand("1m 2m 3m 4m 5m 6m 7m 8m 9m 1p 1p 1p 2p 2p")) == -1


def test_tenpai_hand_is_zero():
    # 123m 456m 789m 123p と 1s の単騎待ち（13枚）
    assert shanten(hand("1m 2m 3m 4m 5m 6m 7m 8m 9m 1p 2p 3p 1s")) == 0


def test_seven_pairs_tenpai_is_zero_by_chiitoi():
    # 対子が6種類と7m。七対子の聴牌（標準形より小さい値が選ばれる）
    assert shanten(hand("1m 1m 2m 2m 3m 3m 4m 4m 5m 5m 6m 6m 7m")) == 0


def test_thirteen_orphans_tenpai_is_zero_by_kokushi():
    # 么九牌の13種類（国士無双の13面待ち）
    assert shanten(hand("1m 9m 1p 9p 1s 9s 1z 2z 3z 4z 5z 6z 7z")) == 0


def test_scattered_hand_has_positive_shanten():
    # 面子も搭子も少ない手は、向聴数が大きい（4向聴）
    assert shanten(hand("1m 2m 4m 5m 7m 8m 3p 4p 6p 1s 3s 5s 9s")) == 4


def test_open_melds_count_as_blocks_and_skip_special_forms():
    # 門前は 123m 456m 789m 1p の10枚。副露の1面子を足すと、面子4つと1pの単騎で聴牌
    counts = hand("1m 2m 3m 4m 5m 6m 7m 8m 9m 1p")
    assert shanten(counts, fixed_melds=1) == 0


def test_wrong_length_is_rejected():
    with pytest.raises(ValueError):
        shanten([0] * 33)


def test_negative_count_is_rejected():
    counts = [0] * 34
    counts[0] = -1
    with pytest.raises(ValueError):
        shanten(counts)


def test_tanki_hand_has_one_effective_tile_and_one_wait():
    # 聴牌の単騎待ちは、有効牌も待ちも1s だけ
    counts = hand("1m 2m 3m 4m 5m 6m 7m 8m 9m 1p 2p 3p 1s")
    assert ukeire(counts) == [kind_of_name("1s")]
    assert waits(counts) == [kind_of_name("1s")]


def test_waits_is_empty_when_not_tenpai():
    assert waits(hand("1m 2m 4m 5m 7m 8m 3p 4p 6p 1s 3s 5s 9s")) == []


def test_discard_shanten_on_complete_hand_gives_tenpai_for_each_kind():
    # 和了形から1枚捨てると、どの打牌も聴牌（0）になる
    counts = hand("1m 2m 3m 4m 5m 6m 7m 8m 9m 1p 1p 1p 2p 2p")
    result = discard_shanten(counts)
    assert set(result) == {kind_of_name(name) for name in ("1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m", "1p", "2p")}
    assert set(result.values()) == {0}


def test_same_hand_gives_same_shanten_twice():
    # キャッシュがあっても、同じ手牌なら同じ結果
    counts = hand("1m 2m 4m 5m 7m 8m 3p 4p 6p 1s 3s 5s 9s")
    assert shanten(counts) == shanten(list(counts))
