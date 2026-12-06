"""設定の窓（tkinter）のテスト。tkinter と画面（DISPLAY）が無い環境では飛ばす。
MAHJONG_REQUIRE_GUI=1 のときは、飛ばさず失敗にする（CI で黙って省かないため）。"""

import os
from pathlib import Path

import pytest

REQUIRE = os.environ.get("MAHJONG_REQUIRE_GUI") == "1"


def open_root():
    # JSON-like comment
    # {
    #   "責務": { "open_root": "tkinter の窓を開く。使えなければ、必要なら失敗、そうでなければ飛ばす" },
    #   "戻り値": { "root": "tkinter の窓（Tk）" }
    # }
    try:
        import tkinter
    except ImportError as error:
        if REQUIRE:
            pytest.fail(f"tkinter が無い（MAHJONG_REQUIRE_GUI=1）: {error}")
        pytest.skip("tkinter が無いので、窓は確かめない")
    try:
        return tkinter.Tk()
    except tkinter.TclError as error:
        if REQUIRE:
            pytest.fail(f"窓を開けない（MAHJONG_REQUIRE_GUI=1）: {error}")
        pytest.skip(f"窓を開けないので、確かめない: {error}")


@pytest.fixture
def window(tmp_path):
    # JSON-like comment
    # {
    #   "責務": { "window": "一時の設定ファイルで、設定の窓を作り、終わったら閉じる" },
    #   "戻り値": { "window": "SettingsWindow" }
    # }
    from mahjong.operation.settings import OperationSettings
    from mahjong.operation.settings_gui import SettingsWindow

    root = open_root()
    path = tmp_path / "operation.json"
    win = SettingsWindow(root, path, OperationSettings())
    yield win
    root.destroy()


def test_window_starts_with_the_current_settings(window):
    # JSON-like comment
    # {
    #   "責務": { "test": "窓の入力欄に、今の設定（既定値）が入っている" }
    # }
    assert window.hotkey_var.get() == "Control_L+Alt_L+Escape"
    assert window.confirm_var.get() is True
    assert window.batch_var.get() == "1"


def test_saving_valid_input_writes_the_file(window):
    # JSON-like comment
    # {
    #   "責務": { "test": "正しい入力で保存を押すと、ファイルが書かれ、保存したと表示される" }
    # }
    window.hotkey_var.set("Alt_L+a")
    window.batch_var.set("2")
    window.on_save()
    assert window.status_var.get() == "保存しました"
    assert Path(window.path).exists()


def test_saving_invalid_input_writes_nothing(window):
    # JSON-like comment
    # {
    #   "責務": { "test": "不正な入力では保存せず、理由を表示する" }
    # }
    window.hotkey_var.set("Control_L")
    window.on_save()
    assert window.status_var.get().startswith("保存しませんでした")
    assert not Path(window.path).exists()
