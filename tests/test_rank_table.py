"""平均順位の表を文字列にする関数（format_rank_table）のテスト。

並び順（小さい順）、同点の順（名前の昇順）、空の入力、小数2桁の表示、ヘッダの有無を確かめる。
"""

from mahjong_app.rank_table import format_rank_table


def test_rows_are_sorted_by_average_ascending():
    table = format_rank_table({"B": 3.0, "A": 1.5, "C": 2.25})

    lines = table.split("\n")
    assert lines[1:] == ["A  1.50", "C  2.25", "B  3.00"]


def test_ties_are_sorted_by_name():
    table = format_rank_table({"D": 2.0, "B": 2.0, "C": 1.0})

    lines = table.split("\n")
    assert lines[1:] == ["C  1.00", "B  2.00", "D  2.00"]


def test_empty_input_returns_no_record_message():
    assert format_rank_table({}) == "（記録がありません）"


def test_average_is_shown_with_two_decimals():
    table = format_rank_table({"A": 2.0, "B": 2.3333333})

    lines = table.split("\n")
    assert lines[1] == "A  2.00"
    assert lines[2] == "B  2.33"


def test_header_is_first_line_when_records_exist():
    table = format_rank_table({"A": 1.0})

    lines = table.split("\n")
    assert lines[0] == "名前  平均"
    assert len(lines) == 2


def test_no_header_for_empty_input():
    table = format_rank_table({})

    assert "名前  平均" not in table
    assert "\n" not in table


def test_input_dict_is_not_modified():
    averages = {"B": 2.0, "A": 1.0}
    order_before = list(averages.items())

    format_rank_table(averages)

    assert averages == {"B": 2.0, "A": 1.0}
    assert list(averages.items()) == order_before
