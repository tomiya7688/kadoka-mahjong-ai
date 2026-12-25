"""UNO の「同じ種類を揃えて手札を減らす」考え方の評価の部品のテスト。

設計: docs/features/ai-method-uno.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_uno import UnoComponent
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


# 1m を2枚、2m と 3m を2枚ずつ、4m〜9m と 1p〜4p を1枚ずつ（14枚、同じ種類が2枚以上ある種類は 3 種類）
HAND = {
    "1m": 2,
    "2m": 2,
    "3m": 2,
    "4m": 1,
    "5m": 1,
    "6m": 1,
    "7m": 1,
    "8m": 1,
    "9m": 1,
    "1p": 1,
    "2p": 1,
    "3p": 1,
    "4p": 1,
}


def test_isolated_tile_discard_scores_higher_than_matched_tile_discard():
    # 孤立した牌（4m）を切る打牌の点数は 0、揃った組（1m）の一方を切る打牌は -1 で、孤立した牌の方が高い
    scores = UnoComponent().scores(
        _view_with_hand(HAND, (_discard("1m"), _discard("4m")))
    )
    assert scores[action_key(_discard("4m"))] == 0.0
    assert scores[action_key(_discard("1m"))] == -1.0
    assert scores[action_key(_discard("4m"))] > scores[action_key(_discard("1m"))]


def test_same_input_gives_same_scores():
    # 同じ入力（同じ視点と合法手）なら、何度呼んでも同じ結果になる
    view = _view_with_hand(HAND, (_discard("1m"), _discard("4m"), {"type": "pass"}))
    component = UnoComponent()
    assert component.scores(view) == component.scores(view)


def test_empty_legal_actions_give_empty_scores():
    # 合法な行動が無ければ、点数は空の辞書になる
    assert UnoComponent().scores(_view_with_hand(HAND, ())) == {}


def test_win_actions_get_win_score_and_pass_gets_zero():
    # ツモ和了とロン和了は WIN_SCORE、見送りは 0
    view = _view_with_hand(HAND, ({"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}))
    scores = UnoComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_component_name_is_uno():
    # 部品の名前は uno
    assert UnoComponent().name == "uno"
