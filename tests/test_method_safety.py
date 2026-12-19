"""降りの安全度（現物）に基づく評価の部品（SafetyComponent）のテスト。

設計: 設計書なし（麻雀の現物の考え方を、降りの安全度の点数として試す部品）
"""

from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_safety import SafetyComponent
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _view_with_riichi(
    discard_names, riichi=(False, False, False, False), discards=None, extra_legal=()
):
    # 指定した打牌の行動と、立直の状態・捨て牌を持つ状態ビューを作る（席は 0）
    base = build_view(draw(start_round(21))[0], 0)
    legal = [
        {"type": "discard", "kind": kind_of_name(name), "riichi": False}
        for name in discard_names
    ]
    legal.extend(extra_legal)
    if discards is None:
        discards = ((), (), (), ())
    return replace(
        base,
        riichi=tuple(riichi),
        discards=tuple(tuple(kind_of_name(name) for name in row) for row in discards),
        legal=tuple(legal),
    )


def _discard_score(scores, name):
    return scores[
        action_key({"type": "discard", "kind": kind_of_name(name), "riichi": False})
    ]


def test_no_riichi_player_makes_every_discard_zero():
    # リーチ者がいないときは、判断材料がないので全ての打牌が 0
    view = _view_with_riichi(["2m", "5p", "9s"], discards=(("2m",), ("5p",), (), ()))
    scores = SafetyComponent().scores(view)
    assert _discard_score(scores, "2m") == 0.0
    assert _discard_score(scores, "5p") == 0.0
    assert _discard_score(scores, "9s") == 0.0


def test_riichi_player_genbutsu_scores_one_and_others_zero():
    # 席 1 がリーチ中。その捨て牌に含まれる 5p は 1.0、含まれない 2m と 9s は 0.0
    view = _view_with_riichi(
        ["2m", "5p", "9s"],
        riichi=(False, True, False, False),
        discards=((), ("5p", "1z"), (), ()),
    )
    scores = SafetyComponent().scores(view)
    assert _discard_score(scores, "5p") == 1.0
    assert _discard_score(scores, "2m") == 0.0
    assert _discard_score(scores, "9s") == 0.0


def test_win_actions_score_win_score_and_pass_scores_zero():
    # ツモ和了とロン和了は WIN_SCORE、pass は 0
    view = _view_with_riichi(
        [],
        riichi=(False, True, False, False),
        discards=((), ("5p",), (), ()),
        extra_legal=[{"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}],
    )
    scores = SafetyComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_own_riichi_does_not_change_scores():
    # 自分（席 0）の立直は対象外。自分だけが立直していても点数は 0 のまま
    view = _view_with_riichi(
        ["2m", "5p"],
        riichi=(True, False, False, False),
        discards=(("5p",), (), (), ()),
    )
    scores = SafetyComponent().scores(view)
    assert _discard_score(scores, "5p") == 0.0
    assert _discard_score(scores, "2m") == 0.0


def test_any_one_riichi_player_discard_counts_as_safe():
    # 席 1 と席 3 がリーチ中。席 3 の捨て牌に含まれる 7s は、いずれか 1 人の現物として 1.0
    view = _view_with_riichi(
        ["7s", "2m"],
        riichi=(False, True, False, True),
        discards=((), ("1z",), (), ("7s",)),
    )
    scores = SafetyComponent().scores(view)
    assert _discard_score(scores, "7s") == 1.0
    assert _discard_score(scores, "2m") == 0.0
