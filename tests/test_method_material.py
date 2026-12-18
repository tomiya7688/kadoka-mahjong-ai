"""駒価値に基づく評価の部品（MaterialComponent）のテスト。

設計: docs/features/ai-method-material.md
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_material import MaterialComponent, piece_value
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _view_with_discards(kinds, **changes):
    # 状態ビューの打牌の行動を、指定した牌の種類だけにそろえる（ドラ表示牌と風は既定で空・東にする）
    base = build_view(draw(start_round(21))[0], 0)
    legal = tuple({"type": "discard", "kind": kind, "riichi": False} for kind in kinds)
    defaults = {"dora_indicators": (), "round_wind": 0, "seat_wind": 0}
    defaults.update(changes)
    return replace(base, legal=legal, **defaults)


def _score(scores, kind):
    return scores[action_key({"type": "discard", "kind": kind, "riichi": False})]


def test_yakuhai_discard_has_lower_score_than_middle_tile():
    # 役牌（白、5z）を捨てる点数は、中張牌（5m）を捨てる点数より小さい（負の値が大きい）
    view = _view_with_discards([kind_of_name("5m"), kind_of_name("5z")])
    scores = MaterialComponent().scores(view)
    assert _score(scores, kind_of_name("5z")) < _score(scores, kind_of_name("5m"))
    assert _score(scores, kind_of_name("5z")) == -2.0


def test_middle_tile_discard_scores_zero():
    # 中張牌（2m〜8m など）の打牌は 0
    kinds = [kind_of_name(name) for name in ("2m", "5m", "8p", "4s")]
    view = _view_with_discards(kinds)
    scores = MaterialComponent().scores(view)
    for kind in kinds:
        assert _score(scores, kind) == 0.0


def test_terminal_and_wind_discard_scores_minus_one():
    # 幺九牌（1m・9p・1s・東南西北のうち役牌でない南）の打牌は -1
    kinds = [kind_of_name(name) for name in ("1m", "9p", "1s", "2z")]
    view = _view_with_discards(kinds)
    scores = MaterialComponent().scores(view)
    for kind in kinds:
        assert _score(scores, kind) == -1.0


def test_seat_and_round_wind_count_as_yakuhai():
    # 自風と場風は役牌として 2、それ以外の風は幺九牌として 1
    view = _view_with_discards(
        [kind_of_name("1z"), kind_of_name("2z"), kind_of_name("3z")],
        seat_wind=1,
        round_wind=2,
    )
    assert piece_value(kind_of_name("2z"), view) == 2.0
    assert piece_value(kind_of_name("3z"), view) == 2.0
    assert piece_value(kind_of_name("1z"), view) == 1.0


def test_dora_discard_counts_as_yakuhai_value():
    # ドラ表示牌 1m のドラは 2m。2m（中張牌）でも、ドラなら駒価値 2
    view = _view_with_discards(
        [kind_of_name("2m"), kind_of_name("3m")], dora_indicators=(kind_of_name("1m"),)
    )
    scores = MaterialComponent().scores(view)
    assert _score(scores, kind_of_name("2m")) == -2.0
    assert _score(scores, kind_of_name("3m")) == 0.0


def test_same_kind_discards_have_same_score():
    # 同じ種類の打牌は、立直の有無に関係なく同じ点数
    base = _view_with_discards([kind_of_name("5z")])
    legal = (
        {"type": "discard", "kind": kind_of_name("5z"), "riichi": False},
        {"type": "discard", "kind": kind_of_name("5z"), "riichi": True},
    )
    scores = MaterialComponent().scores(replace(base, legal=legal))
    assert scores["discard:31"] == scores["discard:31:riichi"] == -2.0


def test_win_scores_win_score_and_pass_scores_zero():
    # 和了（ツモ・ロン）は WIN_SCORE、見送りは 0、その他の行動は 0
    base = _view_with_discards([kind_of_name("5m")])
    legal = base.legal + ({"type": "tsumo"}, {"type": "ron"}, {"type": "pass"})
    scores = MaterialComponent().scores(replace(base, legal=legal))
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_component_name_is_material():
    # 部品の名前は material
    assert MaterialComponent.name == "material"
