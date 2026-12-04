"""認識・推論・操作の入出力の形式（interface.py）のテスト。読み書きの往復と、他家の手牌を含まないことを確かめる。"""

import json

import pytest

from mahjong.interface import (
    ACTION_DISCARD,
    action_is_legal,
    dump,
    legal_actions,
    load_action,
    observe,
)
from mahjong.reference import play_turn, start_round


def test_observation_hides_other_hands_and_round_trips():
    # 観測は自分の手牌を含み、他家の手牌の種類は含まない。JSONに書いて読み戻すと同じ値になる
    state = start_round(5)
    observation = observe(state, 0)
    assert observation["own_hand"] == list(state.hands[0])
    flat = json.dumps(observation)
    for other in (1, 2, 3):
        assert json.dumps(list(state.hands[other])) not in flat
    text = dump(observation)
    assert json.loads(text) == observation


def test_legal_discards_are_the_hand_kinds_on_the_players_turn():
    # 手番の家の合法な打牌は、手牌の種類と同じ。手番でない家には行動がない
    state = start_round(9)
    actions = legal_actions(state, 0)
    assert {a["kind"] for a in actions} == set(state.hands[0])
    assert all(a["type"] == ACTION_DISCARD for a in actions)
    assert legal_actions(state, 2) == []


def test_action_must_be_one_of_the_legal_ones():
    # 合法な一覧にない打牌は受け付けない
    state = start_round(9)
    legal = legal_actions(state, 0)
    chosen = legal[0]
    assert action_is_legal(chosen, legal)
    assert not action_is_legal({"type": ACTION_DISCARD, "kind": 33, "riichi": False}, [chosen])


@pytest.mark.parametrize("text", ['{"type": "fly"}', '{"type": "discard", "kind": 40}', '[1, 2]'])
def test_malformed_actions_are_rejected(text):
    # 形式が正しくない行動は、読み込みの時点で拒否する
    with pytest.raises(ValueError):
        load_action(text)


def test_a_discard_action_round_trips():
    text = dump({"type": ACTION_DISCARD, "kind": 4, "riichi": True})
    assert load_action(text) == {"type": ACTION_DISCARD, "kind": 4, "riichi": True}


def test_observation_stays_consistent_after_a_turn():
    # 1手進めた後も、観測は手番と捨て牌を反映する
    state = start_round(2)
    state, _ = play_turn(state)
    observation = observe(state, state.turn)
    assert observation["turn"] == state.turn
    assert sum(len(d) for d in observation["discards"]) >= 1
