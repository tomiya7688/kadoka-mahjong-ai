"""手牌の種類数（多様さ）の評価の部品のテスト。

設計: docs/features/ai-method-diversity.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_diversity import DiversityComponent, distinct_kinds_after_discard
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


# 1m を2枚、2m〜9m を1枚ずつ、1p〜4p を1枚ずつ（14枚、異なる種類は 13）
HAND = {
    "1m": 2,
    "2m": 1, "3m": 1, "4m": 1, "5m": 1, "6m": 1, "7m": 1, "8m": 1, "9m": 1,
    "1p": 1, "2p": 1, "3p": 1, "4p": 1,
}


def test_discarding_duplicate_kind_keeps_distinct_count():
    # 同じ種類を複数持つ牌（1m が2枚）を捨てても、残りに1m が残るので種類数は変わらない（13）
    view = _view_with_hand(HAND, ({"type": "discard", "kind": kind_of_name("1m"), "riichi": False},))
    assert distinct_kinds_after_discard(view.own_hand, kind_of_name("1m")) == 13
    scores = DiversityComponent().scores(view)
    assert scores[action_key({"type": "discard", "kind": kind_of_name("1m"), "riichi": False})] == 13.0


def test_discarding_isolated_tile_reduces_distinct_count_by_one():
    # 孤立した牌（2m が1枚）を捨てると、その種類が無くなるので種類数は1減る（12）
    view = _view_with_hand(HAND, ({"type": "discard", "kind": kind_of_name("2m"), "riichi": False},))
    assert distinct_kinds_after_discard(view.own_hand, kind_of_name("2m")) == 12
    scores = DiversityComponent().scores(view)
    assert scores[action_key({"type": "discard", "kind": kind_of_name("2m"), "riichi": False})] == 12.0


def test_duplicate_discard_scores_higher_than_isolated_discard():
    # 種類数が多く残る打牌（重複の1m）は、孤立した打牌（2m）より点数が大きい
    duplicate = {"type": "discard", "kind": kind_of_name("1m"), "riichi": False}
    isolated = {"type": "discard", "kind": kind_of_name("2m"), "riichi": False}
    view = _view_with_hand(HAND, (duplicate, isolated))
    scores = DiversityComponent().scores(view)
    assert scores[action_key(duplicate)] > scores[action_key(isolated)]


def test_win_actions_get_win_score_and_pass_gets_zero():
    # ツモ和了とロン和了は WIN_SCORE、見送りは 0
    view = _view_with_hand(HAND, ({"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}))
    scores = DiversityComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_distinct_count_does_not_modify_own_hand():
    # 種類数の計算は手牌を変えない（比較のための一時的な値だけを使う）
    own = _hand_with(HAND)
    before = tuple(own)
    distinct_kinds_after_discard(own, kind_of_name("1m"))
    assert own == before


def test_diversity_component_name_and_protocol_shape():
    # 部品の名前は diversity で、scores を持つ（Component と同じ形）
    component = DiversityComponent()
    assert component.name == "diversity"
    assert callable(component.scores)
