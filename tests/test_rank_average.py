"""対局記録から AI の名前ごとの平均順位を求める関数（average_ranks）のテスト。

2件の記録で平均が正しいこと、空の入力で空の辞書になること、順位が欠けた記録が無視されることを確かめる。
"""

from mahjong_app.league import MatchRecord, MatchSpec
from mahjong_app.rank_average import average_ranks


# JSON-like comment
# {
#   "責務": { "make_record": "テスト用の対局記録（成功）を作る" },
#   "処理": ["座席の名前と順位を持つ MatchSpec と MatchRecord を作る"],
#   "引数": { "seats": "座席0〜3の AI の名前", "ranks": "座席0〜3の順位（None なら順位なし）" },
#   "戻り値": { "record": "テスト用の MatchRecord" }
# }
def make_record(
    seats: tuple[str, ...], ranks: tuple[int, ...] | None, index: int = 0
) -> MatchRecord:
    spec = MatchSpec(index=index, seed=index, seats=seats, rules="test")
    status = "ok" if ranks is not None else "failed"
    return MatchRecord(match=spec, status=status, ranks=ranks)


def test_average_of_two_records():
    # 1件目: A=1位, B=2位, C=3位, D=4位
    first = make_record(("A", "B", "C", "D"), (1, 2, 3, 4), index=0)
    # 2件目: A=3位, B=4位, C=1位, D=2位
    second = make_record(("A", "B", "C", "D"), (3, 4, 1, 2), index=1)

    result = average_ranks([first, second])

    assert result == {"A": 2.0, "B": 3.0, "C": 2.0, "D": 3.0}


def test_empty_input_returns_empty_dict():
    assert average_ranks([]) == {}


def test_record_without_ranks_is_ignored():
    ok = make_record(("A", "B", "C", "D"), (1, 2, 3, 4), index=0)
    missing = make_record(("A", "B", "C", "D"), None, index=1)

    result = average_ranks([ok, missing])

    # 欠けた記録を0として数えず、残りの記録だけで平均を出す
    assert result == {"A": 1.0, "B": 2.0, "C": 3.0, "D": 4.0}


def test_only_missing_ranks_gives_empty_dict():
    missing = make_record(("A", "B", "C", "D"), None, index=0)

    assert average_ranks([missing]) == {}
