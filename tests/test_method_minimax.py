"""深さ1のミニマックスの評価の部品（MinimaxComponent）のテスト。

設計: docs/features/ai-method-search.md
"""

from dataclasses import replace

import mahjong.method_minimax as method_minimax
from mahjong.components import WIN_SCORE, action_key
from mahjong.method_minimax import MinimaxComponent
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _view_with_legal(legal):
    # 状態ビューの合法な行動だけを指定したものにそろえる
    base = build_view(draw(start_round(21))[0], 0)
    return replace(base, legal=tuple(legal))


def _discard(kind):
    return {"type": "discard", "kind": kind, "riichi": False}


def test_win_actions_score_win_score():
    # ツモ和了とロン和了は WIN_SCORE
    view = _view_with_legal([{"type": "tsumo"}, {"type": "ron"}])
    scores = MinimaxComponent().scores(view)
    assert scores[action_key({"type": "tsumo"})] == WIN_SCORE
    assert scores[action_key({"type": "ron"})] == WIN_SCORE


def test_pass_scores_zero():
    # 見送り（pass）は 0
    view = _view_with_legal([{"type": "pass"}])
    assert MinimaxComponent().scores(view) == {"pass": 0.0}


def test_discard_scores_zero_when_opponent_win_is_unknown():
    # 相手の手牌は見えないので和了を判定できず、打牌は 0（推測しない）
    kinds = [kind_of_name("1m"), kind_of_name("5p"), kind_of_name("9s")]
    view = _view_with_legal([_discard(kind) for kind in kinds])
    scores = MinimaxComponent().scores(view)
    for kind in kinds:
        assert scores[action_key(_discard(kind))] == 0.0


def test_discard_scores_minus_win_score_when_opponent_wins(monkeypatch):
    # 相手が和了できると判定された打牌は -WIN_SCORE、判定されなければ 0
    winning_kind = kind_of_name("5p")
    safe_kind = kind_of_name("1m")
    monkeypatch.setattr(
        method_minimax,
        "_opponent_wins_after_discard",
        lambda view, kind: kind == winning_kind if kind in (winning_kind, safe_kind) else None,
    )
    view = _view_with_legal([_discard(winning_kind), _discard(safe_kind)])
    scores = MinimaxComponent().scores(view)
    assert scores[action_key(_discard(winning_kind))] == -WIN_SCORE
    assert scores[action_key(_discard(safe_kind))] == 0.0


def test_scores_keys_match_legal_actions():
    # 点数の辞書のキーは、合法な行動の識別子と一致する
    legal = [{"type": "pass"}, {"type": "ron"}, _discard(kind_of_name("2m"))]
    view = _view_with_legal(legal)
    scores = MinimaxComponent().scores(view)
    assert set(scores) == {action_key(action) for action in legal}
    assert MinimaxComponent.name == "minimax"
