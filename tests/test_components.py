"""評価の部品と、重み付き合計で行動を選ぶ仕組みのテスト。

設計: docs/features/ai-components.md
"""

from dataclasses import replace

import pytest

from mahjong.components import ShantenComponent, action_key, combine, make_policy
from mahjong.reference import draw, start_round
from mahjong.sample_ai import pick_min_shanten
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
