"""緊急停止のキーの組み合わせ（EmergencyHotkey）のテスト。OS に触らず、押下の状態を偽って確かめる。"""

import time

import pytest

from mahjong.operation.hotkey import EMERGENCY_KEYS, EmergencyHotkey


class FakeKeys:
    # JSON-like comment
    # {
    #   "責務": { "FakeKeys": "押されているキーの集合を持つ、キーの状態の偽物" },
    #   "フィールド": { "down": "押されているキーの集合" }
    # }
    def __init__(self) -> None:
        self.down: set[str] = set()

    # JSON-like comment
    # {
    #   "責務": { "key_is_down": "キーが押されているかを返す" },
    #   "引数": { "key": "キーの名前" },
    #   "戻り値": { "down": "押されていれば真" }
    # }
    def key_is_down(self, key: str) -> bool:
        return key in self.down


def wait_for(check, timeout: float = 2.0) -> bool:
    # JSON-like comment
    # {
    #   "責務": { "wait_for": "条件が真になるまで短い間隔で確かめる" },
    #   "引数": { "check": "真偽を返す関数", "timeout": "待つ上限（秒）" },
    #   "戻り値": { "ok": "上限までに真になったら真" }
    # }
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.01)
    return check()


def test_all_keys_pressed_together_trigger_the_emergency_stop():
    keys = FakeKeys()
    hotkey = EmergencyHotkey(keys, interval=0.005)
    hotkey.start()
    try:
        keys.down.update(EMERGENCY_KEYS)
        assert wait_for(hotkey.stop.is_stopped)
        assert hotkey.fired
    finally:
        hotkey.close()


def test_a_partial_combination_does_not_trigger():
    keys = FakeKeys()
    hotkey = EmergencyHotkey(keys, interval=0.005)
    hotkey.start()
    try:
        keys.down.update(EMERGENCY_KEYS[:-1])
        time.sleep(0.1)
        assert not hotkey.stop.is_stopped()
        assert not hotkey.fired
    finally:
        hotkey.close()


def test_empty_keys_and_bad_interval_are_rejected():
    with pytest.raises(ValueError):
        EmergencyHotkey(FakeKeys(), keys=())
    with pytest.raises(ValueError):
        EmergencyHotkey(FakeKeys(), interval=0)
