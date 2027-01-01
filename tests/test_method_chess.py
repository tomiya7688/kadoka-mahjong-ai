"""チェスの駒の価値に基づく手牌の評価の部品のテスト。

設計: src/mahjong/method_chess.py（チェスの駒の価値を応用した評価の部品）
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_chess import CHESS_VALUE, ChessComponent, hand_value, value_after_discard
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _hand_with(counts: dict[str, int]) -> tuple:
    # 牌の名前と枚数の辞書から、長さ34の手牌の枚数を作る（テスト用の補助）
    own = [0] * 34
    for name, copies in counts.items():
        own[kind_of_name(name)] = copies
    return tuple(own)


def _view_with_hand(counts: dict[str, int], legal: tuple):
    # 実際の局面の視点を作り、手牌と合法手だけを差し替える
    base = build_view(draw(start_round(21))[0], 0)
    return replace(base, own_hand=_hand_with(counts), legal=legal)


def _discard(name: str) -> dict:
    # 打牌の行動の辞書（テスト用の補助）
    return {"type": "discard", "kind": kind_of_name(name), "riichi": False}


# 中張（5m）と端（1m）と字牌（東）を含む14枚の手（テスト用）
HAND = {
    "1m": 1,
    "2m": 1,
    "3m": 1,
    "4m": 1,
    "5m": 1,
    "6m": 1,
    "7m": 1,
    "8m": 1,
    "9m": 1,
    "1p": 1,
    "2p": 1,
    "3p": 1,
    "1s": 1,
    "1z": 1,
}


def test_discarding_middle_tile_scores_lower_than_discarding_honor():
    # 中張（5m）を捨てると手牌の価値の合計が下がるので、字牌（東）を捨てる方が高い
    component = ChessComponent()
    legal = (_discard("5m"), _discard("1z"))
    view = _view_with_hand(HAND, legal)
    scores = component.scores(view)
    assert scores[action_key(_discard("5m"))] < scores[action_key(_discard("1z"))]


def test_discarding_honor_scores_higher_than_discarding_middle_in_value_sum():
    # 駒の価値の合計で比べても、字牌を捨てた後の方が中張を捨てた後より大きい
    own = _hand_with(HAND)
    assert value_after_discard(own, kind_of_name("1z")) > value_after_discard(own, kind_of_name("5m"))
    assert CHESS_VALUE[kind_of_name("5m")] > CHESS_VALUE[kind_of_name("1z")]


def test_every_legal_discard_gets_a_score_and_win_is_large():
    # 合法な打牌ごとに点数が返り、和了は大きな定数になる
    component = ChessComponent()
    discards = [_discard(name) for name in HAND]
    legal = tuple(discards) + ({"type": "tsumo"}, {"type": "pass"})
    view = _view_with_hand(HAND, legal)
    scores = component.scores(view)
    for action in discards:
        assert action_key(action) in scores
    assert len(scores) == len(legal)
    assert scores[action_key({"type": "tsumo"})] == WIN_SCORE
    assert scores[action_key({"type": "pass"})] == 0.0


def test_hand_value_sums_tile_values_and_component_name_is_fixed():
    # 手牌の駒の価値の合計と、部品の名前を確かめる
    own = _hand_with({"4m": 2, "1z": 1})
    assert hand_value(own) == 2 * CHESS_VALUE[kind_of_name("4m")] + CHESS_VALUE[kind_of_name("1z")]
    assert ChessComponent.name == "chess_value"
