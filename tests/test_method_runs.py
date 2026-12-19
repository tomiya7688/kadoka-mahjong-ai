"""連なりの長さに基づく評価の部品（RunsComponent）と run_score のテスト。

設計: src/mahjong/method_runs.py の JSON 風コメントを参照（設計書は別の作業で作る）
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_runs import RunsComponent, run_score
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _counts(names):
    # 牌の名前（例: "2m"）の列から、34種類の枚数の列を作る
    counts = [0] * 34
    for name in names:
        counts[kind_of_name(name)] += 1
    return counts


def _view(names, legal):
    # 手牌（名前の列）と合法な行動を指定した状態ビューを作る
    base = build_view(draw(start_round(21))[0], 0)
    return replace(base, own_hand=tuple(_counts(names)), legal=tuple(legal))


def _discard(name):
    return {"type": "discard", "kind": kind_of_name(name), "riichi": False}


def _key(name):
    return action_key(_discard(name))


def test_same_colour_run_scores_higher_than_scattered_tiles():
    # 2m・3m・4m（連なり）は、同じ枚数で離れている 2m・5m・8p より高い
    run = _counts(["2m", "3m", "4m"])
    scattered = _counts(["2m", "5m", "8p"])
    assert run_score(run) > run_score(scattered)


def test_longer_run_scores_higher_than_shorter_run():
    # 連なりが長いほど重みが大きい（3 種の連なりは 2 種の連なりより高い）
    assert run_score(_counts(["2m", "3m", "4m"])) > run_score(_counts(["2m", "3m"]))


def test_run_score_ignores_honor_tiles():
    # 字牌は連なりに入れない（東・南・白は点数に影響しない）
    assert run_score(_counts(["1z", "2z", "5z"])) == 0.0
    assert run_score(_counts(["1z", "2z", "5z", "2m"])) == run_score(_counts(["2m"]))


def test_different_colours_do_not_link():
    # 萬子の 8m と筒子の 1p は、色が違うので連なりにならない
    assert run_score(_counts(["8m", "1p"])) == 0.0


def test_gap_of_two_links_tiles_of_same_colour():
    # 差が2（隔て）の 2m と 4m は同じ連なり。差が3の 2m と 5m は別の連なり
    assert run_score(_counts(["2m", "4m"])) > 0.0
    assert run_score(_counts(["2m", "5m"])) == 0.0


def test_discard_breaking_a_run_scores_lower():
    # 2m・3m・4m の連なりで、どの一枚を捨てても連なりが壊れて点数が下がる
    names = ["2m", "3m", "4m", "1z"]
    legal = [_discard(name) for name in ("2m", "3m", "4m")]
    scores = RunsComponent().scores(_view(names, legal))
    for name in ("2m", "3m", "4m"):
        assert scores[_key(name)] < 0.0


def test_discard_of_isolated_tile_scores_zero():
    # 連なりに関係ない孤立した 8p を捨てても点数は変わらない（0）
    names = ["2m", "3m", "4m", "8p"]
    scores = RunsComponent().scores(_view(names, [_discard("8p")]))
    assert scores[_key("8p")] == 0.0


def test_discard_of_duplicate_tile_scores_zero():
    # 2m が 2 枚あるとき、1 枚捨てても連なりの種類は変わらないので 0
    names = ["2m", "2m", "3m", "4m"]
    scores = RunsComponent().scores(_view(names, [_discard("2m")]))
    assert scores[_key("2m")] == 0.0


def test_honor_discard_scores_zero():
    # 字牌の打牌は連なりに影響しないので 0
    names = ["2m", "3m", "4m", "5z"]
    scores = RunsComponent().scores(_view(names, [_discard("5z")]))
    assert scores[_key("5z")] == 0.0


def test_tsumo_and_ron_score_win_score_and_pass_scores_zero():
    # 和了（tsumo、ron）は WIN_SCORE、pass は 0
    legal = [{"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}]
    scores = RunsComponent().scores(_view(["2m", "3m", "4m"], legal))
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_component_name_is_runs():
    # 部品の名前は runs
    assert RunsComponent.name == "runs"
