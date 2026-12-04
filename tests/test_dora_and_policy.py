"""ドラ・聴牌の判定・打牌の方針のテスト。"""

from mahjong.dora import count_dora, dora_of, indicators
from mahjong.policy import choose_discard, tenpai_waits
from mahjong.tiles import kind_of_name


def counts_from(names: list[str]) -> list[int]:
    # JSON-like comment
    # {
    #   "責務": { "counts_from": "牌の名前の列を、枚数の列（長さ34）に変換するテスト用の補助関数" },
    #   "引数": { "names": "牌の名前（例: 1m）の列" },
    #   "戻り値": { "counts": "牌の種類ごとの枚数（長さ34）" }
    # }
    counts = [0] * 34
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


def test_dora_of_numbers_wrap_within_suit():
    # 数牌は同じ色の次の数字。9の次は1
    assert dora_of(kind_of_name("1m")) == kind_of_name("2m")
    assert dora_of(kind_of_name("9m")) == kind_of_name("1m")
    assert dora_of(kind_of_name("9s")) == kind_of_name("1s")


def test_dora_of_honors_wrap():
    # 風牌は東→南→西→北→東。三元牌は白→發→中→白
    assert dora_of(kind_of_name("4z")) == kind_of_name("1z")
    assert dora_of(kind_of_name("1z")) == kind_of_name("2z")
    assert dora_of(kind_of_name("5z")) == kind_of_name("6z")
    assert dora_of(kind_of_name("7z")) == kind_of_name("5z")


def test_indicators_come_from_dead_wall():
    # 王牌の5番目が表示牌、6番目が裏ドラ表示牌
    wall = tuple(range(136))
    dora, ura = indicators(wall)
    assert dora == wall[136 - 14 + 4]
    assert ura == wall[136 - 14 + 5]


def test_count_dora_counts_ura_only_for_riichi():
    wall = [0] * 136
    wall[136 - 14 + 4] = kind_of_name("1m")  # 表示牌が1mなら、ドラは2m
    wall[136 - 14 + 5] = kind_of_name("3p")  # 裏ドラ表示牌が3pなら、ドラは4p
    counts = counts_from(["2m", "2m", "4p", "9s"])
    assert count_dora(counts, tuple(wall), riichi=False) == 2
    assert count_dora(counts, tuple(wall), riichi=True) == 3


def test_tenpai_waits_for_shanpon():
    # 123m 456m 789m 11p 55s は、1pと5sで和了になる（双ポン）
    names = ["1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m", "1p", "1p", "5s", "5s"]
    assert tenpai_waits(counts_from(names)) == [kind_of_name("1p"), kind_of_name("5s")]


def test_choose_discard_declares_riichi_when_tenpai_is_possible():
    # 14枚のうち、東を捨てれば聴牌になる。その打牌で立直をする
    names = ["1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m", "1p", "1p", "5s", "5s", "1z"]
    counts = counts_from(names)
    kind, declare = choose_discard(counts, kind_of_name("1z"), riichi_declared=False)
    assert declare is True
    after = list(counts)
    after[kind] -= 1
    assert tenpai_waits(after)


def test_choose_discard_no_riichi_when_not_tenpai():
    # 孤立した牌ばかりの14枚は、どれを捨てても聴牌にならない
    names = ["1m", "3m", "5m", "7m", "9m", "1p", "3p", "5p", "7p", "9p", "1s", "3s", "5s", "7s"]
    kind, declare = choose_discard(counts_from(names), kind_of_name("7s"), riichi_declared=False)
    assert declare is False


def test_after_riichi_discards_the_drawn_tile():
    # 立直の後は、ツモ牌を捨てる（ツモ切り）
    names = ["1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m", "1p", "1p", "5s", "5s", "1z"]
    kind, declare = choose_discard(counts_from(names), kind_of_name("1z"), riichi_declared=True)
    assert (kind, declare) == (kind_of_name("1z"), False)
