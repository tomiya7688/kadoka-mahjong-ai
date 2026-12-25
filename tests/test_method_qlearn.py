"""mahjong.method_qlearn のテスト。"""

import json
import math

import pytest

from mahjong.method_qlearn import (
    DEFAULT_ALPHA,
    DEFAULT_GAMMA,
    QTable,
    load_qtable,
    save_qtable,
)


def test_defaults() -> None:
    table = QTable()
    assert table.alpha == DEFAULT_ALPHA == 0.1
    assert table.gamma == DEFAULT_GAMMA == 0.9


def test_update_matches_formula() -> None:
    # Q(s,a) = 0 + 0.1 * (1.0 + 0.9 * max(Q(s',1m), Q(s',2m)) - 0)
    table = QTable(alpha=0.1, gamma=0.9)
    table.values["s2"] = {"1m": 2.0, "2m": 5.0}
    value = table.update("s1", "9p", 1.0, "s2", ["1m", "2m"])
    expected = 0.1 * (1.0 + 0.9 * 5.0 - 0.0)
    assert math.isclose(value, expected)
    assert math.isclose(table.get("s1", "9p"), expected)
    # 既存の値からの更新も式どおりになる
    table.values["s1"] = {"9p": 1.0}
    value = table.update("s1", "9p", 0.5, "s2", ["1m"])
    expected = 1.0 + 0.1 * (0.5 + 0.9 * 2.0 - 1.0)
    assert math.isclose(value, expected)


def test_update_with_empty_next_actions_uses_zero_max() -> None:
    table = QTable(alpha=0.5, gamma=0.9)
    table.values["s2"] = {"1m": 100.0}
    value = table.update("s1", "1p", 2.0, "s2", [])
    # max は 0 とみなすため、0.5 * (2.0 + 0.9 * 0 - 0) = 1.0
    assert math.isclose(value, 1.0)
    assert math.isclose(table.get("s1", "1p"), 1.0)


def test_best_action_tie_returns_first() -> None:
    table = QTable()
    # 未登録の行動はどれも 0 で同点になるため、並びの先頭を返す
    assert table.best_action("s", ["3m", "4m", "5m"]) == "3m"
    table.values["s"] = {"3m": 1.0, "4m": 2.0, "5m": 2.0}
    assert table.best_action("s", ["3m", "4m", "5m"]) == "4m"
    with pytest.raises(ValueError):
        table.best_action("s", [])


def test_save_and_load_keep_values(tmp_path) -> None:
    table = QTable(alpha=0.2, gamma=0.8)
    table.update("s1", "1m", 1.5, "s2", ["2m"])
    table.update("s1", "9p", -0.5, "s3", [])
    path = tmp_path / "qtable.json"
    save_qtable(str(path), table)
    # 保存先は JSON として読める
    assert json.loads(path.read_text(encoding="utf-8"))["format"] == 1
    loaded = load_qtable(str(path))
    assert loaded.alpha == 0.2
    assert loaded.gamma == 0.8
    assert loaded.values == table.values
    assert loaded.get("s1", "1m") == table.get("s1", "1m")
    assert loaded.get("s1", "9p") == table.get("s1", "9p")


def test_from_dict_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        QTable.from_dict({"format": 2, "alpha": 0.1, "gamma": 0.9, "values": {}})
    with pytest.raises(ValueError):
        QTable.from_dict({"format": 1, "alpha": 0.1, "gamma": 0.9, "values": {"s": {"1m": True}}})
    with pytest.raises(ValueError):
        QTable(alpha=1.5)


def test_update_rejects_non_finite_reward() -> None:
    table = QTable()
    with pytest.raises(ValueError):
        table.update("s", "1m", math.inf, "s2", [])
