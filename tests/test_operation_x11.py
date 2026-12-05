"""X11 の実際の入力を確かめるテスト（Xvfb の上で動く）。

送った入力が、X サーバーの状態（ポインタの位置、ボタンの押下、キーの押下）として現れることを確かめる。
- 環境変数 MAHJONG_REQUIRE_X11=1 のときは、X11 が使えないことを失敗にする（CI で黙って飛ばさないため）。
- それ以外の環境では、X11 が使えなければ飛ばす。
"""

import os

import pytest

from mahjong.operation.events import KeyTap, MouseMove, click_events
from mahjong.operation.executor import Executor
from mahjong.operation.geometry import Rect

REQUIRE = os.environ.get("MAHJONG_REQUIRE_X11") == "1"


def open_backend():
    # JSON-like comment
    # {
    #   "責務": { "open_backend": "X11 のバックエンドを開く。使えなければ、必要なら失敗、そうでなければ飛ばす" },
    #   "戻り値": { "backend": "X11Backend" }
    # }
    if not os.environ.get("DISPLAY"):
        if REQUIRE:
            pytest.fail("DISPLAY がない（MAHJONG_REQUIRE_X11=1）")
        pytest.skip("DISPLAY がないので X11 の入力は確かめない")
    try:
        from mahjong.operation.x11 import X11Backend
        return X11Backend()
    except (OSError, RuntimeError) as error:
        if REQUIRE:
            pytest.fail(f"X11 が使えない（MAHJONG_REQUIRE_X11=1）: {error}")
        pytest.skip(f"X11 が使えない: {error}")


@pytest.fixture
def backend():
    # JSON-like comment
    # {
    #   "責務": { "backend": "テストごとに X11 のバックエンドを開き、終わったら閉じる" },
    #   "戻り値": { "backend": "X11Backend" }
    # }
    b = open_backend()
    yield b
    b.close()


def test_pointer_moves_to_the_requested_position(backend):
    backend.move(123, 77)
    x, y, _ = backend.pointer()
    assert (x, y) == (123, 77)


def test_button_is_held_between_down_and_up(backend):
    from mahjong.operation.x11 import button_mask
    backend.move(200, 150)
    backend.button_down(1)
    _, _, held = backend.pointer()
    assert held & button_mask(1), "押している間はボタンのマスクが立つ"
    backend.button_up(1)
    _, _, after = backend.pointer()
    assert not (after & button_mask(1)), "離したらボタンのマスクが消える"


def test_key_is_down_only_between_key_down_and_key_up(backend):
    assert not backend.key_is_down("a")
    backend.key_down("a")
    assert backend.key_is_down("a")
    backend.key_up("a")
    assert not backend.key_is_down("a")


def test_click_events_land_on_the_mapped_pixel_and_release_the_button(backend):
    from mahjong.operation.x11 import button_mask
    # 1280×1024 の画像を、同じ大きさの画面に映す。画素 (300, 400) の中心を押す
    region = Rect(0, 0, 1280, 1024)
    events = click_events(300, 400, (1280, 1024), region)
    sent = Executor(backend).run(events)
    assert sent == events
    x, y, mask = backend.pointer()
    assert (x, y) == (300, 400)
    assert not (mask & button_mask(1))


def test_emergency_stop_before_any_input_leaves_the_pointer_where_it_was(backend):
    from mahjong.operation.safety import EmergencyStop, Stopped
    backend.move(10, 20)
    stop = EmergencyStop()
    stop.trigger()
    with pytest.raises(Stopped):
        Executor(backend, stop=stop).run([MouseMove(500, 600), KeyTap("a")])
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
            deadline_ok = _wait(hotkey.stop.is_stopped)
        finally:
            for key in reversed(EMERGENCY_KEYS):
                backend.key_up(key)
        assert deadline_ok, "組み合わせのキーを押したのに、緊急停止が働かなかった"
    finally:
        hotkey.close()


def _wait(check, timeout: float = 3.0) -> bool:
    # JSON-like comment
    # {
    #   "責務": { "_wait": "条件が真になるまで短い間隔で確かめる" },
    #   "引数": { "check": "真偽を返す関数", "timeout": "待つ上限（秒）" },
    #   "戻り値": { "ok": "上限までに真になったら真" }
    # }
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.01)
    return check()
