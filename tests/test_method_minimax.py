"""1手先読みの期待値の部品（MinimaxComponent）のテスト。

設計: docs/features/ai-method-search.md
相手の手牌を使わないこと、点数が有限の数であること、キーが合法な行動であることを確かめる。
"""

import math
from dataclasses import replace

from mahjong.components import WIN_SCORE, action_key
from mahjong.method_minimax import (
    DANGER_COST,
    OPEN_DANGER,
    RIICHI_DANGER,
    UKEIRE_GAIN,
    MinimaxComponent,
    danger_of_discard,
)
from mahjong.reference import draw, start_round
from mahjong.state_view import build_view
from mahjong.tiles import kind_of_name


def _discard(name: str) -> dict:
    # 打牌の行動の辞書（テスト用の補助）
    return {"type": "discard", "kind": kind_of_name(name), "riichi": False}


def _base_state(seed: int = 21):
    # 14枚の型（親が第一ツモを引いた直後）の局の状態
    return draw(start_round(seed))[0]


def test_scores_are_finite_numbers_for_every_legal_action():
    # 全ての合法な行動の点数が、有限の数（NaN や無限大ではない）になる
    view = build_view(_base_state(), 0)
    scores = MinimaxComponent().scores(view)
    assert scores
    for value in scores.values():
        assert isinstance(value, float)
        assert math.isfinite(value)


def test_score_keys_are_exactly_the_legal_actions():
    # 点数の辞書のキーは、合法な行動の識別子とちょうど一致する
    view = build_view(_base_state(), 0)
    scores = MinimaxComponent().scores(view)
    expected = {action_key(action) for action in view.legal}
    assert set(scores) == expected


def test_other_players_hands_do_not_change_scores():
    # 相手（1〜3家）の手牌を別のものに変えても、自分の視点の点数は同じ
    state = _base_state()
    # 相手の手牌を、同じ枚数で別の牌の並びに入れ替える（自分の手牌は変えない）
    other_hand = (0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3)
    changed = replace(
        state,
        hands=(state.hands[0],) + tuple(other_hand for _ in state.hands[1:]),
    )
    original = MinimaxComponent().scores(build_view(state, 0))
    after = MinimaxComponent().scores(build_view(changed, 0))
    assert original == after


def test_danger_counts_riichi_and_open_opponents_by_hand_example():
    # 手計算の例: 2家が立直（1家は捨てていない）、3家は立直なし（捨てていない）
    # 牌 1m（kind 0）は、捨てていない家の数だけ危険度が増える
    base = build_view(_base_state(), 0)
    view = replace(
        base,
        seat=0,
        discards=((), (), (0,), ()),
        riichi=(False, True, False, True),
    )
    # 座席1は立直で捨てていない → RIICHI_DANGER
    # 座席2は捨てている → 0
    # 座席3は立直で捨てていない → RIICHI_DANGER
    expected = RIICHI_DANGER + RIICHI_DANGER
    assert danger_of_discard(view, 0) == expected
    # 牌 2m（kind 1）は誰も捨てていない → 立直の2家と、立直なしの1家
    expected_all = RIICHI_DANGER + OPEN_DANGER + RIICHI_DANGER
    assert danger_of_discard(view, 1) == expected_all


def test_discard_score_uses_shanten_and_danger_by_hand_example():
    # 手計算の例: 打牌後の向聴数 1、受け入れ 0、危険度 0（全家が捨てている）
    # 点数は -SHANTEN_COST * 1 + 0 - DANGER_COST * 0 = -10
    base = build_view(_base_state(), 0)
    kind = kind_of_name("1m")
    view = replace(
        base,
        discards=((kind,), (kind,), (kind,), (kind,)),
        riichi=(False, False, False, False),
        discard_shanten={kind: 1},
        discard_ukeire={kind: 0},
        legal=(_discard("1m"),),
    )
    scores = MinimaxComponent().scores(view)
    assert scores[action_key(_discard("1m"))] == -10.0


def test_uncomputed_ukeire_adds_no_ukeire_term():
    # 受け入れが未計算（discard_ukeire が None）のとき、受け入れの項を加えない（0 として評価しない）
    # 点数は向聴数と危険度だけの -SHANTEN_COST * 1 - DANGER_COST * 0 = -10 になる
    base = build_view(_base_state(), 0)
    kind = kind_of_name("1m")
    common = {
        "discards": ((kind,), (kind,), (kind,), (kind,)),
        "riichi": (False, False, False, False),
        "discard_shanten": {kind: 1},
        "legal": (_discard("1m"),),
    }
    uncomputed = replace(base, discard_ukeire=None, **common)
    assert MinimaxComponent().scores(uncomputed)[action_key(_discard("1m"))] == -10.0
    # 計算済みの受け入れ（50枚）があれば、その項（UKEIRE_GAIN * 50）が加わる
    computed = replace(base, discard_ukeire={kind: 50}, **common)
    assert MinimaxComponent().scores(computed)[action_key(_discard("1m"))] == -10.0 + UKEIRE_GAIN * 50


def test_win_actions_get_win_score_and_pass_gets_zero():
    # 和了は大きな定数、見送りは 0
    base = build_view(_base_state(), 0)
    view = replace(base, legal=({"type": "tsumo"}, {"type": "pass"}))
    scores = MinimaxComponent().scores(view)
    assert scores["tsumo"] == WIN_SCORE
    assert scores["pass"] == 0.0


def test_danger_cost_is_applied_to_discard_score():
    # 危険度の大きい牌は、同じ向聴数でも点数が低くなる
    base = build_view(_base_state(), 0)
    kind_safe = kind_of_name("1m")
    kind_risky = kind_of_name("2m")
    view = replace(
        base,
        discards=((), (kind_safe,), (), ()),
        riichi=(False, True, False, False),
        discard_shanten={kind_safe: 1, kind_risky: 1},
        discard_ukeire={kind_safe: 0, kind_risky: 0},
        legal=(_discard("1m"), _discard("2m")),
    )
    scores = MinimaxComponent().scores(view)
    safe = scores[action_key(_discard("1m"))]
    risky = scores[action_key(_discard("2m"))]
    # 1m は座席1が捨てているので、危険度は 2 家の一般の危険度の合計
    # 2m は座席1が立直で捨てていないので、立直の危険度が加わる
    assert safe > risky
    assert math.isclose(safe - risky, DANGER_COST * RIICHI_DANGER)
