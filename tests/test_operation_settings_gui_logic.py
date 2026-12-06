"""設定の窓の、入力の検査と保存（tkinter を使わない部分）のテスト。"""

import json

import pytest

from mahjong.operation.settings import OperationSettings, load_settings
from mahjong.operation.settings_gui import build_settings, save_settings


def test_valid_input_becomes_settings():
    # JSON-like comment
    # {
    #   "責務": { "test": "正しい入力は、検査した設定になる" }
    # }
    settings = build_settings(" Alt_L + a ", True, " 3 ")
    assert settings == OperationSettings(emergency_hotkey=("Alt_L", "a"), confirm=True, confirm_batch=3)


@pytest.mark.parametrize("hotkey, batch", [
    ("Control_L", "1"),
    ("Control_L+Shift_L", "1"),
    ("Control_L+Alt_L", "0"),
    ("Control_L+Alt_L", "many"),
    ("Control_L+Alt_L", ""),
])
def test_invalid_input_is_rejected_with_a_message(hotkey, batch):
    # JSON-like comment
    # {
    #   "責務": { "test": "不正な組み合わせ・単位は、利用者に示せる文で誤りにする" },
    #   "エラー": { "ValueError": "期待される誤り" }
    # }
    with pytest.raises(ValueError) as info:
        build_settings(hotkey, True, batch)
    assert str(info.value)


def test_save_then_load_gives_the_same_settings(tmp_path):
    # JSON-like comment
    # {
    #   "責務": { "test": "保存した設定を読み直すと、同じ値に戻る" }
    # }
    path = tmp_path / "operation.json"
    settings = build_settings("Control_L+Escape", False, "2")
    save_settings(path, settings)
    assert load_settings(path) == settings
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "emergency_hotkey": "Control_L+Escape", "confirm": False, "confirm_batch": 2,
    }
    assert not (tmp_path / "operation.json.tmp").exists()
