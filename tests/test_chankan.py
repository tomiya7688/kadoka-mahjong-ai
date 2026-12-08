"""搶槓（加槓の牌で他家がロンする）のテスト。

期待値は、審判の規則（加槓の牌でのロンだけを搶槓とし、暗槓は搶槓にしない）と、
採用ルールの「槍槓 あり」から導いた。手牌は、他家の和了の形を作るためだけに決めている。
"""

from __future__ import annotations

from dataclasses import replace

from mahjong import reference
from mahjong.reference import start_round

KAN_KIND = 4  # 5m（加槓の牌）
# 123m 46m 789m 111p 22p の13枚。5m を加えると、123m 456m 789m 111p 22p（和了の形）になる
WAITING_13 = (0, 1, 2, 3, 5, 6, 7, 8, 9, 9, 9, 10, 10)
# 1m 3m 5m 7m 9m、1p 3p 5p 7p 9p、1s 3s 5s 7s（5m を加えても和了の形にならない）
NOT_WINNING_13 = (0, 2, 4, 6, 8, 9, 11, 13, 15, 17, 18, 20, 22)


def _robbery_state():
    """
    JSON-like comment
    {
      "責務": { "_robbery_state": "搶槓の判定の状態（親が加槓をし、下家が5mで和了できる）を作る" },
      "戻り値": { "state": "局の状態。他家は2家目だけが5mで和了できる" }
    }
    """
    state = start_round(0)
    hands = (
        (KAN_KIND, 0, 1, 2, 3, 5, 6, 7, 8, 9, 9, 10, 10),  # 親（加槓をする家）
        WAITING_13,
        NOT_WINNING_13,
        NOT_WINNING_13,
    )
    riichi = (False, True, False, False)
    return replace(
        state, hands=hands, riichi=riichi, turn=0, discards=((), (), (), ()),
        melds=((), (), (), ()), reds=(frozenset(),) * 4, discard_red=((),) * 4,
        passed=(False,) * 4, calls=1,
    )


def test_added_kan_can_be_robbed_by_a_waiting_player() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_added_kan_can_be_robbed_by_a_waiting_player": "加槓の牌で、立直中の他家がロンできる（搶槓）ことを確かめる" }
    }
    """
    state = _robbery_state()
    after, robbed = reference._added_kan_robbed(state, 0, KAN_KIND)
    assert robbed is True
    assert after.result == ("ron", (1,), 0, KAN_KIND)


def test_added_kan_is_not_robbed_when_nobody_can_win() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_added_kan_is_not_robbed_when_nobody_can_win": "誰もロンできないなら、加槓は行われる（搶槓にならない）ことを確かめる" }
    }
    """
    state = replace(_robbery_state(), hands=((KAN_KIND, 0, 1, 2, 3, 5, 6, 7, 8, 9, 9, 10, 10), NOT_WINNING_13,
                                              NOT_WINNING_13, NOT_WINNING_13))
    after, robbed = reference._added_kan_robbed(state, 0, KAN_KIND)
    assert robbed is False
    assert after.result is None


def test_score_of_a_robbed_kan_uses_the_added_tile() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_score_of_a_robbed_kan_uses_the_added_tile": "搶槓の和了は、加槓の牌で点数が出ることを確かめる" }
    }
    """
    state = _robbery_state()
    after, _robbed = reference._added_kan_robbed(state, 0, KAN_KIND)
    score = reference.ron_score(after, 1)
    assert score is not None
    assert score.total > 0
