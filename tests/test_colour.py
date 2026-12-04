"""色の役（混一色・清一色）のテスト。門前の採点を確かめる。"""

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


def test_closed_honitsu_is_three_han_with_honors():
    # 11m 234m 567m 789m 777z（14枚）。萬子と字牌だけで、混一色（門前3翻）
    counts = counts_of(["1m", "1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m", "7z", "7z", "7z", "7m"])
    score = score_hand(counts, kind_of_name("9m"), Context())
    assert score is not None
    assert ("混一色", 3) in score.yaku


def test_closed_chinitsu_is_six_han_without_honors():
    # 11m 234m 567m 789m 999m（14枚）。萬子だけで、清一色（門前6翻）
    counts = counts_of(["1m", "1m", "2m", "3m", "4m", "5m", "6m", "7m", "8m", "9m", "9m", "9m", "9m", "7m"])
    score = score_hand(counts, kind_of_name("9m"), Context())
    assert score is not None
    assert ("清一色", 6) in score.yaku
    assert all(name != "混一色" for name, _ in score.yaku)
