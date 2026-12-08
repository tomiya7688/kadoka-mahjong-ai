"""AI で1局を最後まで回す仕組み（round_runner）の確認。"""

import pytest

from mahjong.ai_api import IllegalDecision
from mahjong.round_runner import run_round
from mahjong.sample_ai import pick_min_shanten


def _always_pass(view):
    # 捨て牌の窓では見送り、自分の手番では打牌のうち最初のものを選ぶ
    for action in view.legal:
        if action["type"] == "discard":
            return action
    return {"type": "pass"}


def _illegal(view):
    return {"type": "discard", "kind": 99, "riichi": False}


def test_sample_ai_plays_full_rounds():
    # 例のAIで、いくつかの局を最後まで回す（結果が必ず出る）
    for seed in range(1, 6):
        state = run_round(seed, [pick_min_shanten] * 4)
        assert state.result is not None
        assert state.result[0] in ("ron", "tsumo", "ryukyoku", "nagashi")


def test_declining_every_window_never_calls():
    # 窓で見送るだけのAIでは、副露が起きない
    for seed in range(1, 4):
        state = run_round(seed, [_always_pass] * 4)
        assert state.calls == 0


def test_illegal_action_is_rejected():
    # 合法でない行動は、その場で拒否する（既定の行動で続けない）
    with pytest.raises(IllegalDecision):
        run_round(1, [_illegal, _always_pass, _always_pass, _always_pass])


def test_wrong_number_of_policies_is_rejected():
    with pytest.raises(ValueError):
        run_round(1, [pick_min_shanten])


def test_run_is_deterministic_for_same_seed():
    first = run_round(7, [pick_min_shanten] * 4)
    second = run_round(7, [pick_min_shanten] * 4)
    assert first.result == second.result
    assert first.hands == second.hands
