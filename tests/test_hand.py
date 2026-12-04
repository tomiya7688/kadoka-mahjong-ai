"""手牌全体（副露を含む）の判定と、鳴きの選び方のテスト。"""

from mahjong.hand import apply_call, call_options, choose_call, choose_open_discard, win_form
from mahjong.open_hand import MELD_CHI, MELD_PON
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


def test_pon_is_offered_for_two_matching_tiles():
    # 2mが2枚あれば、2mの捨て牌にポンできる
    counts = counts_of(["2m", "2m", "5p"])
    assert (MELD_PON, kind_of_name("2m")) in call_options(counts, kind_of_name("2m"))


def test_chi_is_offered_for_the_two_tiles_in_a_sequence():
    # 3m4mがあれば、2mの捨て牌に234mのチーができる。字牌はチーできない
    counts = counts_of(["3m", "4m", "5z", "5z"])
    options = call_options(counts, kind_of_name("2m"))
    assert (MELD_CHI, kind_of_name("2m")) in options
    assert all(kind != kind_of_name("5z") for kind_type, kind in options if kind_type == MELD_CHI)


def test_chi_does_not_wrap_across_suits():
    # 9mの捨て牌は、8m9mと 9p 1s などを順子にできない（色をまたがない）
    counts = counts_of(["8m", "1p", "1s", "9p"])
    options = call_options(counts, kind_of_name("9m"))
    assert options == []


def test_only_the_next_seat_may_chi_and_pon_wins_priority():
    # 捨てた家が0番のとき、1番がチーできて、2番がポンできるなら、ポンの2番が優先される
    counts_all = [[0] * 34, counts_of(["3m", "4m"]), counts_of(["2m", "2m"]), [0] * 34]
    melds_all = [(), (), (), ()]
    riichi_all = [False] * 4
    seat, option = choose_call(counts_all, melds_all, riichi_all, 0, kind_of_name("2m"))
    assert seat == 2 and option[0] == MELD_PON


def test_chi_only_from_the_next_seat():
    # 3番は2mでチーできるが、捨てた家（0番）の次の家（1番）でないので鳴けない
    counts_all = [[0] * 34, [0] * 34, [0] * 34, counts_of(["3m", "4m"])]
    result = choose_call(counts_all, [(), (), (), ()], [False] * 4, 0, kind_of_name("2m"))
    assert result is None


def test_riichi_seat_cannot_call():
    # 立直の家は鳴けない
    counts_all = [[0] * 34, counts_of(["2m", "2m"]), [0] * 34, [0] * 34]
    result = choose_call(counts_all, [(), (), (), ()], [False, True, False, False], 0, kind_of_name("2m"))
    assert result is None


def test_apply_pon_and_chi_remove_the_right_tiles():
    # ポンは同じ2枚、チーは捨て牌以外の2枚を手牌から除く
    concealed = counts_of(["2m", "2m", "3m", "4m", "9p"])
    pon, melds = apply_call(concealed, (), (MELD_PON, kind_of_name("2m")), kind_of_name("2m"))
    assert pon[kind_of_name("2m")] == 0 and melds == ((MELD_PON, kind_of_name("2m")),)
    chi, melds = apply_call(concealed, (), (MELD_CHI, kind_of_name("2m")), kind_of_name("2m"))
    assert chi[kind_of_name("3m")] == 0 and chi[kind_of_name("4m")] == 0
    assert chi[kind_of_name("2m")] == 2


def test_open_discard_is_the_smallest_tile():
    # 副露した家の捨て牌は、最も小さい種類
    assert choose_open_discard(counts_of(["5p", "2m", "9s"])) == kind_of_name("2m")


def test_win_form_uses_the_open_rule_when_melds_exist():
    # 副露があれば、門前の枚数は 14-3×副露数 で数える
    concealed = counts_of(["1m", "1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m", "9m"])
    assert win_form(concealed, ((MELD_PON, kind_of_name("7z")),)) is False
    concealed = counts_of(["1m", "1m", "2m", "3m", "4m", "5m", "6m", "7m", "9m", "9m", "9m"])
    assert win_form(concealed, ((MELD_PON, kind_of_name("7z")),)) is True
