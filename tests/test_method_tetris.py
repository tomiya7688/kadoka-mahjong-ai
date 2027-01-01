"""まとまりと隙間の考え方を使う評価の部品（TetrisComponent）と isolated_count のテスト。

設計: 設計書なし（テトリスの「まとまりと隙間」を、孤立牌の枚数として試す部品）
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_tetris import TetrisComponent, isolated_count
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


def test_discarding_isolated_tile_scores_higher():
    # 9p は前後に牌が無い孤立牌。9p を捨てると孤立が 0 になり、2m を捨てる（9p が残る）より高い
    view = _view_with_hand(["2m", "3m", "4m", "9p"], discard_names=["9p", "2m"])
    scores = TetrisComponent().scores(view)
    assert _discard_score(scores, "9p") > _discard_score(scores, "2m")
    assert _discard_score(scores, "9p") == 0.0


def test_discarding_tile_that_breaks_group_scores_lower():
    # 2m・3m・4m のまとまりから 3m を捨てると、2m と 4m が孤立して点数が下がる。
    # 2m を捨てても 3m と 4m はつながったままなので、3m より高い
    view = _view_with_hand(["2m", "3m", "4m"], discard_names=["3m", "2m"])
    scores = TetrisComponent().scores(view)
    assert _discard_score(scores, "3m") < _discard_score(scores, "2m")
    assert _discard_score(scores, "3m") == -2.0


def test_every_legal_discard_gets_a_score():
    # 合法な打牌ごとに、点数（数値）が返る。和了と見送りの行動も扱う
    names = ["1m", "2m", "4m", "5p", "5p", "9s", "1z", "5z"]
    view = _view_with_hand(
        names,
        discard_names=sorted(set(names)),
        extra_legal=[{"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}],
    )
    scores = TetrisComponent().scores(view)
    for name in set(names):
        assert isinstance(_discard_score(scores, name), float)
    assert len(scores) == len(set(names)) + 3
    assert scores[action_key({"type": "tsumo"})] == WIN_SCORE
    assert scores[action_key({"type": "ron"})] == WIN_SCORE
    assert scores[action_key({"type": "pass"})] == 0.0


def test_isolated_count_counts_honors_and_numbers_by_tiles():
    # 字牌は 1 枚でも孤立。数牌は前後が無い種類の枚数を数える（2 枚の 5m は孤立の 2 枚）
    assert isolated_count(_counts_of(["1z"])) == 1
    assert isolated_count(_counts_of(["5m", "5m"])) == 2
    assert isolated_count(_counts_of(["1m", "2m", "3m"])) == 0
    # 色をまたぐ隣は見ない（9m と 1p は隣ではない）
    assert isolated_count(_counts_of(["9m", "1p"])) == 2
