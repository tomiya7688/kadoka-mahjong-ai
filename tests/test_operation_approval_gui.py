"""確認の窓（approval_gui.py）のテスト。ダイアログは偽物に差し替えて、画面は開かない。"""

from mahjong.operation.approval_gui import make_dialog_approver
from mahjong.operation.events import KeyTap, MouseMove


def test_dialog_shows_the_group_and_asks_whether_to_send():
    # JSON-like comment
    # {
    #   "責務": { "test": "ダイアログには、送る入力の説明と「送りますか」の問いが出る" }
    # }
    shown = []

    def fake_ask(title, text):
        shown.append((title, text))
        return True

    approve = make_dialog_approver(ask=fake_ask)
    assert approve([MouseMove(1, 2), KeyTap("a")]) is True
    title, text = shown[0]
    assert title == "操作の確認"
    assert "2 件" in text and "1. ポインタを (1, 2) へ動かす" in text and "送りますか" in text


def test_no_answer_declines_the_group():
    # JSON-like comment
    # {
    #   "責務": { "test": "いいえを選んだら承認しない" }
    # }
    assert make_dialog_approver(ask=lambda title, text: False)([KeyTap("a")]) is False


def test_dialog_result_is_a_bool():
    # JSON-like comment
    # {
    #   "責務": { "test": "ダイアログの結果が真偽でなくても、承認は真偽で返す" }
    # }
    assert make_dialog_approver(ask=lambda title, text: "yes")([KeyTap("a")]) is True
