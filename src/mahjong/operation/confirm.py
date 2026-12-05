"""確認モードの既定値、入力の説明、対話での承認。

既定では確認する（安全側）。利用者が無効にしたときだけ、承認を求めずに送る。
承認の表示は、これから送る入力を日本語で並べ、「送りますか」と聞く。
入力と出力は差し替えられるので、テストは画面なしで行える。
"""

from typing import Callable

from mahjong.operation.events import KeyTap, MouseClick, MouseMove
from mahjong.operation.safety import ConfirmGate

# 確認モードの既定値。安全側に倒して、既定では確認する
CONFIRM_BY_DEFAULT = True


# JSON-like comment
# {
#   "責務": { "describe_event": "1つの入力を、利用者が読める日本語の1行にする" },
#   "引数": { "event": "移動・クリック・キーのいずれかの入力" },
#   "戻り値": { "text": "説明の1行" },
#   "エラー": { "TypeError": "知らない種類の入力" }
# }
def describe_event(event) -> str:
    if isinstance(event, MouseMove):
        return f"ポインタを ({event.x}, {event.y}) へ動かす"
    if isinstance(event, MouseClick):
        return f"ボタン {event.button} で ({event.x}, {event.y}) を押して離す"
    if isinstance(event, KeyTap):
        return f"キー {event.key} を押して離す"
    raise TypeError(f"知らない入力イベント: {event!r}")


# JSON-like comment
# {
#   "責務": { "describe_group": "これから送るまとまりを、番号つきの複数行の文章にする" },
#   "引数": { "group": "入力のまとまり" },
#   "戻り値": { "text": "複数行の説明" }
# }
def describe_group(group: list) -> str:
    lines = [f"送る入力（{len(group)} 件）:"]
    lines += [f"  {i}. {describe_event(event)}" for i, event in enumerate(group, start=1)]
    return "\n".join(lines)


# JSON-like comment
# {
#   "責務": { "console_approver": "まとまりの説明を表示し、利用者に「送りますか」と聞いて、y か yes のときだけ承認する" },
#   "引数": {
#     "read": "1行の入力を返す関数（既定は input）",
#     "write": "表示する関数（既定は print）"
#   },
#   "戻り値": { "approve": "まとまりを受け取り、承認なら真を返す関数" },
#   "補足": "入力が途切れた（EOF）ときや、y 以外のときは承認しない（既定で拒否）"
# }
def console_approver(read: Callable[[str], str] = input, write: Callable[[str], None] = print) -> Callable[[list], bool]:
    def approve(group: list) -> bool:
        write(describe_group(group))
        try:
            answer = read("送りますか？ [y/N]: ")
        except EOFError:
            return False
        return answer.strip().lower() in ("y", "yes")

    return approve


# JSON-like comment
# {
#   "責務": { "make_gate": "確認モードの有効・無効に応じて、確認の門を作る（無効なら None）" },
#   "引数": {
#     "enabled": "確認するか（既定は CONFIRM_BY_DEFAULT）",
#     "batch": "承認の単位（1 以上）",
#     "approve": "承認の関数。None なら対話の承認を使う"
#   },
#   "戻り値": { "gate": "確認の門、または無効のとき None" },
#   "エラー": { "ValueError": "batch が 1 未満" }
# }
def make_gate(enabled: bool = CONFIRM_BY_DEFAULT, batch: int = 1, approve: Callable[[list], bool] | None = None):
    if not enabled:
        return None
    return ConfirmGate(approve if approve is not None else console_approver(), batch=batch)
