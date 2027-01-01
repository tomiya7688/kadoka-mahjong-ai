"""αβ法の部品（AlphaBetaComponent と alphabeta）のテスト。

設計: docs/features/ai-method-search.md
深さ 1〜2 で minimax と同じ値になること、枝刈りでノード数が減ること、
合法な打牌ごとに有限の点数が返ることを確かめる。
"""

import math
import random

from mahjong.components import action_key
from mahjong.method_alphabeta import AlphaBetaComponent, SearchCounter, alphabeta, minimax
from mahjong.method_minimax import MinimaxComponent
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view


def _random_tree(rng: random.Random, depth: int, branching: int):
    # 葉は整数の評価値、節は子の列（テスト用の補助）
    if depth == 0:
        return rng.randint(-100, 100)
    return [_random_tree(rng, depth - 1, branching) for _ in range(branching)]


def _children(node):
    # 節から子の列を返す（葉は空）
    return node if isinstance(node, list) else ()


def _value(node):
    # 葉の値を返す（テスト用の補助）
    return float(node)


def test_alphabeta_matches_minimax_at_depth_1_to_3():
    # 全窓（alpha=-inf, beta=+inf）の時、深さ 1〜3 のランダムな木で α-β の値が minimax の値と一致する
    rng = random.Random(7)
    for depth in (1, 2, 3):
        for _ in range(30):
            tree = _random_tree(rng, depth, 3)
            expected = minimax(tree, depth, True, _children, _value, SearchCounter())
            actual = alphabeta(
                tree, depth, -math.inf, math.inf, True, _children, _value, SearchCounter()
            )
            assert actual == expected


def test_narrow_window_returns_value_outside_window():
    # 窓付きの内部関数の性質: alpha=-inf, beta=0、子の値 [5, 10] のとき、
    # fail-soft で窓の外の値 5（beta=0 より大きい）を返す。minimax の 10 とは一致しない
    tree = [5, 10]
    narrow = alphabeta(tree, 1, -math.inf, 0.0, True, _children, _value, SearchCounter())
    full = minimax(tree, 1, True, _children, _value, SearchCounter())
    assert full == 10.0
    assert narrow == 5.0
    assert narrow > 0.0
    assert narrow != full


def test_full_window_on_same_tree_matches_minimax():
    # 同じ木 [5, 10] を全窓で呼ぶと、minimax と同じ 10 になる
    tree = [5, 10]
    full_window = alphabeta(tree, 1, -math.inf, math.inf, True, _children, _value, SearchCounter())
    assert full_window == minimax(tree, 1, True, _children, _value, SearchCounter()) == 10.0


def test_alphabeta_visits_no_more_nodes_than_minimax_and_prunes():
    # 枝刈りにより訪れるノード数は minimax 以下になり、この木では実際に減る
    rng = random.Random(11)
    fewer_seen = False
    for _ in range(20):
        tree = _random_tree(rng, 2, 4)
        minimax_counter = SearchCounter()
        minimax(tree, 2, True, _children, _value, minimax_counter)
        alpha_counter = SearchCounter()
        alphabeta(tree, 2, -math.inf, math.inf, True, _children, _value, alpha_counter)
        assert alpha_counter.nodes <= minimax_counter.nodes
        if alpha_counter.nodes < minimax_counter.nodes:
            fewer_seen = True
    assert fewer_seen


def test_component_scores_every_legal_discard_with_finite_values():
    # 深さ 1 の部品は、合法な打牌ごとに有限の点数を返し、キーは合法な行動と一致する
    state = draw(start_round(21))[0]
    view = build_view(state, 0)
    component = AlphaBetaComponent()
    assert component.name == "alphabeta"
    scores = component.scores(view)
    expected_keys = {action_key(action) for action in view.legal}
    assert set(scores) == expected_keys
    discard_keys = {action_key(action) for action in view.legal if action["type"] == "discard"}
    assert discard_keys
    for key in discard_keys:
        assert math.isfinite(scores[key])


def test_component_matches_minimax_at_depth_1():
    # 深さ 1 の部品の点数は、同じ評価の MinimaxComponent の点数と一致する
    state = draw(start_round(21))[0]
    view = build_view(state, 0)
    assert AlphaBetaComponent(depth=1).scores(view) == MinimaxComponent().scores(view)


def test_component_rejects_invalid_depth():
    # 深さ 0 は ValueError、深さ 2 は未対応として NotImplementedError になる
    try:
        AlphaBetaComponent(depth=0)
    except ValueError:
        pass
    else:
        raise AssertionError("depth=0 で ValueError が出ていない")
    try:
        AlphaBetaComponent(depth=2)
    except NotImplementedError:
        pass
    else:
        raise AssertionError("depth=2 で NotImplementedError が出ていない")
