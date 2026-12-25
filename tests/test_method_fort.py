"""玉の囲い（孤立していない牌の枚数）に基づく評価の部品（FortComponent）のテスト。

設計: docs/features/ai-method-fort.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_fort import FortComponent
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


def _view_with_hand(counts: dict[str, int], legal: tuple):
    # 実際の局面の視点を作り、手牌と合法手だけを差し替える
    base = build_view(draw(start_round(21))[0], 0)
    return replace(base, own_hand=_hand_with(counts), legal=legal)


def _discard(name: str) -> dict:
    # 打牌の行動の辞書（テスト用の補助）
    return {"type": "discard", "kind": kind_of_name(name), "riichi": False}


def test_discarding_isolated_tile_scores_higher_than_connected_tile():
    # 孤立した 9p（隣も同じ牌も無い）を切る点は 0、連なる 2m を切る点は負で、9p の方が高い
    hand = {
        "2m": 1,
        "3m": 1,
        "4m": 1,
        "9p": 1,
        "1z": 1,
        "7s": 1,
        "8s": 1,
        "9s": 1,
        "2p": 1,
        "3p": 1,
        "4p": 1,
        "5p": 1,
        "6p": 1,
        "7p": 1,
    }
    view = _view_with_hand(
        hand, tuple(_discard(name) for name in ("9p", "2m", "3m"))
    )
    scores = FortComponent().scores(view)
    assert scores[action_key(_discard("9p"))] == 0.0
    assert scores[action_key(_discard("2m"))] < 0.0
    assert scores[action_key(_discard("3m"))] < 0.0
    assert scores[action_key(_discard("9p"))] > scores[action_key(_discard("2m"))]


def test_same_input_gives_same_scores():
    # 同じ入力（同じ手牌と合法手）なら、何度呼んでも同じ結果になる
    view = _view_with_hand(
        {"1m": 2, "2m": 1, "5p": 1, "1z": 1},
        tuple(_discard(name) for name in ("1m", "2m", "5p", "1z")),
    )
    first = FortComponent().scores(view)
    second = FortComponent().scores(view)
    assert first == second
    # 元の手牌は変わらない（捨てた後の写しだけを使う）
    assert view.own_hand == _hand_with({"1m": 2, "2m": 1, "5p": 1, "1z": 1})


def test_empty_legal_gives_empty_dict():
    # 合法な行動が無ければ、空の辞書を返す
    view = _view_with_hand({"1m": 1}, ())
    assert FortComponent().scores(view) == {}


def test_win_actions_score_win_score_and_pass_scores_zero():
    # ツモ和了とロン和了は WIN_SCORE、pass は 0
    view = _view_with_hand(
        {"1m": 1},
        ({"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}),
    )
    scores = FortComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_fort_is_registered_as_extended_component_only():
    # EXTENDED_COMPONENTS に fort が入り、名前は fort
    assert "fort" in EXTENDED_COMPONENTS
    assert EXTENDED_COMPONENTS["fort"].name == "fort"
