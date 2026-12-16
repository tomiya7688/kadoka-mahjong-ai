"""状態ビューの合法手が、エンジンの合法手（interface.legal_actions）と一致することのテスト。

設計: docs/features/ai-interface.md
"""

from dataclasses import replace

from mahjong.interface import legal_actions
from mahjong.reference import discard, start_round
from mahjong.state_view import build_view, window_actions

# 1m〜9m（0〜8）、1p・2p・3p・4p（9〜12）の14枚。4p（12）を捨てると 123m 456m 789m 11p 23p の聴牌になる
RIICHI_HAND = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12)
# 1m を4枚（暗槓できる）と、残りの形を持つ14枚
KAN_HAND = (0, 0, 0, 0, 9, 10, 11, 18, 19, 20, 27, 27, 28, 29)


# JSON-like comment
# {
#   "責務": { "_state_with_hand": "テスト用に、親の手番の局の状態を作り、手牌（14枚）を差し替える" },
#   "引数": { "hand": "差し替える手牌の種類の列（14枚）" },
#   "戻り値": { "state": "手番が親（0）で、手牌が差し替えられた局の状態" }
# }
def _state_with_hand(hand: tuple) -> object:
    state = start_round(11)
    hands = (tuple(hand),) + tuple(state.hands[1:])
    return replace(state, hands=hands, turn=0, last_draw=hand[-1])


def test_own_turn_legal_matches_engine_and_offers_riichi():
    # 立直できる局面では、状態ビューの legal にエンジンと同じ立直の打牌が入る
    state = _state_with_hand(RIICHI_HAND)
    view = build_view(state, 0)
    engine = legal_actions(state, 0)
    assert list(view.legal) == engine
    assert {"type": "discard", "kind": 12, "riichi": True} in view.legal
    assert {"type": "discard", "kind": 12, "riichi": False} in view.legal


def test_own_turn_legal_offers_closed_kan_like_engine():
    # 暗槓ができる局面では、状態ビューの legal にエンジンと同じ槓が入る
    state = _state_with_hand(KAN_HAND)
    view = build_view(state, 0)
    engine = legal_actions(state, 0)
    assert list(view.legal) == engine
    assert any(action["type"] == "kan" for action in view.legal)


def test_window_legal_is_only_window_actions_on_other_turn():
    # 他家の捨て牌の窓では、自分の legal は窓の行動だけ（打牌や立直は入らない）
    state = _state_with_hand(RIICHI_HAND)
    after = discard(state, 12)
    view = build_view(after, 1, discarder=0)
    assert list(view.legal) == list(window_actions(after, 1, 0))
    assert view.legal
    assert {action["type"] for action in view.legal} <= {"ron", "call", "pass"}
