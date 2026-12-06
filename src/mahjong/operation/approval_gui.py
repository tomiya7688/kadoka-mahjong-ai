"""確認モードの承認を、窓（ダイアログ）で行う。

承認の内容は、confirm.py の describe_group で作る（端末の承認と同じ文）。
ダイアログの呼び出しは差し替えられる。既定の呼び出しは tkinter の messagebox（使うときだけ読む）。
"""

from typing import Callable

from mahjong.operation.confirm import describe_group


# JSON-like comment
# {
#   "責務": { "tk_ask_yes_no": "tkinter の確認ダイアログを開き、はい（真）かいいえ（偽）を返す（使うときだけ tkinter を読む）" },
#   "引数": { "title": "ダイアログの題", "text": "表示する文" },
#   "戻り値": { "yes": "はいを選んだら真" },
#   "エラー": { "ImportError": "tkinter が無い環境" }
# }
def tk_ask_yes_no(title: str, text: str) -> bool:
    from tkinter import messagebox

    return bool(messagebox.askyesno(title, text))


# JSON-like comment
# {
#   "責務": { "make_dialog_approver": "まとまりの説明をダイアログに出し、はいのときだけ承認する関数を作る" },
#   "引数": { "ask": "題と文を受け取り、はい（真）かいいえ（偽）を返す関数（既定は tk_ask_yes_no）" },
#   "戻り値": { "approve": "まとまりを受け取り、承認なら真を返す関数" }
# }
def make_dialog_approver(ask: Callable[[str, str], bool] = tk_ask_yes_no) -> Callable[[list], bool]:
    def approve(group: list) -> bool:
        text = describe_group(group) + "\n\n送りますか？"
        return bool(ask("操作の確認", text))

    return approve
