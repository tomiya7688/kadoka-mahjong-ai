"""緊急停止と確認モード。どちらも、入力を送る前に働く。

- 緊急停止: 利用者が止めたら、以後の入力を1つも送らない（送る直前に毎回確かめる）。
- 確認モード: 送る前に、利用者が承認した入力だけを送る。承認しなければ、そのまとまりは送らない。
"""

import threading
from typing import Callable


class Stopped(Exception):
    """緊急停止が働いたときの例外。以後の入力は送られない。"""


class Declined(Exception):
    """確認モードで、利用者が承認しなかったときの例外。承認されなかった入力は送られない。"""


class EmergencyStop:
    """緊急停止の状態を持つ。別のスレッドからの trigger で止められる。

    内部の状態:
        _event: 止められたかを表す threading.Event
    """

    def __init__(self) -> None:
        self._event = threading.Event()

    # JSON-like comment
    # {
    #   "責務": { "trigger": "緊急停止を働かせる（以後の入力は送られない）" },
    #   "副作用": "止めた状態にする"
    # }
    def trigger(self) -> None:
        self._event.set()

    # JSON-like comment
    # {
    #   "責務": { "reset": "止めた状態を解除する（利用者が再開を選んだときだけ使う）" },
    #   "副作用": "停止の状態を解除する"
    # }
    def reset(self) -> None:
        self._event.clear()

    # JSON-like comment
    # {
    #   "責務": { "is_stopped": "止められているかを返す（監視のテストなどで使う）" },
    #   "戻り値": { "stopped": "止められていれば真" }
    # }
    def is_stopped(self) -> bool:
        return self._event.is_set()

    # JSON-like comment
    # {
    #   "責務": { "check": "止められていれば例外を出す。入力を1つ送る前に毎回呼ぶ" },
    #   "エラー": { "Stopped": "緊急停止が働いている" }
    # }
    def check(self) -> None:
        if self._event.is_set():
            raise Stopped("緊急停止が働いたので、入力を送らない")


class ConfirmGate:
    """確認モードの承認。approve に入力のまとまりを渡し、真なら送ってよいとみなす。

    フィールド:
        approve: まとまりを受け取り、承認するなら真を返す関数
        batch: 承認の単位（1つの承認で送る入力の数）。1 なら入力ごとに承認する
    """

    # JSON-like comment
    # {
    #   "責務": { "__init__": "承認の関数と、承認の単位を決める" },
    #   "引数": {
    #     "approve": "まとまりを受け取り、承認なら真を返す関数",
    #     "batch": "承認の単位（1 以上）"
    #   },
    #   "エラー": { "ValueError": "batch が 1 未満" }
    # }
    def __init__(self, approve: Callable[[list], bool], batch: int = 1) -> None:
        if batch < 1:
            raise ValueError("batch は1以上にする")
        self.approve = approve
        self.batch = batch

    # JSON-like comment
    # {
    #   "責務": { "before": "まとまりの入力を送る前に、利用者の承認を得る" },
    #   "引数": { "group": "これから送る入力のまとまり" },
    #   "エラー": { "Declined": "承認されなかった" }
    # }
    def before(self, group: list) -> None:
        if not self.approve(group):
            raise Declined("確認モードで承認されなかったので、入力を送らない")
