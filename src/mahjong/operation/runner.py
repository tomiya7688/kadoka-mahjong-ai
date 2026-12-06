"""設定に従って入力の列を送る。緊急停止の監視、確認モード、実行器を一つにまとめる。

送る前に、緊急停止の組み合わせを監視する（押されたら、以後の入力を送らない）。
確認が有効なら、まとまりごとに承認を求める。監視は、送り終わったら必ず止める。
"""

from mahjong.operation.executor import Executor
from mahjong.operation.hotkey import EmergencyHotkey
from mahjong.operation.safety import EmergencyStop
from mahjong.operation.settings import OperationSettings


# JSON-like comment
# {
#   "責務": { "run_operation": "設定に従って入力の列を送る。緊急停止を監視し、確認モードなら承認を求める" },
#   "引数": {
#     "events": "送る入力の列",
#     "settings": "操作の設定（組み合わせ、確認モード）",
#     "backend": "送り先（キーの状態も読めること）",
#     "approve": "確認モードの承認の関数。None なら端末で聞く",
#     "interval": "緊急停止の監視の間隔（秒、正の数）"
#   },
#   "戻り値": { "sent": "実際に送った入力の列" },
#   "エラー": {
#     "Stopped": "緊急停止が働いた（止まった時点までの入力は送られている）",
#     "Declined": "確認で承認されなかった"
#   },
#   "副作用": "入力を送る。監視のスレッドを起動し、終わったら止める"
# }
def run_operation(events, settings: OperationSettings, backend, approve=None, interval: float = 0.05) -> list:
    stop = EmergencyStop()
    gate = settings.make_gate(approve=approve)
    hotkey = EmergencyHotkey(backend, keys=settings.emergency_hotkey, stop=stop, interval=interval)
    hotkey.start()
    try:
        return Executor(backend, stop=stop, gate=gate).run(events)
    finally:
        hotkey.close()
