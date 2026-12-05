"""緊急停止のキーの組み合わせを監視する。組み合わせが押されたら、緊急停止を働かせる。

監視は、バックエンドの key_is_down を一定の間隔で読む（OS のグローバルなキーの取得は使わない）。
そのため、どのOSでも同じ仕組みで動き、テストもできる。
既定の組み合わせは Control + Alt + Escape。利用者が変えられる。
"""

import threading
import time

from mahjong.operation.backend import Backend
from mahjong.operation.safety import EmergencyStop

# 既定の緊急停止の組み合わせ（X11 のキーシンボル名。Windows と macOS も同じ名前を使う）
EMERGENCY_KEYS = ("Control_L", "Alt_L", "Escape")


class EmergencyHotkey:
    """組み合わせのキーがすべて押されたら、緊急停止（EmergencyStop）を働かせる監視。

    フィールド:
        backend: キーの状態を読むバックエンド
        keys: 組み合わせのキー（すべて同時に押されたら働く）
        stop: 働かせる緊急停止
        interval: 監視の間隔（秒）
        fired: 組み合わせが押されて、停止を働かせたら真
    """

    # JSON-like comment
    # {
    #   "責務": { "__init__": "監視の設定を受け取る" },
    #   "引数": {
    #     "backend": "キーの状態を読むバックエンド",
    #     "keys": "組み合わせのキー（1つ以上）",
    #     "stop": "働かせる緊急停止。None なら新しく作る",
    #     "interval": "監視の間隔（秒、正の数）"
    #   },
    #   "エラー": { "ValueError": "キーが空、または間隔が正でない" }
    # }
    def __init__(self, backend: Backend, keys=EMERGENCY_KEYS, stop: EmergencyStop | None = None,
                 interval: float = 0.05) -> None:
        if not keys:
            raise ValueError("緊急停止のキーを1つ以上指定する")
        if interval <= 0:
            raise ValueError("監視の間隔は正の数にする")
        self.backend = backend
        self.keys = tuple(keys)
        self.stop = stop if stop is not None else EmergencyStop()
        self.interval = interval
        self.fired = False
        self._quit = threading.Event()
        self._thread: threading.Thread | None = None

    # JSON-like comment
    # {
    #   "責務": { "pressed": "組み合わせのキーがすべて押されているかを読む" },
    #   "戻り値": { "down": "すべて押されていれば真" }
    # }
    def pressed(self) -> bool:
        return all(self.backend.key_is_down(key) for key in self.keys)

    # JSON-like comment
    # {
    #   "責務": { "_watch": "組み合わせが押されるまで、一定の間隔で状態を読む（別のスレッドで動く）" },
    #   "処理": ["組み合わせが押されたら、緊急停止を働かせて終わる", "終了を頼まれたら終わる"],
    #   "副作用": "押されたとき、stop を働かせ、fired を真にする"
    # }
    def _watch(self) -> None:
        while not self._quit.is_set():
            if self.pressed():
                self.fired = True
                self.stop.trigger()
                return
            time.sleep(self.interval)

    # JSON-like comment
    # {
    #   "責務": { "start": "監視を別のスレッドで始める（既に始まっていれば何もしない）" },
    #   "副作用": "監視のスレッドを起動する（デーモン）"
    # }
    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._watch, name="emergency-hotkey", daemon=True)
        self._thread.start()

    # JSON-like comment
    # {
    #   "責務": { "close": "監視を終わらせる（停止の状態は変えない）" },
    #   "副作用": "監視のスレッドに終了を頼み、待つ"
    # }
    def close(self) -> None:
        self._quit.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
