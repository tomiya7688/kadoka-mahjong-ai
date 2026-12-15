"""評価の部品と、重み付き合計で行動を選ぶ仕組みのテスト。

設計: docs/features/ai-components.md
"""

from dataclasses import replace

import pytest

from mahjong.components import (
    COMPONENTS,
    POSITION_WEIGHT,
    WIN_SCORE,
    ConnectionComponent,
    PositionComponent,
    ShantenComponent,
    UkeireComponent,
    action_key,
    combine,
    make_policy,
)
from mahjong.reference import draw, start_round
from mahjong.sample_ai import pick_min_shanten
from mahjong.shanten import ukeire
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def test_action_key_for_discard_riichi_tsumo_and_pass():
    # 打牌は種類を、立直の打牌は末尾に立直を付け、和了と見送りは型をそのまま使う
    assert action_key({"type": "discard", "kind": 3, "riichi": False}) == "discard:3"
    assert action_key({"type": "discard", "kind": 3, "riichi": True}) == "discard:3:riichi"
    assert action_key({"type": "tsumo"}) == "tsumo"
    assert action_key({"type": "pass"}) == "pass"


def test_action_key_separates_calls_by_meld_and_kind():
    # 同じ牌でも副露の種類（meld）や牌（kind）が違えば、違う行動の識別子になる
    pon = action_key({"type": "call", "meld": "p", "kind": 4})
    chi = action_key({"type": "call", "meld": "c", "kind": 4})
    other_kind = action_key({"type": "call", "meld": "p", "kind": 5})
    assert pon == "call:p:4"
    assert len({pon, chi, other_kind}) == 3


def test_shanten_component_scores_discards_tsumo_and_pass():
    # 打牌の点数は -向聴数、和了は 1000、見送りは 0
    base = build_view(draw(start_round(21))[0], 0)
    legal = base.legal + ({"type": "tsumo"}, {"type": "pass"})
    view = replace(base, legal=legal)
    scores = ShantenComponent().scores(view)
    for action in base.legal:
        assert scores[action_key(action)] == -float(base.discard_shanten[action["kind"]])
    assert scores["tsumo"] == 1000.0
    assert scores["pass"] == 0.0


@pytest.mark.parametrize("seed", [21, 11, 5])
def test_combine_with_shanten_only_matches_pick_min_shanten(seed):
    # 重みが向聴数だけなら、既存の pick_min_shanten と同じ打牌を選ぶ
    view = build_view(draw(start_round(seed))[0], 0)
    chosen = combine({"shanten": ShantenComponent()}, {"shanten": 1.0}, view)
    assert action_key(chosen) == action_key(pick_min_shanten(view))


def test_combine_prefers_win_even_with_zero_weight():
    # 和了が合法なら、部品の重みに関係なく和了を選ぶ
    base = build_view(draw(start_round(3))[0], 0)
    legal = ({"type": "discard", "kind": kind_of_name("1m"), "riichi": False}, {"type": "tsumo"})
    view = replace(base, legal=legal)
    assert combine({"shanten": ShantenComponent()}, {"shanten": 0.0}, view) == {"type": "tsumo"}


def test_combine_rejects_unknown_component_name():
    # 重みの辞書にある部品名が、部品の辞書に無ければ ValueError
    view = build_view(draw(start_round(21))[0], 0)
    with pytest.raises(ValueError):
        combine({"shanten": ShantenComponent()}, {"unknown": 1.0}, view)


def test_make_policy_returns_callable_choosing_legal_action():
    # 戻り値は行動を返す関数で、既定の重みで動く
    view = build_view(draw(start_round(21))[0], 0)
    policy = make_policy({"shanten": 1.0})
    action = policy(view)
    assert action in view.legal


def test_make_policy_rejects_unknown_component_name():
    # 既定の部品に無い名前なら、方針を作る時点で ValueError
    with pytest.raises(ValueError):
        make_policy({"unknown": 1.0})


def test_discard_ukeire_matches_sum_of_remaining_after_each_discard():
    # 14枚の型では、打牌ごとの discard_ukeire が、捨てた後の受け入れの残り枚数の合計と一致する（独立に計算する）
    view = build_view(draw(start_round(1))[0], 0, ukeire=True)
    assert sum(view.own_hand) == 14
    assert set(view.discard_ukeire) == set(view.discard_shanten)
    for kind, value in view.discard_ukeire.items():
        after = list(view.own_hand)
        after[kind] -= 1
        expected = sum(max(0, 4 - view.visible[accepted]) for accepted in ukeire(after))
        assert value == expected


def test_discard_ukeire_is_empty_for_thirteen_tile_view():
    # 13枚の型（ツモの前）では、discard_ukeire は空
    view = build_view(start_round(11), 1)
    assert sum(view.own_hand) == 13
    assert view.discard_ukeire == {}


def test_combine_with_ukeire_only_picks_max_discard_ukeire():
    # 重みが受け入れ枚数だけなら、discard_ukeire が最大の打牌を選ぶ（この状態では同点が無い）
    view = build_view(draw(start_round(1))[0], 0, ukeire=True)
    values = sorted(view.discard_ukeire.values(), reverse=True)
    assert values[0] > values[1]
    best_kind = max(view.discard_ukeire, key=view.discard_ukeire.get)
    chosen = combine(COMPONENTS, {"ukeire": 1.0}, view)
    assert chosen == {"type": "discard", "kind": best_kind, "riichi": False}


def test_ukeire_component_scores_discards_tsumo_and_pass():
    # 打牌の点数は捨てた後の受け入れ枚数、和了は 1000、見送りは 0
    base = build_view(draw(start_round(1))[0], 0, ukeire=True)
    legal = base.legal + ({"type": "tsumo"}, {"type": "pass"})
    view = replace(base, legal=legal)
    scores = UkeireComponent().scores(view)
    for action in base.legal:
        assert scores[action_key(action)] == float(base.discard_ukeire[action["kind"]])
    assert scores["tsumo"] == 1000.0
    assert scores["pass"] == 0.0


def test_position_component_prefers_low_value_discards():
    # 字牌と 1・9 の打牌は、3・5 の打牌より点数が大きい（価値が低いので捨てやすい）
    base = build_view(draw(start_round(21))[0], 0)
    low_kinds = [kind_of_name("1m"), kind_of_name("9m"), kind_of_name("1z")]
    high_kinds = [kind_of_name("3m"), kind_of_name("5m")]
    discards = [
        {"type": "discard", "kind": kind, "riichi": False} for kind in low_kinds + high_kinds
    ]
    view = replace(base, legal=tuple(discards))
    scores = PositionComponent().scores(view)
    low = [scores[action_key({"type": "discard", "kind": k, "riichi": False})] for k in low_kinds]
    high = [scores[action_key({"type": "discard", "kind": k, "riichi": False})] for k in high_kinds]
    assert min(low) > max(high)


def test_position_component_scores_negative_weight_for_discards():
    # 打牌の点数は -POSITION_WEIGHT[kind] に等しい
    base = build_view(draw(start_round(21))[0], 0)
    discards = [{"type": "discard", "kind": kind, "riichi": False} for kind in range(34)]
    view = replace(base, legal=tuple(discards))
    scores = PositionComponent().scores(view)
    for action in discards:
        assert scores[action_key(action)] == -POSITION_WEIGHT[action["kind"]]


def test_position_component_scores_win_as_win_score():
    # 和了は WIN_SCORE、見送りは 0
    base = build_view(draw(start_round(21))[0], 0)
    view = replace(base, legal=({"type": "tsumo"}, {"type": "ron"}, {"type": "pass"}))
    scores = PositionComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_position_component_is_registered():
    # COMPONENTS に "position" が登録されている
    assert isinstance(COMPONENTS["position"], PositionComponent)


def test_connection_component_counts_adjacent_and_gap_tiles_of_same_suit():
    # 3m を捨てる打牌の点数は、同じ数牌の差が1または2の手牌（1m・2m・4m・5m）の枚数の負の値（3m 自身は数えない）
    base = build_view(draw(start_round(21))[0], 0)
    own_hand = [0] * 34
    for kind in (kind_of_name("1m"), kind_of_name("2m"), kind_of_name("3m"), kind_of_name("4m"), kind_of_name("5m"), kind_of_name("1p")):
        own_hand[kind] += 1
    discard = {"type": "discard", "kind": kind_of_name("3m"), "riichi": False}
    view = replace(base, own_hand=tuple(own_hand), legal=(discard,))
    scores = ConnectionComponent().scores(view)
    # 1m・2m・4m・5m の4枚。1p は別の種類の数牌なので数えない
    assert scores[action_key(discard)] == -4.0


def test_connection_component_scores_honor_as_zero_and_pass_as_zero():
    # 字牌の打牌は連が無いので 0、見送りも 0
    base = build_view(draw(start_round(21))[0], 0)
    own_hand = [0] * 34
    own_hand[kind_of_name("1z")] = 2
    own_hand[kind_of_name("2z")] = 1
    honor = {"type": "discard", "kind": kind_of_name("1z"), "riichi": False}
    view = replace(base, own_hand=tuple(own_hand), legal=(honor, {"type": "pass"}))
    scores = ConnectionComponent().scores(view)
    assert scores[action_key(honor)] == 0.0
    assert scores["pass"] == 0.0


def test_connection_component_scores_win_as_win_score():
    # 和了（tsumo、ron）は WIN_SCORE
    base = build_view(draw(start_round(21))[0], 0)
    view = replace(base, legal=({"type": "tsumo"}, {"type": "ron"}))
    scores = ConnectionComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["ron"] == WIN_SCORE


def test_connection_component_is_registered():
    # COMPONENTS に "connection" が登録されている
    assert isinstance(COMPONENTS["connection"], ConnectionComponent)
    assert ConnectionComponent.name == "connection"
