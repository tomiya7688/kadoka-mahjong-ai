"""操作の層のテスト（OS に触らない）: 座標の変換、入力の列、緊急停止、確認モード。

入力の列は RecordingBackend で記録して、期待どおりかを確かめる。実際の入力は test_operation_x11.py で確かめる。
"""

import pytest

from mahjong.operation.backend import RecordingBackend
from mahjong.operation.events import KeyTap, MouseClick, MouseMove, click_events
from mahjong.operation.executor import Executor, dispatch
from mahjong.operation.geometry import OutOfRegionError, Rect, to_screen
from mahjong.operation.safety import ConfirmGate, Declined, EmergencyStop, Stopped


def region_400x200():
    # JSON-like comment
    # {
    #   "責務": { "region_400x200": "テスト用の画面の範囲（左上 (100, 50)、400×200）を作る" },
    #   "戻り値": { "rect": "範囲" }
    # }
    return Rect(100, 50, 400, 200)


def test_to_screen_maps_pixel_centres_proportionally():
    # 40×20 の画像を 400×200 の範囲へ10倍で映す。画素の中心を写す
    assert to_screen(0, 0, (40, 20), region_400x200()) == (105, 55)
    assert to_screen(39, 19, (40, 20), region_400x200()) == (495, 245)


def test_to_screen_rejects_positions_outside_the_image():
    with pytest.raises(OutOfRegionError):
        to_screen(40, 0, (40, 20), region_400x200())
    with pytest.raises(OutOfRegionError):
        to_screen(-1, 0, (40, 20), region_400x200())


def test_rect_needs_positive_size():
    with pytest.raises(ValueError):
        Rect(0, 0, 0, 10)


def test_click_events_are_move_then_left_click_at_the_same_point():
    assert click_events(10, 5, (40, 20), region_400x200()) == [MouseMove(205, 105), MouseClick(205, 105, 1)]


def test_executor_sends_exactly_the_expected_input_sequence():
    backend = RecordingBackend()
    events = click_events(10, 5, (40, 20), region_400x200()) + [KeyTap("a")]
    sent = Executor(backend).run(events)
    assert sent == events
    assert backend.log == [
        ("move", 205, 105), ("down", 1), ("up", 1),
        ("key_down", "a"), ("key_up", "a"),
    ]


def test_emergency_stop_before_run_sends_nothing():
    backend = RecordingBackend()
    stop = EmergencyStop()
    stop.trigger()
    with pytest.raises(Stopped):
        Executor(backend, stop=stop).run([MouseMove(1, 1)])
    assert backend.log == []


def test_emergency_stop_during_run_keeps_later_inputs_from_being_sent():
    class StopAfterMove(RecordingBackend):
        # JSON-like comment
        # {
        #   "責務": { "move": "移動を記録した後に、緊急停止を働かせる（操作中の停止を模す）" },
        #   "副作用": "記録し、緊急停止の状態にする"
        # }
        def move(self, x, y):
            super().move(x, y)
            stop.trigger()

    stop = EmergencyStop()
    backend = StopAfterMove()
    with pytest.raises(Stopped):
        Executor(backend, stop=stop).run([MouseMove(7, 8), MouseClick(7, 8, 1)])
    assert backend.log == [("move", 7, 8)]


def test_confirm_gate_declined_sends_nothing():
    backend = RecordingBackend()
    gate = ConfirmGate(approve=lambda group: False)
    with pytest.raises(Declined):
        Executor(backend, gate=gate).run([MouseMove(1, 2), MouseClick(1, 2, 1)])
    assert backend.log == []


def test_confirm_gate_approves_by_batch_and_stops_at_the_refused_batch():
    backend = RecordingBackend()
    asked = []

    def approve(group):
        # JSON-like comment
        # {
        #   "責務": { "approve": "まとまりの大きさを記録し、1回目だけ承認する" },
        #   "引数": { "group": "承認を求められたまとまり" },
        #   "戻り値": { "ok": "1回目だけ真" }
        # }
        asked.append(len(group))
        return len(asked) == 1

    events = [MouseMove(1, 2), MouseClick(1, 2, 1), KeyTap("a")]
    with pytest.raises(Declined):
        Executor(backend, gate=ConfirmGate(approve, batch=2)).run(events)
    assert asked == [2, 1]
    # 1回目のまとまり（移動とクリック）だけが送られる
    assert backend.log == [("move", 1, 2), ("down", 1), ("up", 1)]


def test_confirm_gate_batch_must_be_positive():
    with pytest.raises(ValueError):
        ConfirmGate(lambda group: True, batch=0)


def test_dispatch_rejects_unknown_events():
    with pytest.raises(TypeError):
        dispatch("move", RecordingBackend())
