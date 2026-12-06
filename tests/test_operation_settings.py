"""操作の設定（settings.py）のテスト。OS に触らない。設定ファイルは一時フォルダに作る。"""

import json

import pytest

from mahjong.operation.confirm import CONFIRM_BY_DEFAULT
from mahjong.operation.hotkey import EMERGENCY_KEYS
from mahjong.operation.settings import OperationSettings, load_settings, settings_from_dict


def test_no_file_gives_the_defaults():
    # JSON-like comment
    # {
    #   "責務": { "test": "設定ファイルを指定しなければ、既定値になる" }
    # }
    settings = load_settings(None)
    assert settings == OperationSettings()
    assert settings.emergency_hotkey == EMERGENCY_KEYS
    assert settings.confirm is CONFIRM_BY_DEFAULT


def test_file_values_are_read(tmp_path):
    # JSON-like comment
    # {
    #   "責務": { "test": "設定ファイルの値が読まれ、組み合わせは検査されて組になる" }
    # }
    path = tmp_path / "operation.json"
    path.write_text(json.dumps({"emergency_hotkey": "Alt_L+a", "confirm": False, "confirm_batch": 2}), encoding="utf-8")
    settings = load_settings(path)
    assert settings.emergency_hotkey == ("Alt_L", "a")
    assert settings.confirm is False
    assert settings.confirm_batch == 2
    assert settings.make_gate() is None


def test_partial_file_keeps_other_defaults():
    # JSON-like comment
    # {
    #   "責務": { "test": "書かれていない項目は既定値のまま" }
    # }
    settings = settings_from_dict({"confirm_batch": 3})
    assert settings.emergency_hotkey == EMERGENCY_KEYS
    assert settings.confirm is CONFIRM_BY_DEFAULT
    assert settings.confirm_batch == 3


def test_enabled_confirm_gives_a_gate_with_the_batch_size():
    # JSON-like comment
    # {
    #   "責務": { "test": "確認が有効なら、設定の単位で確認の門を作る" }
    # }
    gate = settings_from_dict({"confirm": True, "confirm_batch": 4}).make_gate(approve=lambda group: True)
    assert gate is not None and gate.batch == 4


@pytest.mark.parametrize("data", [
    {"unknown": 1},
    {"emergency_hotkey": 5},
    {"emergency_hotkey": "Control_L"},
    {"emergency_hotkey": "Control_L+Shift_L"},
    {"confirm": "yes"},
    {"confirm_batch": 0},
    {"confirm_batch": True},
    {"confirm_batch": 1.5},
])
def test_invalid_values_are_rejected(data):
    # JSON-like comment
    # {
    #   "責務": { "test": "知らない項目、型の違い、不正な値は誤りにする（黙って既定値に戻さない）" },
    #   "エラー": { "ValueError": "期待される誤り" }
    # }
    with pytest.raises(ValueError):
        settings_from_dict(data)


def test_broken_json_is_rejected(tmp_path):
    # JSON-like comment
    # {
    #   "責務": { "test": "JSON として読めないファイルは誤りにする" },
    #   "エラー": { "ValueError": "期待される誤り" }
    # }
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        load_settings(path)


def test_non_object_json_is_rejected(tmp_path):
    # JSON-like comment
    # {
    #   "責務": { "test": "中身が項目の辞書でないファイルは誤りにする" },
    #   "エラー": { "ValueError": "期待される誤り" }
    # }
    path = tmp_path / "list.json"
    path.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(ValueError):
        load_settings(path)


def test_missing_named_file_is_an_error(tmp_path):
    # JSON-like comment
    # {
    #   "責務": { "test": "パスを指定したのにファイルが無いときは、黙って既定値にしない" },
    #   "エラー": { "FileNotFoundError": "期待される誤り" }
    # }
    with pytest.raises(FileNotFoundError):
        load_settings(tmp_path / "none.json")
