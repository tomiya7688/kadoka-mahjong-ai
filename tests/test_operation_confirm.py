"""確認モード（confirm.py）のテスト。画面と入力は差し替えて、OS に触らない。"""

import pytest

from mahjong.operation.confirm import (
    CONFIRM_BY_DEFAULT,
    console_approver,
    describe_event,
    describe_group,
    make_gate,
)
from mahjong.operation.events import BUTTON_LEFT, KeyTap, MouseClick, MouseMove
from mahjong.operation.executor import Executor
from mahjong.operation.backend import RecordingBackend
from mahjong.operation.safety import Declined


def test_confirm_is_on_by_default():
    # JSON-like comment
    # {
    #   "責務": { "test": "既定は確認する（安全側）" }
    # }
    assert CONFIRM_BY_DEFAULT is True


def test_each_event_is_described_in_japanese():
    # JSON-like comment
    # {
    #   "責務": { "test": "移動・クリック・キーの説明が、それぞれの内容を含む" }
    # }
    assert describe_event(MouseMove(12, 34)) == "ポインタを (12, 34) へ動かす"
    assert describe_event(MouseClick(5, 6, BUTTON_LEFT)) == f"ボタン {BUTTON_LEFT} で (5, 6) を押して離す"
    assert describe_event(KeyTap("a")) == "キー a を押して離す"


def test_unknown_event_cannot_be_described():
    # JSON-like comment
    # {
    #   "責務": { "test": "知らない入力は説明しない" },
    #   "エラー": { "TypeError": "期待される誤り" }
    # }
    with pytest.raises(TypeError):
        describe_event("not an event")


def test_group_description_lists_every_event_with_a_number():
    # JSON-like comment
    # {
    #   "責務": { "test": "まとまりの説明は件数と、番号つきの行を含む" }
    # }
    text = describe_group([MouseMove(1, 2), KeyTap("a")])
    assert "2 件" in text
    assert "1. ポインタを (1, 2) へ動かす" in text
    assert "2. キー a を押して離す" in text


@pytest.mark.parametrize("answer, expected", [("y", True), ("YES", True), ("", False), ("n", False), ("はい", False)])
def test_console_approver_accepts_only_yes(answer, expected):
    # JSON-like comment
    # {
    #   "責務": { "test": "y か yes だけ承認し、それ以外は承認しない" },
    #   "引数": { "answer": "利用者の入力", "expected": "承認の結果" }
    # }
    shown = []
    approve = console_approver(read=lambda prompt: answer, write=shown.append)
    assert approve([KeyTap("a")]) is expected
    assert shown and "キー a" in shown[0]


def test_console_approver_denies_when_input_ends():
    # JSON-like comment
    # {
    #   "責務": { "test": "入力が途切れたら承認しない（既定で拒否）" }
    # }
    def closed(prompt):
        raise EOFError

    assert console_approver(read=closed, write=lambda text: None)([KeyTap("a")]) is False


def test_disabled_confirm_gives_no_gate():
    # JSON-like comment
    # {
    #   "責務": { "test": "確認を無効にすると、確認の門は作らない" }
    # }
    assert make_gate(enabled=False) is None


def test_declined_group_is_not_sent():
    # JSON-like comment
    # {
    #   "責務": { "test": "承認されなかったまとまりは、1つも送らない" },
    #   "エラー": { "Declined": "期待される誤り" }
    # }
    backend = RecordingBackend()
    gate = make_gate(enabled=True, approve=lambda group: False)
    with pytest.raises(Declined):
        Executor(backend, gate=gate).run([KeyTap("a")])
    assert backend.log == []
