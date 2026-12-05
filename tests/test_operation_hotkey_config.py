"""緊急停止の組み合わせの文字列（parse_hotkey）のテスト。OS に触らない。"""

import pytest

from mahjong.operation.hotkey import EMERGENCY_KEYS, parse_hotkey


def test_default_combination_is_parsed_from_its_own_text():
    # JSON-like comment
    # {
    #   "責務": { "test": "既定の組み合わせを文字列にして、同じ組に戻ることを確かめる" }
    # }
    assert parse_hotkey("+".join(EMERGENCY_KEYS)) == EMERGENCY_KEYS


def test_spaces_around_names_are_ignored_and_order_is_kept():
    # JSON-like comment
    # {
    #   "責務": { "test": "前後の空白を除き、書いた順を保つ" }
    # }
    assert parse_hotkey(" Alt_L + a ") == ("Alt_L", "a")


def test_single_letters_and_digits_are_accepted():
    # JSON-like comment
    # {
    #   "責務": { "test": "英数字の1文字は、名前として使える" }
    # }
    assert parse_hotkey("Control_L+7") == ("Control_L", "7")


@pytest.mark.parametrize("text", [
    "",
    "Control_L+",
    "+Alt_L",
    "Control_L+Shift_L",
    "Control_L+Control_L",
    "Control_L+ab",
    "Control_L+é",
    "Escape",
])
def test_invalid_combinations_are_rejected(text):
    # JSON-like comment
    # {
    #   "責務": { "test": "空、空の名前、未知のキー、重複、1つだけの組み合わせは、誤りにする" },
    #   "エラー": { "ValueError": "期待される誤り" }
    # }
    with pytest.raises(ValueError):
        parse_hotkey(text)
