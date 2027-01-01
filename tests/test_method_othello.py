"""オセロの「角と辺の安定性」に基づく評価の部品（OthelloComponent）のテスト。

設計: docs/features/ai-components.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_othello import OthelloComponent
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _discard(name: str) -> dict:
    # 打牌の行動の辞書（テスト用の補助）
    return {"type": "discard", "kind": kind_of_name(name), "riichi": False}


def _view(hand_names, legal):
    # 手牌と合法手を差し替えた状態ビューを作る（席は 0）
    base = build_view(draw(start_round(21))[0], 0)
    own = [0] * 34
    for name in hand_names:
        own[kind_of_name(name)] += 1
    return replace(base, own_hand=tuple(own), legal=tuple(legal))


def _score(scores, name):
    return scores[action_key(_discard(name))]


def test_terminal_discard_scores_higher_than_middle():
    # 端牌（1m）は安定した牌なので、中張牌（5p）を切る候補より点が高い
    view = _view(["1m", "5p"], [_discard("1m"), _discard("5p")])
    scores = OthelloComponent().scores(view)
    assert _score(scores, "1m") > _score(scores, "5p")
    assert _score(scores, "5p") == 0.0


def test_honor_tile_discard_is_scored():
    # 字牌（1z）も安定した牌として評価される（点数が 0 より大きい）
    view = _view(["1z", "5p"], [_discard("1z"), _discard("5p")])
    scores = OthelloComponent().scores(view)
    assert _score(scores, "1z") > 0.0
    assert _score(scores, "1z") > _score(scores, "5p")


def test_every_legal_discard_gets_a_score():
    # 合法な打牌ごとに、点数が1つずつ返る（行動の識別子が揃う）
    legal = [_discard("1m"), _discard("9p"), _discard("5s"), _discard("2z")]
    view = _view(["1m", "9p", "5s", "2z"], legal)
    scores = OthelloComponent().scores(view)
    assert set(scores) == {action_key(action) for action in legal}
    assert len(scores) == len(legal)
    # 和了と見送りは、固定の点数にする
    view = _view(["1m"], [{"type": "tsumo"}, {"type": "pass"}])
    scores = OthelloComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["pass"] == 0.0
