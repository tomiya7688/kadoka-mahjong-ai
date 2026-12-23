"""可動性（動ける先の数）に基づく評価の部品のテスト。

設計: docs/features/ai-method-mobility.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_mobility import (
    MobilityComponent,
    count_mobility,
    mobility_after_discard,
)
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


# 4m と 5m の搭子（隣の数牌）と、組み合わせに関係ない 1p・7s を持つ手
TATSU_HAND = {"4m": 1, "5m": 1, "1p": 1, "7s": 1}


def test_discarding_isolated_tile_keeps_tatsu_and_scores_higher():
    # 搭子（4m・5m）を崩さない 1p を捨てる方が、搭子を崩す 4m を捨てるより点が高い
    legal = (_discard("1p"), _discard("4m"))
    scores = MobilityComponent().scores(_view_with_hand(TATSU_HAND, legal))
    assert scores[action_key(_discard("1p"))] == 0.0
    assert scores[action_key(_discard("4m"))] == -1.0
    assert scores[action_key(_discard("1p"))] > scores[action_key(_discard("4m"))]


def test_same_input_gives_same_result():
    # 同じ入力（同じ視点）なら、何度求めても同じ結果になる
    legal = (_discard("1p"), _discard("4m"), {"type": "pass"})
    view = _view_with_hand(TATSU_HAND, legal)
    first = MobilityComponent().scores(view)
    second = MobilityComponent().scores(view)
    assert first == second
    assert count_mobility(_hand_with(TATSU_HAND)) == count_mobility(
        _hand_with(TATSU_HAND)
    )
    assert mobility_after_discard(_hand_with(TATSU_HAND), kind_of_name("4m")) == 0


def test_empty_legal_gives_empty_scores():
    # 合法な行動が無ければ、点数は空の辞書になる
    scores = MobilityComponent().scores(_view_with_hand(TATSU_HAND, ()))
    assert scores == {}


def test_win_actions_get_win_score_and_pass_gets_zero():
    # ツモ和了とロン和了は WIN_SCORE、見送りは 0
    legal = ({"type": "tsumo"}, {"type": "ron"}, {"type": "pass"})
    scores = MobilityComponent().scores(_view_with_hand(TATSU_HAND, legal))
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_discarding_one_of_a_pair_lowers_mobility():
    # 対子（1m が2枚）の一方を捨てると、対子の候補が1つ減る（点数 -1）
    counts = {"1m": 2, "5p": 1}
    scores = MobilityComponent().scores(
        _view_with_hand(counts, (_discard("1m"), _discard("5p")))
    )
    assert scores[action_key(_discard("1m"))] == -1.0
    assert scores[action_key(_discard("5p"))] == 0.0


def test_mobility_does_not_modify_own_hand():
    # 可動性の計算は手牌を変えない（比較のための一時的な列だけを使う）
    own = _hand_with(TATSU_HAND)
    before = tuple(own)
    mobility_after_discard(own, kind_of_name("4m"))
    count_mobility(own)
    assert own == before
