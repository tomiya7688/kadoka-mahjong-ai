"""副露を含む和了の判定と点数のテスト。"""

import pytest

from mahjong.open_hand import MELD_CHI, MELD_PON, score_open_hand
from mahjong.scoring import Context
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


def test_pon_and_chi_tanyao_ron_is_scored_with_open_rules():
    # 2m のポンと 2p3p4p のチー、門前は 234m 456m 66s（ロンで 6s）。断么九のみ
    concealed = counts_of(["2m", "3m", "4m", "4m", "5m", "6m", "6s", "6s"])
    melds = [(MELD_PON, kind_of_name("2m")), (MELD_CHI, kind_of_name("2p"))]
    score = score_open_hand(concealed, melds, kind_of_name("6s"), Context())
    assert score is not None
    assert score.han == 1
    assert ("断么九", 1) in score.yaku
    # 門前の役（平和など）は付かない。符は30符の下限
    assert score.fu == 30


def test_open_triplets_count_toitoi_and_sanankou_only_when_concealed():
    # 2つのポンと、門前の刻子2つと雀頭。対々和のみ（三暗刻は門前の刻子が3つ必要）
    concealed = counts_of(["7p", "7p", "7p", "8p", "8p", "8p", "9s", "9s"])
    melds = [(MELD_PON, kind_of_name("3m")), (MELD_PON, kind_of_name("1z"))]
    score = score_open_hand(concealed, melds, kind_of_name("9s"), Context())
    assert score is not None
    assert ("対々和", 2) in score.yaku
    assert all(name != "三暗刻" for name, _ in score.yaku)


def test_all_chi_without_yaku_is_not_a_win():
    # チーだけで役がない形は、和了にならない（役なし）
    concealed = counts_of(["7m", "8m", "9m", "1p", "1p", "1p", "9s", "9s"])
    melds = [(MELD_CHI, kind_of_name("1m")), (MELD_CHI, kind_of_name("1s"))]
    assert score_open_hand(concealed, melds, kind_of_name("9s"), Context()) is None


def test_yakuhai_pon_counts_its_han():
    # 役牌（白）のポンは1翻。白は三元牌
    # 門前は 234m 567p 678s と雀頭 99s（11枚）。ポンは白
    concealed = counts_of(["2m", "3m", "4m", "5p", "6p", "7p", "6s", "7s", "8s", "9s", "9s"])
    melds = [(MELD_PON, kind_of_name("5z"))]
    score = score_open_hand(concealed, melds, kind_of_name("9s"), Context())
    assert score is not None
    assert ("役牌 白", 1) in score.yaku


def test_riichi_with_meld_is_rejected():
    # 副露と立直は併用できない
    concealed = counts_of(["2m", "3m", "4m", "4m", "5m", "6m", "6s", "6s"])
    melds = [(MELD_PON, kind_of_name("2m")), (MELD_CHI, kind_of_name("2p"))]
    with pytest.raises(ValueError):
        score_open_hand(concealed, melds, kind_of_name("6s"), Context(riichi=True))


def test_wrong_tile_count_is_rejected():
    # 副露を除いた枚数が合わないなら拒否する
    concealed = counts_of(["2m", "3m", "4m"])
    with pytest.raises(ValueError):
        score_open_hand(concealed, [(MELD_PON, kind_of_name("2m"))], kind_of_name("2m"), Context())


def test_open_honitsu_counts_two_han_with_a_pon_of_honor():
    # 中のポンと、門前は 11m 234m 567m 999m。数牌は萬だけで字牌を含むので混一色（副露2翻）
    from mahjong.tiles import kind_of_name as kind

    # 11m 234m 567m 999m（11枚）
    concealed = counts_of(["1m", "1m", "2m", "3m", "4m", "5m", "6m", "7m", "9m", "9m", "9m"])
    melds = [(MELD_PON, kind("7z"))]
    score = score_open_hand(concealed, melds, kind("9m"), Context())
    assert score is not None
    assert ("混一色", 2) in score.yaku
