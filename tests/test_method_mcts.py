"""単純なモンテカルロ（mc_rollout）の評価の部品のテスト。

設計: src/mahjong/method_mcts.py の宣言コメントを参照する。
"""

from dataclasses import replace

import pytest

from mahjong.method_mcts import MctsComponent
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name

# 14枚の手牌（打牌の前の型）。1m・2m・7p・9s などの対子を含む
HAND_NAMES = [
    "1m",
    "1m",
    "2m",
    "3m",
    "4m",
    "5m",
    "6m",
    "7p",
    "7p",
    "9p",
    "2s",
    "3s",
    "4s",
    "9s",
]


def _view_with_hand():
    # 実際の局面の視点を作り、手牌と合法手（打牌だけ、末尾に見送り）を差し替える
    base = build_view(draw(start_round(21))[0], 0)
    own = [0] * 34
    for name in HAND_NAMES:
        own[kind_of_name(name)] += 1
    legal = []
    for kind in sorted({kind_of_name(name) for name in HAND_NAMES}):
        legal.append({"type": "discard", "kind": kind, "riichi": False})
    legal.append({"type": "pass"})
    return replace(base, own_hand=tuple(own), legal=tuple(legal))


def test_same_seed_gives_same_values():
    # 同じ seed と同じ視点なら、何度求めても同じ値になる
    view = _view_with_hand()
    first = MctsComponent(simulations=30, seed=7).scores(view)
    second = MctsComponent(simulations=30, seed=7).scores(view)
    again = MctsComponent(simulations=30, seed=7).scores(view)
    assert first == second == again


def test_every_legal_discard_gets_a_value():
    # 合法な打牌ごとに値が返り、見送りは 0 になる
    view = _view_with_hand()
    scores = MctsComponent(simulations=10, seed=1).scores(view)
    discard_keys = [
        f"discard:{action['kind']}"
        for action in view.legal
        if action["type"] == "discard"
    ]
    assert set(discard_keys) <= set(scores)
    for key in discard_keys:
        assert isinstance(scores[key], float)
    assert scores["pass"] == 0.0


def test_zero_simulations_still_returns_values():
    # 展開の回数が 0 でも、合法な打牌ごとに値（0）が返る
    view = _view_with_hand()
    scores = MctsComponent(simulations=0).scores(view)
    discard_keys = [
        f"discard:{action['kind']}"
        for action in view.legal
        if action["type"] == "discard"
    ]
    assert set(discard_keys) <= set(scores)
    for key in discard_keys:
        assert scores[key] == 0.0


def test_negative_simulations_is_an_error():
    # 展開の回数が負なら、作る時にエラーにする
    with pytest.raises(ValueError):
        MctsComponent(simulations=-1)


def test_component_name_is_mc_rollout():
    # 部品の名前は mc_rollout（木探索ではない）
    assert MctsComponent.name == "mc_rollout"
