"""Windows の入力のバックエンド。user32 の SetCursorPos と SendInput で、マウスとキーを送る。

ctypes で user32 を直接呼ぶ（追加の Python パッケージは使わない）。
移動は SetCursorPos（画面の絶対座標）、ボタンとキーは SendInput で送る。
Windows 以外では読み込めるが、関数の呼び出しは Windows でだけ動く。
"""

import ctypes
from ctypes import wintypes

from mahjong.operation.events import BUTTON_LEFT, BUTTON_RIGHT

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
KEYEVENTF_KEYUP = 0x0002
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
# キーの名前から仮想キーコード（名前付きのキーだけ。1文字のキーは VkKeyScan で求める）
NAMED_KEYS = {"Return": 0x0D, "Escape": 0x1B, "space": 0x20, "Tab": 0x09, "Control_L": 0xA2, "Alt_L": 0xA4}
BUTTON_FLAGS = {BUTTON_LEFT: (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
                BUTTON_RIGHT: (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP)}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _InputUnion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


# JSON-like comment
# {
#   "責務": { "_user32": "user32.dll を読み、使う関数の型を決める（Windows でだけ呼ぶ）" },
#   "戻り値": { "user32": "user32 のハンドル" }
# }
def _user32():
    lib = ctypes.WinDLL("user32", use_last_error=True)
    lib.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    lib.SendInput.restype = wintypes.UINT
    lib.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.SetCursorPos.restype = wintypes.BOOL
    lib.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    lib.GetCursorPos.restype = wintypes.BOOL
    lib.VkKeyScanW.argtypes = [wintypes.WCHAR]
    lib.VkKeyScanW.restype = ctypes.c_short
    lib.GetAsyncKeyState.argtypes = [ctypes.c_int]
    lib.GetAsyncKeyState.restype = ctypes.c_short
    return lib


class WindowsBackend:
    """SendInput と SetCursorPos で入力を送るバックエンド（Backend の約束を満たす）。

    フィールド（内部）:
        _user32: user32 のハンドル
    """

    # JSON-like comment
    # {
    #   "責務": { "__init__": "user32 を読み、入力を送れる状態にする" },
    #   "エラー": { "OSError": "Windows ではない、または user32 が読めない" }
    # }
    def __init__(self) -> None:
        self._user32 = _user32()

    # JSON-like comment
    # {
    #   "責務": { "_send": "1つの入力を送り、受け付けられたかを確かめる" },
    #   "引数": { "item": "INPUT の構造体" },
    #   "エラー": { "OSError": "SendInput が受け付けなかった（UIPI などで阻まれた可能性）" }
    # }
    def _send(self, item: INPUT) -> None:
        sent = self._user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(INPUT))
        if sent != 1:
            raise OSError(f"SendInput が入力を受け付けなかった（エラー {ctypes.get_last_error()}）")

    # JSON-like comment
    # {
    #   "責務": { "move": "ポインタを画面の位置（x, y）へ動かす" },
    #   "引数": { "x": "x 座標（画素）", "y": "y 座標（画素）" },
    #   "エラー": { "OSError": "位置を変えられなかった" }
    # }
    def move(self, x: int, y: int) -> None:
        if not self._user32.SetCursorPos(int(x), int(y)):
            raise OSError(f"SetCursorPos に失敗（エラー {ctypes.get_last_error()}）")

    # JSON-like comment
    # {
    #   "責務": { "button_down": "マウスのボタンを押し下げる" },
    #   "引数": { "button": "ボタン番号（1 が左、3 が右）" },
    #   "エラー": { "ValueError": "知らないボタン番号" }
    # }
    def button_down(self, button: int) -> None:
        self._send(self._mouse(BUTTON_FLAGS[button][0]))

    # JSON-like comment
    # {
    #   "責務": { "button_up": "マウスのボタンを離す" },
    #   "引数": { "button": "ボタン番号" },
    #   "エラー": { "ValueError": "知らないボタン番号" }
    # }
    def button_up(self, button: int) -> None:
        self._send(self._mouse(BUTTON_FLAGS[button][1]))

    # JSON-like comment
    # {
    #   "責務": { "_mouse": "マウスのボタンの操作を表す INPUT を作る" },
    #   "引数": { "flags": "MOUSEEVENTF_* のフラグ" },
    #   "戻り値": { "item": "INPUT の構造体" }
    # }
    def _mouse(self, flags: int) -> INPUT:
        item = INPUT()
        item.type = INPUT_MOUSE
        item.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
        return item

    # JSON-like comment
    # {
    #   "責務": { "virtual_key": "キーの名前から、仮想キーコードを求める" },
    #   "引数": { "key": "1文字のキー、または NAMED_KEYS の名前" },
    #   "戻り値": { "vk": "仮想キーコード" },
    #   "エラー": { "ValueError": "このキーボードで入力できないキー" }
    # }
    def virtual_key(self, key: str) -> int:
        if key in NAMED_KEYS:
            return NAMED_KEYS[key]
        if len(key) == 1:
            result = self._user32.VkKeyScanW(key)
            if result != -1:
                return result & 0xFF
        raise ValueError(f"入力できないキー: {key}")

    # JSON-like comment
    # {
    #   "責務": { "key_down": "キーを押し下げる" },
    #   "引数": { "key": "キーの名前" },
    #   "エラー": { "ValueError": "入力できないキー" }
    # }
    def key_down(self, key: str) -> None:
        self._send(self._keyboard(self.virtual_key(key), 0))

    # JSON-like comment
    # {
    #   "責務": { "key_up": "キーを離す" },
    #   "引数": { "key": "キーの名前" },
    #   "エラー": { "ValueError": "入力できないキー" }
    # }
    def key_up(self, key: str) -> None:
        self._send(self._keyboard(self.virtual_key(key), KEYEVENTF_KEYUP))

    # JSON-like comment
    # {
    #   "責務": { "_keyboard": "キーの操作を表す INPUT を作る" },
    #   "引数": { "vk": "仮想キーコード", "flags": "KEYEVENTF_* のフラグ" },
    #   "戻り値": { "item": "INPUT の構造体" }
    # }
    def _keyboard(self, vk: int, flags: int) -> INPUT:
        item = INPUT()
        item.type = INPUT_KEYBOARD
        item.ki = KEYBDINPUT(vk, 0, flags, 0, 0)
        return item

    # JSON-like comment
    # {
    #   "責務": { "pointer": "ポインタの現在の位置を読む（確認用）" },
    #   "戻り値": { "state": "(x, y, 0)。Backend の形をそろえるため、3つ目は使わない" }
    # }
    def pointer(self) -> tuple[int, int, int]:
        point = wintypes.POINT()
        if not self._user32.GetCursorPos(ctypes.byref(point)):
            raise OSError(f"GetCursorPos に失敗（エラー {ctypes.get_last_error()}）")
        return point.x, point.y, 0

    # JSON-like comment
    # {
    #   "責務": { "button_is_down": "マウスのボタンが今押されているかを読む（確認用）" },
    #   "引数": { "button": "ボタン番号" },
    #   "戻り値": { "down": "押されていれば真" }
    # }
    def button_is_down(self, button: int) -> bool:
        vk = VK_LBUTTON if button == BUTTON_LEFT else VK_RBUTTON
        return bool(self._user32.GetAsyncKeyState(vk) & 0x8000)

    # JSON-like comment
    # {
    #   "責務": { "key_is_down": "キーが今押されているかを読む（確認用）" },
    #   "引数": { "key": "キーの名前" },
    #   "戻り値": { "down": "押されていれば真" }
    # }
    def key_is_down(self, key: str) -> bool:
        return bool(self._user32.GetAsyncKeyState(self.virtual_key(key)) & 0x8000)
