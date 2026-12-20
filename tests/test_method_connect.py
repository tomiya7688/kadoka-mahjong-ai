"""役の形（面子・対子・搭子の塊）の伸びに基づく評価の部品（ConnectComponent）のテスト。

設計: docs/features/ai-components.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_connect import ConnectComponent
from mahjong.reference import draw, start_round
from mahjong.registry import EXTENDED_COMPONENTS
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _hand_with(counts: dict[str, int]) -> tuple:
    # 牌の名前と枚数の辞書から、長さ34の手牌の枚数を作る（テスト用の補助）
    own = [0] * 34
    for name, copies in counts.items():
        own[kind_of_name(name)] = copies
    return tuple(own)


def _view_with(counts: dict[str, int], discard_names: list[str], extra_legal=()):
    # 指定した手牌と、打牌の合法手を持つ状態ビューを作る（席は 0）
    base = build_view(draw(start_round(21))[0], 0)
    legal = [
        {"type": "discard", "kind": kind_of_name(name), "riichi": False}
        for name in discard_names
    ]
    legal.extend(extra_legal)
    return replace(base, own_hand=_hand_with(counts), legal=tuple(legal))


def _discard_score(scores, name):
    return scores[
        action_key({"type": "discard", "kind": kind_of_name(name), "riichi": False})
    ]


def test_discard_that_keeps_growing_shape_scores_higher():
    # 1m は 2m との順子の搭子を作っていて、切ると塊が 1 減る。
    # 9s と 1z は孤立していて、切っても塊は減らない（増減 0）ので、1m より高い
    counts = {"1m": 1, "2m": 1, "5p": 1, "6p": 1, "9s": 1, "1z": 1}
    view = _view_with(counts, ["1m", "9s", "1z"])
    scores = ConnectComponent().scores(view)
    assert _discard_score(scores, "9s") > _discard_score(scores, "1m")
    assert _discard_score(scores, "9s") == _discard_score(scores, "1z")


def test_same_input_gives_same_result():
    # 同じ入力（同じ状態ビュー）なら、何度呼んでも同じ点数になる
    counts = {"1m": 2, "2m": 1, "3m": 1, "5p": 1, "6p": 1, "7s": 1, "1z": 1}
    view = _view_with(counts, ["1m", "2m", "5p", "7s", "1z"])
    component = ConnectComponent()
    first = component.scores(view)
    second = component.scores(view)
    assert first == second
    assert component.name == "connect"


def test_empty_candidates_do_not_raise():
    # 合法な打牌が無い（見送りだけ、または合法な行動が空）でも例外にならない
    counts = {"1m": 1, "2m": 1}
    empty_view = _view_with(counts, [])
    assert ConnectComponent().scores(empty_view) == {}
    pass_view = _view_with(counts, [], extra_legal=({"type": "pass"},))
    assert ConnectComponent().scores(pass_view) == {"pass": 0.0}


def test_win_actions_get_win_score_and_registry_has_connect():
    # 和了は大きな定数の点数になり、拡張の登録に connect が入っている
    view = _view_with({"1m": 1}, [], extra_legal=({"type": "tsumo"},))
    assert ConnectComponent().scores(view) == {"tsumo": WIN_SCORE}
    assert isinstance(EXTENDED_COMPONENTS["connect"], ConnectComponent)
