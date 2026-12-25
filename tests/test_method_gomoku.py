"""五目並べの連なりに基づく評価の部品（GomokuComponent）と line_score のテスト。

設計: src/mahjong/method_gomoku.py の JSON 風コメントを参照（設計書は別の作業で作る）
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_gomoku import GomokuComponent, line_score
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


def test_discard_breaking_a_line_scores_lower():
    # 2m・3m・4m の連なりの真ん中の 3m を捨てると連なりが切れて低くなる。
    # 連なりに関係ない 8p を捨てた場合（連なりは残る）より低い
    names = ["2m", "3m", "4m", "8p"]
    legal = [_discard("3m"), _discard("8p")]
    scores = GomokuComponent().scores(_view(names, legal))
    assert scores[_key("3m")] < scores[_key("8p")]


def test_longer_line_scores_higher_than_shorter_line():
    # 連なりが長いほど強い（4 種の連なりは 3 種、3 種は 2 種より高い）
    four = line_score(_counts(["2m", "3m", "4m", "5m"]))
    three = line_score(_counts(["2m", "3m", "4m"]))
    two = line_score(_counts(["2m", "3m"]))
    assert four > three > two > 0.0


def test_every_legal_discard_gets_a_score():
    # 合法な打牌ごとに値が返る（打牌以外の pass も 0 で含まれる）
    names = ["2m", "3m", "4m", "8p", "5z"]
    legal = [_discard(name) for name in ("2m", "3m", "4m", "8p", "5z")] + [
        {"type": "pass"}
    ]
    scores = GomokuComponent().scores(_view(names, legal))
    assert set(scores) == {_key(name) for name in ("2m", "3m", "4m", "8p", "5z")} | {
        "pass"
    }
    assert scores["pass"] == 0.0


def test_win_actions_score_win_score():
    # 和了（tsumo、ron）は WIN_SCORE を点数にする
    legal = [{"type": "tsumo"}, {"type": "ron"}]
    scores = GomokuComponent().scores(_view(["2m", "3m", "4m"], legal))
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE


def test_honor_and_isolated_tiles_do_not_form_lines():
    # 字牌は連なりに入れない。同じ色でも隣り合わない 2m と 4m は連なりにならない
    assert line_score(_counts(["1z", "2z", "5z"])) == 0.0
    assert line_score(_counts(["2m", "4m"])) == 2.0


def test_component_name_is_gomoku_line():
    # 部品の名前は gomoku_line
    assert GomokuComponent.name == "gomoku_line"
