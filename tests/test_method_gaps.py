"""穴と高さの考え方を使う評価の部品（GapsComponent）と board_score のテスト。

設計: 設計書なし（テトリスの穴と孤立牌の評価を、手牌の形の点数として試す部品）
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_gaps import (
    GAP_PENALTY,
    ISOLATED_PENALTY,
    GapsComponent,
    board_score,
)
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _counts_of(names):
    # 牌の名前（例 "1m"）の列を、34 種類の枚数の列にする
    counts = [0] * 34
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


def _view_with_hand(names, discard_names=(), extra_legal=()):
    # 手牌（枚数の列）と、打牌・和了などの合法な行動を持つ状態ビューを作る
    base = build_view(draw(start_round(21))[0], 0)
    legal = [
        {"type": "discard", "kind": kind_of_name(name), "riichi": False}
        for name in discard_names
    ]
    legal.extend(extra_legal)
    return replace(base, own_hand=tuple(_counts_of(names)), legal=tuple(legal))


def _discard_score(scores, name):
    return scores[
        action_key({"type": "discard", "kind": kind_of_name(name), "riichi": False})
    ]


def test_hand_with_hole_scores_lower_than_hand_without_hole():
    # 2m が抜けて 1m と 3m がある手（穴が 1 つ）は、1m〜3m が続く手より低い
    with_hole = board_score(_counts_of(["1m", "3m"]))
    without_hole = board_score(_counts_of(["1m", "2m", "3m"]))
    assert with_hole < without_hole
    assert with_hole == -GAP_PENALTY - 2 * ISOLATED_PENALTY
    assert without_hole == 0.0


def test_end_tile_gap_is_not_counted_as_hole():
    # 1m が 0 枚で 2m が 1 枚だけの手では、1m は端なので穴に数えない（孤立も 2m 側の 1 つだけ）
    score = board_score(_counts_of(["2m"]))
    assert score == -ISOLATED_PENALTY


def test_discard_that_creates_isolation_and_hole_scores_lower():
    # 2m・3m・4m から 3m を捨てると、3m が穴になり、2m と 4m が孤立する（点数が下がる）
    view = _view_with_hand(["2m", "3m", "4m"], discard_names=["3m", "2m"])
    scores = GapsComponent().scores(view)
    assert _discard_score(scores, "3m") < _discard_score(scores, "2m")
    assert _discard_score(scores, "3m") < 0


def test_discard_that_removes_isolated_tile_scores_higher():
    # 孤立している 9p を捨てると、孤立が減るので点数は上がる（0 より大きい）
    view = _view_with_hand(["2m", "3m", "4m", "9p"], discard_names=["9p"])
    scores = GapsComponent().scores(view)
    assert _discard_score(scores, "9p") > 0


def test_win_actions_score_win_score_and_pass_scores_zero():
    # ツモ和了とロン和了は WIN_SCORE、pass は 0
    view = _view_with_hand(
        ["1m", "2m", "3m"],
        extra_legal=[{"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}],
    )
    scores = GapsComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_honor_tiles_are_not_counted_as_gaps_or_isolated():
    # 字牌（東・白など）だけの手は、穴にも孤立にも数えない（点数は 0）
    names = ["1z", "5z", "7z", "3z"]
    assert board_score(_counts_of(names)) == 0.0
    view = _view_with_hand(names, discard_names=["1z", "7z"])
    scores = GapsComponent().scores(view)
    assert _discard_score(scores, "1z") == 0.0
    assert _discard_score(scores, "7z") == 0.0


def test_gap_does_not_cross_suits():
    # 萬子の 9m と筒子の 1p は隣り合わないので、穴も孤立も数えない（色をまたがない）
    assert board_score(_counts_of(["9m", "1p"])) == -2 * ISOLATED_PENALTY
