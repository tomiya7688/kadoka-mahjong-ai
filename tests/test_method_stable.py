"""確定石（公開されて安全に残る牌）の考え方に基づく評価の部品（StableComponent）のテスト。

設計: docs/features/ai-components.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_stable import StableComponent
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _discard(name: str) -> dict:
    # 打牌の行動の辞書（テスト用の補助）
    return {"type": "discard", "kind": kind_of_name(name), "riichi": False}


def _view(hand_names, legal, discards=((), (), (), ()), remaining_zero=()):
    # 手牌、合法手、捨て牌、残り枚数が 0 の種類を差し替えた状態ビューを作る（席は 0）
    base = build_view(draw(start_round(21))[0], 0)
    own = [0] * 34
    for name in hand_names:
        own[kind_of_name(name)] += 1
    remaining = [4] * 34
    for name in remaining_zero:
        remaining[kind_of_name(name)] = 0
    return replace(
        base,
        own_hand=tuple(own),
        discards=tuple(tuple(kind_of_name(name) for name in row) for row in discards),
        remaining=tuple(remaining),
        legal=tuple(legal),
    )


def _score(scores, name):
    return scores[action_key(_discard(name))]


def test_safe_tile_discard_scores_higher_than_unsafe():
    # 1m は公開されて残りが 0 の安全な牌。5p は安全でないので、1m を切る候補の点が高い
    view = _view(
        ["1m", "5p"],
        [_discard("1m"), _discard("5p")],
        discards=(("1m",), (), (), ()),
        remaining_zero=("1m",),
    )
    scores = StableComponent().scores(view)
    assert _score(scores, "1m") > _score(scores, "5p")
    assert _score(scores, "1m") == 1.0
    assert _score(scores, "5p") == 0.0


def test_same_input_gives_same_scores():
    # 同じ入力なら、何度呼んでも同じ結果になる
    view = _view(
        ["1m", "2m", "5p"],
        [_discard("1m"), _discard("2m"), _discard("5p")],
        discards=(("2m",), ("5p",), (), ()),
        remaining_zero=("2m",),
    )
    component = StableComponent()
    assert component.scores(view) == component.scores(view)


def test_empty_legal_returns_empty_scores():
    # 合法な行動が無くても例外にならず、空の辞書を返す
    view = _view(["1m"], [])
    assert StableComponent().scores(view) == {}


def test_win_and_pass_actions_get_fixed_scores():
    # 和了は WIN_SCORE、見送り（pass）は 0 を点数にする
    view = _view(
        ["1m"],
        [{"type": "tsumo"}, {"type": "pass"}, _discard("1m")],
        discards=(("1m",), (), (), ()),
        remaining_zero=("1m",),
    )
    scores = StableComponent().scores(view)
    assert scores[action_key({"type": "tsumo"})] == WIN_SCORE
    assert scores[action_key({"type": "pass"})] == 0.0
