"""入力の送り先（バックエンド）の約束と、記録用のバックエンド。

バックエンドは、移動・ボタンの押し下げと離し・キーの押し下げと離しの5つを実装する。
OS ごとの実装（x11.py など）は、この約束を満たす。テストでは RecordingBackend を使い、
送られた入力の列が期待どおりかを、OS に触らずに確かめる。
"""

from typing import Protocol


class Backend(Protocol):
    """入力の送り先の約束。実装は次の5つのメソッドを持つ。

    各メソッドは、呼ばれた順に OS へ入力を送る。戻り値はない。
    """

    def move(self, x: int, y: int) -> None:
        """マウスを画面の位置（x, y）へ動かす。"""

    def button_down(self, button: int) -> None:
        """マウスのボタンを押し下げる。"""

    def button_up(self, button: int) -> None:
        """マウスのボタンを離す。"""

    def key_down(self, key: str) -> None:
        """キーを押し下げる（key は X11 のキーシンボル名）。"""

    def key_up(self, key: str) -> None:
        """キーを離す。"""


# JSON-like comment
# {
#   "責務": { "RecordingBackend": "送られた入力を、呼ばれた順に記録する（OS には送らない）" },
#   "フィールド": { "log": "（種類, 引数…）の列。例: ('move', 10, 20)、('down', 1)、('key_down', 'a')" },
#   "補足": ["テストで、入力の列が期待どおりかを確かめるために使う", "確認モードの見本表示にも使える"]
# }
class RecordingBackend:
    def __init__(self) -> None:
        self.log: list[tuple] = []

    # JSON-like comment
    # {
    #   "責務": { "move": "移動を記録する" },
    #   "引数": { "x": "x 座標", "y": "y 座標" },
    #   "副作用": "log に ('move', x, y) を追加する"
    # }
    def move(self, x: int, y: int) -> None:
        self.log.append(("move", x, y))

    # JSON-like comment
    # {
    #   "責務": { "button_down": "ボタンの押し下げを記録する" },
    #   "引数": { "button": "ボタン番号" },
    #   "副作用": "log に ('down', button) を追加する"
    # }
    def button_down(self, button: int) -> None:
        self.log.append(("down", button))

    # JSON-like comment
    # {
    #   "責務": { "button_up": "ボタンを離したことを記録する" },
    #   "引数": { "button": "ボタン番号" },
    #   "副作用": "log に ('up', button) を追加する"
    # }
    def button_up(self, button: int) -> None:
        self.log.append(("up", button))

    # JSON-like comment
    # {
    #   "責務": { "key_down": "キーの押し下げを記録する" },
    #   "引数": { "key": "キーシンボル名" },
    #   "副作用": "log に ('key_down', key) を追加する"
    # }
    def key_down(self, key: str) -> None:
        self.log.append(("key_down", key))

    # JSON-like comment
    # {
    #   "責務": { "key_up": "キーを離したことを記録する" },
    #   "引数": { "key": "キーシンボル名" },
    #   "副作用": "log に ('key_up', key) を追加する"
    # }
    def key_up(self, key: str) -> None:
        self.log.append(("key_up", key))
