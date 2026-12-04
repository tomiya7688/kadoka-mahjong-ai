"""役満の判定と点数のテスト。"""

from mahjong.hand import win_score
from mahjong.open_hand import MELD_PON, score_open_hand
from mahjong.scoring import Context, score_hand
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


def test_kokushi_thirteen_wait_is_double_yakuman():
    # 国士無双の十三面待ち（1mが2枚）は、ダブル役満（基本点16000）
    names = ["1m", "9m", "1p", "9p", "1s", "9s", "1z", "2z", "3z", "4z", "5z", "6z", "7z", "1m"]
    score = score_hand(counts_of(names), kind_of_name("1m"), Context())
    assert score is not None
    assert score.limit == "ダブル役満"
    assert score.base == 16000


def test_big_three_dragons_is_yakuman_with_base_eight_thousand():
    # 白・發・中の刻子と234m、55p（ロン）。大三元は役満（基本点8000）
    names = ["5z"] * 3 + ["6z"] * 3 + ["7z"] * 3 + ["2m", "3m", "4m", "5p", "5p"]
    score = score_hand(counts_of(names), kind_of_name("4m"), Context())
    assert score is not None
    assert ("大三元", 13) in score.yaku
    assert score.base == 8000


def test_big_four_winds_with_tanki_stacks_double_and_four_concealed():
    # 東南西北の刻子と11m。ツモで単騎待ち。大四喜（ダブル）と四暗刻単騎（ダブル）
    names = ["1z"] * 3 + ["2z"] * 3 + ["3z"] * 3 + ["4z"] * 3 + ["1m", "1m"]
    score = score_hand(counts_of(names), kind_of_name("1m"), Context(tsumo=True))
    assert score is not None
    assert score.base == 32000


def test_pure_chuuren_is_double_yakuman():
    # 萬子の基本の形1112345678999に5mが加わった純正九蓮宝燈（ダブル役満）
    names = ["1m"] * 3 + ["2m", "3m", "4m", "5m", "5m", "6m", "7m", "8m"] + ["9m"] * 3
    score = score_hand(counts_of(names), kind_of_name("5m"), Context())
    assert score is not None
    assert score.limit == "ダブル役満"


def test_open_big_three_dragons_is_yakuman():
    # 白・發・中のポンと、門前は234mと55p。ロンで4m。副露でも大三元は役満
    concealed = counts_of(["2m", "3m", "4m", "5p", "5p"])
    melds = [(MELD_PON, kind_of_name("5z")), (MELD_PON, kind_of_name("6z")), (MELD_PON, kind_of_name("7z"))]
    score = score_open_hand(concealed, melds, kind_of_name("4m"), Context())
    assert score is not None
    assert ("大三元", 13) in score.yaku


def test_ordinary_hand_is_not_yakuman():
    # 通常の役（断么九など）は役満にならない
    # 234m 567m 678s 345p 55p（断么九の和了）
    names = ["2m", "3m", "4m", "5m", "6m", "7m", "6s", "7s", "8s", "3p", "4p", "5p", "5p", "5p"]
    score = score_hand(counts_of(names), kind_of_name("5p"), Context())
    assert score is not None
    assert score.limit == ""
