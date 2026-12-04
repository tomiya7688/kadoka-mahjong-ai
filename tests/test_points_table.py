"""点数表との照合。基本点と支払いが、標準の点数表（子ロン・親ロン・子ツモ・親ツモ）と一致することを確かめる。

期待値は一般的な点数表の値。切り上げ満貫は採用していない（4翻30符は7700点）。
"""

import pytest

from mahjong.scoring import Context, _base_points, _payments

# (翻, 符, 子ロン, 親ロン, 子ツモの(子払い, 親払い), 親ツモの各家の払い)
ORDINARY = [
    (1, 30, 1000, 1500, (300, 500), 500),
    (1, 40, 1300, 2000, (400, 700), 700),
    (1, 50, 1600, 2400, (400, 800), 800),
    (1, 60, 2000, 2900, (500, 1000), 1000),
    (1, 70, 2300, 3400, (600, 1200), 1200),
    (2, 30, 2000, 2900, (500, 1000), 1000),
    (2, 40, 2600, 3900, (700, 1300), 1300),
    (2, 50, 3200, 4800, (800, 1600), 1600),
    (3, 30, 3900, 5800, (1000, 2000), 2000),
    (3, 40, 5200, 7700, (1300, 2600), 2600),
    (4, 30, 7700, 11600, (2000, 3900), 3900),
]
# 満貫以上は符によらない
LIMIT = [
    (4, 40, 8000, 12000, (2000, 4000), 4000),
    (5, 30, 8000, 12000, (2000, 4000), 4000),
    (6, 30, 12000, 18000, (3000, 6000), 6000),
    (8, 30, 16000, 24000, (4000, 8000), 8000),
    (11, 30, 24000, 36000, (6000, 12000), 12000),
    (13, 30, 32000, 48000, (8000, 16000), 16000),
]


@pytest.mark.parametrize("han, fu, child_ron, dealer_ron, child_tsumo, dealer_tsumo", ORDINARY + LIMIT)
def test_points_match_the_standard_table(han, fu, child_ron, dealer_ron, child_tsumo, dealer_tsumo):
    base, _ = _base_points(han, fu)
    # 子のロン
    _, total = _payments(base, Context(dealer=False, tsumo=False))
    assert total == child_ron, f"{han}翻{fu}符 子ロン"
    # 親のロン
    _, total = _payments(base, Context(dealer=True, tsumo=False))
    assert total == dealer_ron, f"{han}翻{fu}符 親ロン"
    # 子のツモ（親払い、子払い）
    payments, _ = _payments(base, Context(dealer=False, tsumo=True))
    assert dict(payments) == {"dealer": child_tsumo[1], "child": child_tsumo[0]}, f"{han}翻{fu}符 子ツモ"
    # 親のツモ（子それぞれ）
    payments, _ = _payments(base, Context(dealer=True, tsumo=True))
    assert payments == (("child", dealer_tsumo),), f"{han}翻{fu}符 親ツモ"


def test_mangan_names_follow_the_han_count():
    # 満貫・跳満・倍満・三倍満・数え役満の呼び名
    assert _base_points(5, 30)[1] == "満貫"
    assert _base_points(6, 30)[1] == "跳満"
    assert _base_points(8, 30)[1] == "倍満"
    assert _base_points(11, 30)[1] == "三倍満"
    assert _base_points(13, 30)[1] == "数え役満"
    assert _base_points(3, 70)[1] == "満貫"  # 3翻70符は基本点が2000以上なので満貫
    assert _base_points(3, 60)[1] == ""     # 3翻60符は基本点が1920で満貫未満
