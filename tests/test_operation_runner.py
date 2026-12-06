"""設定に従って入力を送る実行の入口（runner.py）のテスト。OS に触らない（偽のキー状態を使う）。"""

import time

import pytest

from mahjong.operation.backend import RecordingBackend
from mahjong.operation.events import KeyTap
from mahjong.operation.runner import run_operation
from mahjong.operation.safety import Declined, Stopped
from mahjong.operation.settings import OperationSettings


class HeldKeysBackend(RecordingBackend):
    # JSON-like comment
    # {
    #   "責務": { "HeldKeysBackend": "記録するバックエンドに、押されているキーの状態を足したもの（テスト用）" },
    #   "フィールド": { "held": "押されているとみなすキーの集合" }
    # }
    def __init__(self, held=()):
        super().__init__()
        self.held = set(held)

    def key_is_down(self, key: str) -> bool:
        return key in self.held


def test_events_are_sent_when_nothing_is_held():
    # JSON-like comment
    # {
    #   "責務": { "test": "緊急停止の組み合わせが押されていなければ、すべての入力を送る（確認は無効）" }
    # }
    backend = HeldKeysBackend()
    settings = OperationSettings(confirm=False)
    events = [KeyTap("a"), KeyTap("b")]
    assert run_operation(events, settings, backend) == events
    assert [entry for entry in backend.log if entry[0] == "key_down"] == [("key_down", "a"), ("key_down", "b")]


def test_declined_batch_is_not_sent():
    # JSON-like comment
    # {
    #   "責務": { "test": "確認で承認されなければ、そのまとまりを送らない" },
    #   "エラー": { "Declined": "期待される誤り" }
    # }
    backend = HeldKeysBackend()
    with pytest.raises(Declined):
        run_operation([KeyTap("a")], OperationSettings(confirm=True), backend, approve=lambda group: False)
    assert backend.log == []


def test_hotkey_held_before_sending_stops_the_run():
    # JSON-like comment
    # {
    #   "責務": { "test": "組み合わせが押されていると、入力を送る途中で止まる（以後は送らない）" },
    #   "エラー": { "Stopped": "期待される誤り" }
    # }
    settings = OperationSettings(confirm=True)
    backend = HeldKeysBackend(held=settings.emergency_hotkey)

    def slow_approve(group):
        time.sleep(0.2)
        return True

    with pytest.raises(Stopped):
        run_operation([KeyTap("a"), KeyTap("b"), KeyTap("c")], settings, backend, approve=slow_approve, interval=0.01)
    sent = [entry for entry in backend.log if entry[0] == "key_down"]
    assert len(sent) < 3


def test_hotkey_monitor_is_stopped_after_the_run():
    # JSON-like comment
    # {
    #   "責務": { "test": "送り終わったあと、組み合わせの監視のスレッドは残らない" }
    # }
    import threading

    before = {t.name for t in threading.enumerate()}
    run_operation([KeyTap("a")], OperationSettings(confirm=False), HeldKeysBackend())
    time.sleep(0.05)
    after = {t.name for t in threading.enumerate()}
    assert "emergency-hotkey" not in after - before
