"""合法な行動の拡張（打牌の窓の副露・ロン、自分の手番の槓・立直・自摸）のテスト。

期待値は、局の規則（ロンは和了できるとき、ポンは同じ牌が2枚、チーは次の家だけ、
立直は門前で山が4枚以上残り打牌後に聴牌、加槓・暗槓は槓の上限まで）から導いた。
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from mahjong.interface import (
    ACTION_CALL,
    ACTION_DISCARD,
    ACTION_KAN,
    ACTION_PASS,
    ACTION_RON,
    legal_actions,
    load_action,
    window_actions,
)
from mahjong.reference import start_round

KAN_KIND = 4  # 5m
# 123m 46m 789m 111p 22p（5m で和了の形になる）
WAITING_13 = (0, 1, 2, 3, 5, 6, 7, 8, 9, 9, 9, 10, 10)
# 1m 3m 5m 7m 9m、1p 3p 5p 7p 9p、1s 3s 5s 7s（和了しない）
NOT_WINNING_13 = (0, 2, 4, 6, 8, 9, 11, 13, 15, 17, 18, 20, 22)
# 5m を含まない、和了しない手牌の材料（槓や副露の判定で、5m を別に数えるため）
NO_KAN_TILES = (0, 2, 6, 8, 9, 11, 13, 15, 17, 18, 20, 22)


def _state(hands, **changes):
    """
    JSON-like comment
    {
      "責務": { "_state": "手牌と局の追加の状態を指定して、テスト用の局の状態を作る" },
      "引数": { "hands": "4家の手牌（種類の列）", "changes": "局の状態の差し替え" },
      "戻り値": { "state": "局の状態" }
    }
    """
    values = {
        "hands": tuple(hands), "discards": ((), (), (), ()), "reds": (frozenset(),) * 4,
        "discard_red": ((),) * 4, "passed": (False,) * 4, "riichi": (False,) * 4, "turn": 0,
    }
    values.update(changes)
    return replace(start_round(0), **values)


def test_a_waiting_player_can_ron_on_another_players_discard() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_a_waiting_player_can_ron_on_another_players_discard": "立直中で5mを待つ家は、他家の5m打牌にロンできることを確かめる" }
    }
    """
    state = _state((NOT_WINNING_13, WAITING_13, NOT_WINNING_13, NOT_WINNING_13), riichi=(False, True, False, False))
    state = replace(state, discards=((KAN_KIND,), (), (), ()), discard_red=((False,), (), (), ()), turn=1)
    actions = window_actions(state, 1, 0, KAN_KIND)
    assert {"type": ACTION_RON} in actions
    assert actions[-1] == {"type": ACTION_PASS}


def test_the_discarder_has_no_window_action() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_the_discarder_has_no_window_action": "打牌した家には、窓の行動がないことを確かめる" }
    }
    """
    state = _state((NOT_WINNING_13,) * 4)
    assert window_actions(state, 0, 0, 0) == []


def test_pon_is_offered_when_two_matching_tiles_are_held() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_pon_is_offered_when_two_matching_tiles_are_held": "同じ牌が2枚あれば、ポンを選べることを確かめる" }
    }
    """
    hand = (KAN_KIND, KAN_KIND) + NO_KAN_TILES[:11]
    state = _state((NOT_WINNING_13, hand, NOT_WINNING_13, NOT_WINNING_13))
    state = replace(state, discards=((KAN_KIND,), (), (), ()), discard_red=((False,), (), (), ()), turn=1)
    actions = window_actions(state, 1, 0, KAN_KIND)
    assert {"type": ACTION_CALL, "meld": "p", "kind": KAN_KIND} in actions


def test_chi_is_offered_only_to_the_next_seat() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_chi_is_offered_only_to_the_next_seat": "チーは打牌した家の次の家だけに出ることを確かめる" }
    }
    """
    # 3m（種類 2）と4m（種類 3）を持つ。打牌は5m（種類 4）
    hand = (2, 3) + NO_KAN_TILES[:11]
    state = _state((NOT_WINNING_13, hand, hand, NOT_WINNING_13))
    state = replace(state, discards=((KAN_KIND,), (), (), ()), discard_red=((False,), (), (), ()), turn=1)
    next_seat = window_actions(state, 1, 0, KAN_KIND)
    other_seat = window_actions(state, 2, 0, KAN_KIND)
    assert {"type": ACTION_CALL, "meld": "c", "kind": 2} in next_seat
    assert not any(action.get("meld") == "c" for action in other_seat)


def test_own_turn_offers_a_concealed_kan_for_four_of_a_kind() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_own_turn_offers_a_concealed_kan_for_four_of_a_kind": "手番で同じ牌が4枚あれば、暗槓を行動に含めることを確かめる" }
    }
    """
    hand = (KAN_KIND,) * 4 + NO_KAN_TILES[:10]
    state = _state((hand, NOT_WINNING_13, NOT_WINNING_13, NOT_WINNING_13))
    actions = legal_actions(state, 0)
    assert {"type": ACTION_KAN, "meld": "a", "kind": KAN_KIND} in actions


def test_riichi_is_offered_when_the_discard_leaves_a_tenpai_hand() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_riichi_is_offered_when_the_discard_leaves_a_tenpai_hand": "1mを捨てると聴牌になる門前の手で、立直の打牌を行動に含めることを確かめる" }
    }
    """
    hand = WAITING_13 + (0,)  # 1m を余分に持つ（捨てると WAITING_13 の聴牌）
    state = _state((hand, NOT_WINNING_13, NOT_WINNING_13, NOT_WINNING_13))
    actions = legal_actions(state, 0)
    assert {"type": ACTION_DISCARD, "kind": 0, "riichi": True} in actions


@pytest.mark.parametrize("text", [
    '{"type": "call", "meld": "p", "kind": 4}',
    '{"type": "kan", "meld": "a", "kind": 4}',
])
def test_call_and_kan_actions_are_accepted(text) -> None:
    """
    JSON-like comment
    {
      "責務": { "test_call_and_kan_actions_are_accepted": "副露と槓の行動の形式を、読み込みで受け付けることを確かめる" }
    }
    """
    assert load_action(text)["type"] in (ACTION_CALL, ACTION_KAN)


@pytest.mark.parametrize("text", [
    '{"type": "call", "meld": "z", "kind": 4}',
    '{"type": "kan", "meld": "p", "kind": 99}',
])
def test_malformed_call_and_kan_actions_are_rejected(text) -> None:
    """
    JSON-like comment
    {
      "責務": { "test_malformed_call_and_kan_actions_are_rejected": "副露と槓の形式が正しくないものを、読み込みで拒否することを確かめる" }
    }
    """
    with pytest.raises(ValueError):
        load_action(text)
