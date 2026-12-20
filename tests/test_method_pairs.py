"""対子（同じ牌が2枚以上ある種類の数）を残す評価の部品のテスト。

設計: docs/features/ai-method-pairs.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_pairs import PairsComponent, count_pairs, pairs_after_discard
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


# 1m を2枚、2m と 3m を2枚ずつ、4m〜9m と 1p〜4p を1枚ずつ（14枚、対子は 1m・2m・3m の3種類）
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


def test_count_pairs_counts_kinds_with_two_or_more_copies():
    # 2枚以上ある種類の数を数える（3枚でも対子は1つ）
    assert count_pairs(_hand_with(HAND)) == 3
    assert count_pairs(_hand_with({"1m": 3, "2m": 4, "3m": 1})) == 2


def test_discarding_from_pair_reduces_pair_count_by_one():
    # 対子（1m が2枚）の一方を捨てると、対子が1つ減る（3 → 2）
    assert pairs_after_discard(_hand_with(HAND), kind_of_name("1m")) == 2
    scores = PairsComponent().scores(_view_with_hand(HAND, (_discard("1m"),)))
    assert scores[action_key(_discard("1m"))] == -1.0


def test_discarding_single_tile_keeps_pair_count():
    # 対子に関係ない単独の牌（4m）を捨てても、対子の数は変わらない（点数 0）
    scores = PairsComponent().scores(_view_with_hand(HAND, (_discard("4m"),)))
    assert scores[action_key(_discard("4m"))] == 0.0


def test_discarding_from_triple_keeps_pair_count():
    # 3枚ある種類から1枚捨てても、まだ2枚残るので対子の数は変わらない（点数 0）
    counts = {"1m": 3, "2m": 2, "5p": 1}
    assert pairs_after_discard(_hand_with(counts), kind_of_name("1m")) == 2
    scores = PairsComponent().scores(_view_with_hand(counts, (_discard("1m"),)))
    assert scores[action_key(_discard("1m"))] == 0.0


def test_win_actions_get_win_score_and_pass_gets_zero():
    # ツモ和了とロン和了は WIN_SCORE、見送りは 0
    view = _view_with_hand(HAND, ({"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}))
    scores = PairsComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_pair_count_does_not_modify_own_hand():
    # 対子の計算は手牌を変えない（比較のための一時的な値だけを使う）
    own = _hand_with(HAND)
    before = tuple(own)
    pairs_after_discard(own, kind_of_name("1m"))
    count_pairs(own)
    assert own == before


def test_pairs_component_name_and_registry_entry():
    # 部品の名前は pairs で、拡張の登録に入る。既定の COMPONENTS には入らない
    from mahjong.components import COMPONENTS

    component = PairsComponent()
    assert component.name == "pairs"
    assert callable(component.scores)
    assert EXTENDED_COMPONENTS["pairs"].name == "pairs"
    assert "pairs" not in COMPONENTS
