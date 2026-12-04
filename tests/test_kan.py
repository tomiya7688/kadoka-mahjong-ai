"""槓（加槓・暗槓・大明槓）と、槓によるドラ表示牌の増加のテスト。"""

from mahjong.dora import count_dora, indicator_kinds
from mahjong.hand import apply_own_kan, call_options, own_kan_options
from mahjong.open_hand import MELD_ANKAN, MELD_KAN, MELD_PON, score_open_hand
from mahjong.scoring import Context
from mahjong.tiles import kind_of_name
from mahjong.wall import build_wall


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


def test_ankan_needs_four_tiles_and_kakan_needs_a_pon_and_one_tile():
    # 4枚そろえば暗槓、ポンと同じ牌が1枚あれば加槓
    concealed = counts_of(["3m", "3m", "3m", "3m", "5p"])
    assert (MELD_ANKAN, kind_of_name("3m")) in own_kan_options(concealed, ())
    concealed = counts_of(["7s", "5p"])
    options = own_kan_options(concealed, ((MELD_PON, kind_of_name("7s")),))
    assert options == [(MELD_KAN, kind_of_name("7s"))]


def test_daiminkan_takes_three_tiles_from_the_discard():
    # 3枚あれば、捨て牌で大明槓ができる（ポンより先に並ぶ）
    counts = counts_of(["2z", "2z", "2z"])
    assert call_options(counts, kind_of_name("2z"))[0] == (MELD_KAN, kind_of_name("2z"))


def test_apply_own_kan_moves_the_tiles_into_the_meld():
    # 暗槓は4枚を副露にし、加槓はポンを槓に変える
    concealed = counts_of(["3m", "3m", "3m", "3m", "5p"])
    new, melds = apply_own_kan(concealed, (), (MELD_ANKAN, kind_of_name("3m")))
    assert new[kind_of_name("3m")] == 0 and melds == ((MELD_ANKAN, kind_of_name("3m")),)
    concealed = counts_of(["7s", "5p"])
    new, melds = apply_own_kan(concealed, ((MELD_PON, kind_of_name("7s")),), (MELD_KAN, kind_of_name("7s")))
    assert new[kind_of_name("7s")] == 0 and melds == ((MELD_KAN, kind_of_name("7s")),)


def test_each_kan_reveals_one_more_dora_indicator():
    # 槓の数に応じて、表示牌は1枚ずつ増える（嶺上牌の4枚は表示牌に使わない）
    wall = build_wall(1)
    dora0, ura0 = indicator_kinds(wall, 0)
    dora2, ura2 = indicator_kinds(wall, 2)
    assert len(dora0) == 1 and len(ura0) == 1
    assert len(dora2) == 3 and dora2[0] == dora0[0] and len(ura2) == 3
    counts = [0] * 34
    counts[dora2[1]] = 1
    assert count_dora(counts, wall, False, kans=2) >= count_dora(counts, wall, False, kans=0)


def test_four_kans_by_one_player_is_yakuman():
    # 4つの槓（副露）を持つ和了は四槓子の役満
    concealed = counts_of(["2p", "2p"])
    melds = [
        (MELD_ANKAN, kind_of_name("1m")),
        (MELD_ANKAN, kind_of_name("2m")),
        (MELD_ANKAN, kind_of_name("3m")),
        (MELD_ANKAN, kind_of_name("4m")),
    ]
    score = score_open_hand(concealed, melds, kind_of_name("2p"), Context())
    assert score is not None
    assert ("四槓子", 13) in score.yaku
