"""Windows と macOS の実際の入力を確かめるテスト（そのOSのCIランナーで動く）。

送った入力が、OS の状態（ポインタの位置、ボタンの押下、キーの押下）として現れることを確かめる。
- Windows: WindowsBackend（SendInput、SetCursorPos）
- macOS: MacBackend（CGEvent）
- Linux は test_operation_x11.py で確かめる。
環境変数 MAHJONG_REQUIRE_NATIVE=1 のときは、入力が使えないことを失敗にする（CI で黙って飛ばさないため）。
"""

import os
import sys
import time

import pytest

from mahjong.operation.events import KeyTap, MouseMove, click_events
from mahjong.operation.executor import Executor
from mahjong.operation.geometry import Rect
from mahjong.operation.safety import EmergencyStop, Stopped

REQUIRE = os.environ.get("MAHJONG_REQUIRE_NATIVE") == "1"


def open_backend():
    # JSON-like comment
    # {
    #   "責務": { "open_backend": "このOSの入力のバックエンドを開く。使えなければ、必要なら失敗、そうでなければ飛ばす" },
    #   "戻り値": { "backend": "WindowsBackend か MacBackend" }
    # }
    try:
        if sys.platform == "win32":
            from mahjong.operation.windows import WindowsBackend
            return WindowsBackend()
        if sys.platform == "darwin":
            from mahjong.operation.macos import MacBackend
            return MacBackend()
    except (OSError, RuntimeError) as error:
        if REQUIRE:
            pytest.fail(f"入力が使えない（MAHJONG_REQUIRE_NATIVE=1）: {error}")
        pytest.skip(f"入力が使えない: {error}")
    pytest.skip("このOSのバックエンドは、ここでは確かめない（Linux は X11 のテスト）")


def wait_until(check, timeout: float = 2.0) -> bool:
    # JSON-like comment
    # {
    #   "責務": { "wait_until": "状態が反映されるまで、短い間隔で確かめる（OS が入力を処理するのを待つ）" },
    #   "引数": { "check": "真偽を返す関数", "timeout": "待つ上限（秒）" },
    #   "戻り値": { "ok": "上限までに真になったら真" }
    # }
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.02)
    return check()


@pytest.fixture
def backend():
    # JSON-like comment
    # {
    #   "責務": { "backend": "テストごとにバックエンドを開く（終了時の後始末はない）" },
    #   "戻り値": { "backend": "入力のバックエンド" }
    # }
    return open_backend()


def test_pointer_moves_to_the_requested_position(backend):
    backend.move(123, 77)
    assert wait_until(lambda: backend.pointer()[:2] == (123, 77))


def test_button_is_held_between_down_and_up(backend):
    backend.move(200, 150)
    backend.button_down(1)
    try:
        assert wait_until(lambda: backend.button_is_down(1)), "押している間は押下の状態になる"
    finally:
        backend.button_up(1)
    assert wait_until(lambda: not backend.button_is_down(1)), "離したら押下の状態は消える"


def test_key_is_down_only_between_key_down_and_key_up(backend):
    backend.key_down("a")
    try:
        assert wait_until(lambda: backend.key_is_down("a")), "押している間は押下の状態になる"
    finally:
        backend.key_up("a")
    assert wait_until(lambda: not backend.key_is_down("a")), "離したら押下の状態は消える"


def test_click_events_land_on_the_mapped_pixel_and_release_the_button(backend):
    region = Rect(0, 0, 1280, 1024)
    events = click_events(300, 400, (1280, 1024), region)
    sent = Executor(backend).run(events)
    assert sent == events
    assert wait_until(lambda: backend.pointer()[:2] == (300, 400))
    assert wait_until(lambda: not backend.button_is_down(1))


def test_emergency_stop_before_any_input_leaves_the_pointer_where_it_was(backend):
    backend.move(10, 20)
    assert wait_until(lambda: backend.pointer()[:2] == (10, 20))
    stop = EmergencyStop()
    stop.trigger()
    with pytest.raises(Stopped):
        Executor(backend, stop=stop).run([MouseMove(500, 600), KeyTap("a")])
    time.sleep(0.2)
    assert backend.pointer()[:2] == (10, 20)
    assert not backend.key_is_down("a")


def test_emergency_hotkey_fires_on_real_key_presses(backend):
    from mahjong.operation.hotkey import EMERGENCY_KEYS, EmergencyHotkey
    hotkey = EmergencyHotkey(backend, interval=0.01)
    hotkey.start()
    try:
        for key in EMERGENCY_KEYS:
            backend.key_down(key)
        try:
            # どのキーが OS に押下として見えないかを、失敗の表示で分かるようにする
            for key in EMERGENCY_KEYS:
                assert wait_until(lambda k=key: backend.key_is_down(k)), f"キー {key} が押下として見えない"
            fired = wait_until(hotkey.stop.is_stopped, timeout=3.0)
        finally:
            for key in reversed(EMERGENCY_KEYS):
                backend.key_up(key)
        assert fired, "組み合わせのキーを押したのに、緊急停止が働かなかった"
    finally:
        hotkey.close()
