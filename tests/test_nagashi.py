"""流し満貫のテスト（么九牌の判定、支払い、捨て牌による条件の変化）。

期待値は、採用ルール（流し満貫は満貫で固定し、支払いは満貫の自摸と同じ）から導いた。
- 子の流し満貫: 親から4000点、他の子から2000点ずつ（合計8000点）。
- 親の流し満貫: 子から4000点ずつ（合計12000点）。
流局の聴牌料は、流し満貫の後にも精算する（設計の決定。要確認）。
"""

from __future__ import annotations

from dataclasses import replace

from mahjong.nagashi import is_terminal_or_honor, nagashi_seats
from mahjong.reference import discard, start_round
from mahjong.settlement import settle

NO_TENPAI = [[0] * 34 for _ in range(4)]


def test_terminals_and_honors_are_the_only_nagashi_tiles() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_terminals_and_honors_are_the_only_nagashi_tiles": "么九牌（1と9、字牌）だけが流し満貫の捨て牌になることを確かめる" }
    }
    """
    assert is_terminal_or_honor(0) and is_terminal_or_honor(8)
    assert is_terminal_or_honor(27) and is_terminal_or_honor(33)
    assert not is_terminal_or_honor(1) and not is_terminal_or_honor(4)


def test_child_nagashi_collects_8000_points() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_child_nagashi_collects_8000_points": "子の流し満貫が、親から4000点、他の子から2000点ずつ受け取ることを確かめる" }
    }
    """
    result = settle(("nagashi", (1,)), NO_TENPAI, (False,) * 4, {}, (25000,) * 4, 0)
    assert result.points == (21000, 33000, 23000, 23000)
    assert sum(result.points) == 100000


def test_dealer_nagashi_collects_12000_points() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_dealer_nagashi_collects_12000_points": "親の流し満貫が、子から4000点ずつ受け取ることを確かめる" }
    }
    """
    result = settle(("nagashi", (0,)), NO_TENPAI, (False,) * 4, {}, (25000,) * 4, 0)
    assert result.points == (37000, 21000, 21000, 21000)


def test_a_called_seat_is_not_a_nagashi_even_with_terminal_discards() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_a_called_seat_is_not_a_nagashi_even_with_terminal_discards": "么九牌だけを捨てた家でも、鳴かれて条件を失っていれば流し満貫にならないことを確かめる" }
    }
    """
    assert nagashi_seats(((0,), (8,), (), ()), (False, True, True, True)) == (1,)


def test_a_terminal_discard_keeps_the_nagashi_condition() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_a_terminal_discard_keeps_the_nagashi_condition": "么九牌を捨てた家は、流局まで流し満貫の条件を保つことを確かめる" }
    }
    """
    state = start_round(0)
    state = replace(state, discards=((), (), (), ()), nagashi=(True,) * 4, turn=0,
                    hands=((0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13),) + state.hands[1:])
    after = discard(state, 0)
    assert after.nagashi[0] is True
    assert nagashi_seats(after.discards, after.nagashi) == (0,)


def test_a_non_terminal_discard_ends_the_nagashi_condition() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_a_non_terminal_discard_ends_the_nagashi_condition": "中張牌を捨てると、流し満貫の条件を失うことを確かめる" }
    }
    """
    state = start_round(0)
    state = replace(state, discards=((), (), (), ()), nagashi=(True,) * 4, turn=0,
                    hands=((0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13),) + state.hands[1:])
    after = discard(state, 4)
    assert after.nagashi[0] is False


def test_nagashi_needs_at_least_one_discard() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_nagashi_needs_at_least_one_discard": "捨て牌が無い家は、流し満貫にならないことを確かめる" }
    }
    """
    assert nagashi_seats(((), (), (), ()), (True, True, True, True)) == ()
