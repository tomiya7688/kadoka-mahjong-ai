"""トランプの「組の作り方」を使う評価の部品のテスト。

設計: docs/features/ai-method-pairs.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_trump import TrumpComponent, count_groups, groups_after_discard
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


# 1m・2m・3m が2枚ずつ（組は3つ）、4m〜9m と 1p〜4p が1枚ずつ（14枚）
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


def test_discarding_from_pair_breaks_group_and_scores_lower():
    # 組（1m が2枚）を崩す打牌は、残る組が減るので、組に関係ない牌を捨てるより低い
    assert count_groups(_hand_with(HAND)) == 3
    assert groups_after_discard(_hand_with(HAND), kind_of_name("1m")) == 2
    scores = TrumpComponent().scores(
        _view_with_hand(HAND, (_discard("1m"), _discard("4m")))
    )
    assert scores[action_key(_discard("1m"))] == 2.0
    assert scores[action_key(_discard("4m"))] == 3.0
    assert scores[action_key(_discard("1m"))] < scores[action_key(_discard("4m"))]


def test_more_groups_after_discard_scores_higher():
    # 残る組が多い打牌ほど高い点数になる（組を2つ残す打牌より、3つ残す打牌が高い）
    counts = {"1m": 2, "2m": 2, "3m": 2, "4m": 2, "5p": 1, "6p": 1}
    legal = (_discard("1m"), _discard("5p"))
    scores = TrumpComponent().scores(_view_with_hand(counts, legal))
    assert scores[action_key(_discard("5p"))] == 4.0
    assert scores[action_key(_discard("1m"))] == 3.0
    assert scores[action_key(_discard("5p"))] > scores[action_key(_discard("1m"))]


def test_every_legal_discard_gets_a_score():
    # 合法な打牌ごとに、点数が1つずつ返る（キーは打牌の識別子）
    legal = tuple(_discard(name) for name in HAND)
    scores = TrumpComponent().scores(_view_with_hand(HAND, legal))
    assert len(scores) == len(HAND)
    for name in HAND:
        assert action_key(_discard(name)) in scores


def test_win_actions_get_win_score_and_pass_gets_zero():
    # ツモ和了とロン和了は WIN_SCORE、見送りは 0。部品の名前は trump_pair
    view = _view_with_hand(HAND, ({"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}))
    scores = TrumpComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0
    assert TrumpComponent.name == "trump_pair"


def test_group_count_does_not_modify_own_hand():
    # 組の計算は手牌を変えない（比較のための一時的な値だけを使う）
    own = _hand_with(HAND)
    before = tuple(own)
    groups_after_discard(own, kind_of_name("1m"))
    count_groups(own)
    assert own == before
