"""方策勾配（softmax 方策と REINFORCE の更新）の学習部品のテスト。"""

import random

import pytest

from mahjong.method_policy_gradient import DEFAULT_LEARNING_RATE, SoftmaxPolicy


def test_probs_sum_to_one():
    # 確率の合計は 1 になる（θ が偏っていても、初期状態でも同じ）
    policy = SoftmaxPolicy()
    actions = ["1m", "5p", "9s", "東"]
    assert sum(policy.probs(actions).values()) == pytest.approx(1.0)
    policy.update(actions, chosen="5p", ret=3.0)
    policy.update(actions, chosen="5p", ret=3.0)
    assert sum(policy.probs(actions).values()) == pytest.approx(1.0)


def test_positive_reward_raises_chosen_probability():
    # 正の報酬で選んだ行動の確率は上がり、他の行動の確率は下がる
    policy = SoftmaxPolicy()
    actions = ["a", "b", "c"]
    before = policy.probs(actions)
    policy.update(actions, chosen="b", ret=1.0)
    after = policy.probs(actions)
    assert after["b"] > before["b"]
    assert after["a"] < before["a"]
    assert after["c"] < before["c"]


def test_same_seed_gives_same_sample():
    # 同じ乱数の種なら、sample は同じ列の行動を返す
    policy = SoftmaxPolicy()
    actions = ["x", "y", "z"]
    policy.update(actions, chosen="y", ret=2.0)
    rng_a = random.Random(42)
    rng_b = random.Random(42)
    seq_a = [policy.sample(actions, rng_a) for _ in range(50)]
    seq_b = [policy.sample(actions, rng_b) for _ in range(50)]
    assert seq_a == seq_b


def test_default_learning_rate_is_0_05():
    # 既定の学習率は 0.05
    assert DEFAULT_LEARNING_RATE == 0.05
    assert SoftmaxPolicy().learning_rate == 0.05


def test_update_matches_reinforce_formula():
    # 初期 θ=0 の 2 行動で、選んだ行動 a に報酬 1 を与えると θ[a] = 0.05 × 1 × (1 − 0.5) = 0.025
    policy = SoftmaxPolicy(learning_rate=0.05)
    actions = ["a", "b"]
    policy.update(actions, chosen="a", ret=1.0)
    assert policy._theta["a"] == pytest.approx(0.025)
    assert policy._theta["b"] == pytest.approx(-0.025)


def test_probs_are_stable_for_large_preferences():
    # 大きな θ でも溢れず、確率は有限で合計 1 になる
    policy = SoftmaxPolicy()
    policy._theta = {"a": 1000.0, "b": 999.0}
    probs = policy.probs(["a", "b"])
    assert sum(probs.values()) == pytest.approx(1.0)
    assert probs["a"] > probs["b"]


def test_invalid_inputs_raise_value_error():
    # 空・重複の行動、選択肢に無い chosen、有限でない報酬、負の学習率はエラーにする
    with pytest.raises(ValueError):
        SoftmaxPolicy().probs([])
    with pytest.raises(ValueError):
        SoftmaxPolicy().probs(["a", "a"])
    with pytest.raises(ValueError):
        SoftmaxPolicy().update(["a"], chosen="b", ret=1.0)
    with pytest.raises(ValueError):
        SoftmaxPolicy().update(["a"], chosen="a", ret=float("nan"))
    with pytest.raises(ValueError):
        SoftmaxPolicy(learning_rate=-0.1)
