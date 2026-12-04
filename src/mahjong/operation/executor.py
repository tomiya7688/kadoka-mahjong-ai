"""入力イベントの列を、バックエンドへ順に送る実行器。

送る前に、緊急停止を確かめ、確認モードの承認を得る。送った入力の列を返すので、結果を検査できる。
"""

from mahjong.operation.backend import Backend
from mahjong.operation.events import KeyTap, MouseClick, MouseMove
from mahjong.operation.safety import ConfirmGate, EmergencyStop


# JSON-like comment
# {
#   "責務": { "dispatch": "1つの入力イベントを、バックエンドの対応する操作に変える" },
#   "処理": [
#     "MouseMove は move を呼ぶ",
#     "MouseClick は button_down の後に button_up を呼ぶ（位置は直前の MouseMove で合わせてある）",
#     "KeyTap は key_down の後に key_up を呼ぶ"
#   ],
#   "引数": { "event": "入力イベント", "backend": "送り先" },
#   "エラー": { "TypeError": "知らない種類のイベント" }
# }
def dispatch(event, backend: Backend) -> None:
    if isinstance(event, MouseMove):
        backend.move(event.x, event.y)
    elif isinstance(event, MouseClick):
        backend.button_down(event.button)
        backend.button_up(event.button)
    elif isinstance(event, KeyTap):
        backend.key_down(event.key)
        backend.key_up(event.key)
    else:
        raise TypeError(f"知らない入力イベント: {event!r}")


class Executor:
    """入力イベントの列を、順に送る。

    フィールド:
        backend: 送り先
        stop: 緊急停止（既定は止まらない状態）
        gate: 確認モード（None なら承認を求めない）
    """

    # JSON-like comment
    # {
    #   "責務": { "__init__": "送り先と、緊急停止・確認モードの設定を受け取る" },
    #   "引数": {
    #     "backend": "送り先",
    #     "stop": "緊急停止。None なら新しく作る",
    #     "gate": "確認モード。None なら承認を求めない"
    #   }
    # }
    def __init__(self, backend: Backend, stop: EmergencyStop | None = None, gate: ConfirmGate | None = None) -> None:
        self.backend = backend
        self.stop = stop if stop is not None else EmergencyStop()
        self.gate = gate

    # JSON-like comment
    # {
    #   "責務": { "run": "入力イベントの列を、順に送る" },
    #   "処理": [
    #     "確認モードの単位（batch）ごとに、まとまりを区切る",
    #     "まとまりごとに承認を得る（確認モードのとき）",
    #     "入力を1つ送る前に、緊急停止を確かめる",
    #     "送った入力を記録する"
    #   ],
    #   "引数": { "events": "入力イベントの列" },
    #   "戻り値": { "sent": "実際に送った入力イベントの列（途中で止まれば、そこまで）" },
    #   "エラー": {
    #     "Stopped": "緊急停止が働いた（そこから先は送らない）",
    #     "Declined": "確認モードで承認されなかった（そのまとまりは送らない）"
    #   }
    # }
    def run(self, events) -> list:
        events = list(events)
        batch = self.gate.batch if self.gate is not None else 1
        sent: list = []
        for start in range(0, len(events), batch):
            group = events[start:start + batch]
            self.stop.check()
            if self.gate is not None:
                self.gate.before(group)
            for event in group:
                self.stop.check()
                dispatch(event, self.backend)
                sent.append(event)
        return sent
