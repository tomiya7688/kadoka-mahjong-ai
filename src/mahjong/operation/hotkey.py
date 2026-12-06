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
# 利用者が指定できるキーの名前（3つのOSの対応表がすべて持つもの）。英数字は1文字で指定する
NAMED_HOTKEY_KEYS = frozenset({"Control_L", "Alt_L", "Escape", "Return", "Tab", "space"})
# 組み合わせに必要な最少のキー数（1つだけだと、普段の操作で誤って止まるため）
MIN_HOTKEY_KEYS = 2


# JSON-like comment
# {
#   "責務": { "is_known_key": "キーの名前が、3つのOSで送れる名前（英数字の1文字を含む）かを確かめる" },
#   "引数": { "name": "キーの名前" },
#   "戻り値": { "known": "送れる名前なら真" }
# }
def is_known_key(name: str) -> bool:
    return name in NAMED_HOTKEY_KEYS or (len(name) == 1 and name.isascii() and name.isalnum())


# JSON-like comment
# {
#   "責務": { "parse_hotkey": "利用者が書いた組み合わせの文字列（例: Control_L+Alt_L+Escape）を、キーの名前の組に変える。不正なら誤りにする" },
#   "引数": { "text": "キーを + でつないだ文字列" },
#   "戻り値": { "keys": "キーの名前のタプル（書いた順）" },
#   "エラー": {
#     "ValueError": "空、未知のキー、重複、キーが MIN_HOTKEY_KEYS 未満のいずれか"
#   }
# }
def parse_hotkey(text: str) -> tuple:
    names = [part.strip() for part in text.split("+")]
    if any(not name for name in names):
        raise ValueError("緊急停止のキーに空の名前がある")
    for name in names:
        if not is_known_key(name):
            raise ValueError(f"緊急停止に使えないキー: {name}")
    if len(set(names)) != len(names):
        raise ValueError("緊急停止のキーが重複している")
    if len(names) < MIN_HOTKEY_KEYS:
        raise ValueError(f"緊急停止のキーは {MIN_HOTKEY_KEYS} つ以上にする")
    return tuple(names)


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
