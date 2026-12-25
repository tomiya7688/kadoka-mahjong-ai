"""TD学習の値の更新のテスト。"""

import pytest

from mahjong.method_td import TDValueTable, read_table, write_table


def test_single_update_matches_formula():
    # V(prev) += α (reward + γ V(next) − V(prev)) を式どおりに確かめる
    table = TDValueTable(alpha=0.1, gamma=0.9)
    table.table["next"] = 2.0
    new_value = table.update("prev", reward=1.0, next_state="next")
    # target = 1.0 + 0.9 * 2.0 = 2.8、V(prev) = 0 + 0.1 * 2.8 = 0.28
    assert new_value == pytest.approx(0.28)
    assert table.value("prev") == pytest.approx(0.28)


def test_unknown_state_value_is_zero():
    # 表に無い状態の値は 0 とみなす
    table = TDValueTable()
    assert table.value("未知の手牌") == 0.0


def test_table_roundtrip_keeps_values(tmp_path):
    # 保存して読み込んだ表は、同じ値と同じ学習パラメータを持つ
    table = TDValueTable(alpha=0.2, gamma=0.5)
    table.update("1m2m3m", reward=1.5, next_state="4p5p6p")
    table.update("4p5p6p", reward=-0.5, next_state="1m2m3m")
    path = tmp_path / "td.json"
    write_table(str(path), table)
    loaded = read_table(str(path))
    assert loaded.alpha == pytest.approx(0.2)
    assert loaded.gamma == pytest.approx(0.5)
    assert loaded.table == pytest.approx(table.table)
    assert loaded.value("1m2m3m") == pytest.approx(table.value("1m2m3m"))


def test_default_parameters():
    # 既定の学習率は 0.1、割引率は 0.9
    table = TDValueTable()
    assert table.alpha == pytest.approx(0.1)
    assert table.gamma == pytest.approx(0.9)


def test_non_finite_reward_is_rejected():
    # 有限でない報酬は ValueError にし、表を変えない
    table = TDValueTable()
    with pytest.raises(ValueError):
        table.update("a", reward=float("nan"), next_state="b")
    assert table.table == {}
