"""macOS の入力のバックエンド。CoreGraphics の CGEvent で、マウスとキーを送る。

ctypes で CoreGraphics と CoreFoundation を直接呼ぶ（追加の Python パッケージは使わない）。
入力の送信には、利用者の「アクセシビリティ」などの許可が要る場合がある（許可がなければ、入力は届かない）。
macOS 以外では読み込めるが、関数の呼び出しは macOS でだけ動く。
"""

import ctypes

from mahjong.operation.events import BUTTON_LEFT, BUTTON_RIGHT

CG_PATH = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
CF_PATH = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
HID_EVENT_TAP = 0
COMBINED_SESSION_STATE = 0
HID_SYSTEM_STATE = 1
EVENT_LEFT_DOWN = 1
EVENT_LEFT_UP = 2
EVENT_RIGHT_DOWN = 3
EVENT_RIGHT_UP = 4
EVENT_MOUSE_MOVED = 5
CG_BUTTON = {BUTTON_LEFT: 0, BUTTON_RIGHT: 1}
# 修飾キーの押下を表すフラグ（kCGEventFlagMaskControl、kCGEventFlagMaskAlternate）
MODIFIER_FLAGS = {"Control_L": 1 << 18, "Alt_L": 1 << 19}
# イベントの種類: フラグの変化（kCGEventFlagsChanged）
EVENT_FLAGS_CHANGED = 12
# キーの名前から、仮想キーコード（kVK_ANSI_* など。US 配列の位置）
KEY_CODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11,
    "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21,
    "6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29, "o": 31, "u": 32, "i": 34, "p": 35,
    "l": 37, "j": 38, "k": 40, "n": 45, "m": 46, "Return": 36, "Tab": 48, "space": 49, "Escape": 53, "Control_L": 59, "Alt_L": 58,
}


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


# JSON-like comment
# {
#   "責務": { "_frameworks": "CoreGraphics と CoreFoundation を読み、使う関数の型を決める（macOS でだけ呼ぶ）" },
#   "戻り値": { "cg": "CoreGraphics のハンドル", "cf": "CoreFoundation のハンドル" }
# }
def _frameworks():
    cg = ctypes.CDLL(CG_PATH)
    cf = ctypes.CDLL(CF_PATH)
    cg.CGEventCreate.argtypes = [ctypes.c_void_p]
    cg.CGEventCreate.restype = ctypes.c_void_p
    cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
    cg.CGEventGetLocation.restype = CGPoint
    cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, CGPoint, ctypes.c_uint32]
    cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
    cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    cg.CGEventSourceKeyState.argtypes = [ctypes.c_int32, ctypes.c_uint16]
    cg.CGEventSourceKeyState.restype = ctypes.c_bool
    cg.CGEventSetType.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    cg.CGEventSetType.restype = None
    cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    cg.CGEventSetFlags.restype = None
    cg.CGEventSourceFlagsState.argtypes = [ctypes.c_int32]
    cg.CGEventSourceFlagsState.restype = ctypes.c_uint64
    cg.CGEventSourceButtonState.argtypes = [ctypes.c_int32, ctypes.c_uint32]
    cg.CGEventSourceButtonState.restype = ctypes.c_bool
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    return cg, cf


class MacBackend:
    """CGEvent で入力を送るバックエンド（Backend の約束を満たす）。

    フィールド（内部）:
        _cg: CoreGraphics のハンドル
        _cf: CoreFoundation のハンドル
        _pos: 最後に動かした位置（ボタンのイベントを、その位置で送るため）
        _held: 今押されている修飾キーのフラグ（送るイベントに設定するため）
    """

    # JSON-like comment
    # {
    #   "責務": { "__init__": "CoreGraphics を読み、入力を送れる状態にする" },
    #   "副作用": "現在のポインタの位置を、最初の位置にする"
    # }
    def __init__(self) -> None:
        self._cg, self._cf = _frameworks()
        self._pos = self.pointer()[:2]
        self._held = 0

    # JSON-like comment
    # {
    #   "責務": { "_post_mouse": "マウスのイベントを作って投稿し、解放する" },
    #   "引数": { "kind": "CGEvent のマウスの種類", "x": "x 座標", "y": "y 座標", "button": "CGマウスボタン番号" },
    #   "エラー": { "OSError": "イベントを作れなかった" }
    # }
    def _post_mouse(self, kind: int, x: int, y: int, button: int = 0) -> None:
        event = self._cg.CGEventCreateMouseEvent(None, kind, CGPoint(float(x), float(y)), button)
        if not event:
            raise OSError("CGEventCreateMouseEvent に失敗")
        self._cg.CGEventPost(HID_EVENT_TAP, event)
        self._cf.CFRelease(event)

    # JSON-like comment
    # {
    #   "責務": { "move": "ポインタを画面の位置（x, y）へ動かす" },
    #   "引数": { "x": "x 座標（画素）", "y": "y 座標（画素）" },
    #   "副作用": "移動のイベントを投稿し、最後の位置を覚える"
    # }
    def move(self, x: int, y: int) -> None:
        self._post_mouse(EVENT_MOUSE_MOVED, int(x), int(y))
        self._pos = (int(x), int(y))

    # JSON-like comment
    # {
    #   "責務": { "button_down": "マウスのボタンを押し下げる" },
    #   "引数": { "button": "ボタン番号（1 が左、3 が右）" },
    #   "エラー": { "KeyError": "知らないボタン番号" }
    # }
    def button_down(self, button: int) -> None:
        kind = EVENT_LEFT_DOWN if button == BUTTON_LEFT else EVENT_RIGHT_DOWN
        self._post_mouse(kind, *self._pos, CG_BUTTON[button])

    # JSON-like comment
    # {
    #   "責務": { "button_up": "マウスのボタンを離す" },
    #   "引数": { "button": "ボタン番号" },
    #   "エラー": { "KeyError": "知らないボタン番号" }
    # }
    def button_up(self, button: int) -> None:
        kind = EVENT_LEFT_UP if button == BUTTON_LEFT else EVENT_RIGHT_UP
        self._post_mouse(kind, *self._pos, CG_BUTTON[button])

    # JSON-like comment
    # {
    #   "責務": { "keycode": "キーの名前から、仮想キーコードを求める" },
    #   "引数": { "key": "キーの名前（KEY_CODES にあるもの）" },
    #   "戻り値": { "code": "仮想キーコード" },
    #   "エラー": { "ValueError": "対応していないキー" }
    # }
    def keycode(self, key: str) -> int:
        if key not in KEY_CODES:
            raise ValueError(f"入力できないキー: {key}")
        return KEY_CODES[key]

    # JSON-like comment
    # {
    #   "責務": { "_post_key": "キーの押し下げか離しを投稿する" },
    #   "引数": { "key": "キーの名前", "down": "押し下げなら真" },
    #   "エラー": { "ValueError": "対応していないキー", "OSError": "イベントを作れなかった" }
    # }
    def _post_key(self, key: str, down: bool) -> None:
        event = self._cg.CGEventCreateKeyboardEvent(None, self.keycode(key), down)
        if not event:
            raise OSError("CGEventCreateKeyboardEvent に失敗")
        flag = MODIFIER_FLAGS.get(key)
        if flag is not None:
            # 修飾キーは、フラグの変化（flagsChanged）として送る
            self._held = (self._held | flag) if down else (self._held & ~flag)
            self._cg.CGEventSetType(event, EVENT_FLAGS_CHANGED)
        if flag is not None or self._held:
            # 送るイベントには、今押されている修飾キーをすべて設定する（後の入力が前の修飾を消さないように）
            self._cg.CGEventSetFlags(event, self._held)
        self._cg.CGEventPost(HID_EVENT_TAP, event)
        self._cf.CFRelease(event)

    # JSON-like comment
    # {
    #   "責務": { "key_down": "キーを押し下げる" },
    #   "引数": { "key": "キーの名前" }
    # }
    def key_down(self, key: str) -> None:
        self._post_key(key, True)

    # JSON-like comment
    # {
    #   "責務": { "key_up": "キーを離す" },
    #   "引数": { "key": "キーの名前" }
    # }
    def key_up(self, key: str) -> None:
        self._post_key(key, False)

    # JSON-like comment
    # {
    #   "責務": { "pointer": "ポインタの現在の位置を読む（確認用）" },
    #   "戻り値": { "state": "(x, y, 0)。Backend の形をそろえるため、3つ目は使わない" }
    # }
    def pointer(self) -> tuple[int, int, int]:
        event = self._cg.CGEventCreate(None)
        point = self._cg.CGEventGetLocation(event)
        self._cf.CFRelease(event)
        return int(point.x), int(point.y), 0

    # JSON-like comment
    # {
    #   "責務": { "button_is_down": "マウスのボタンが今押されているかを読む（確認用）" },
    #   "引数": { "button": "ボタン番号" },
    #   "戻り値": { "down": "押されていれば真" }
    # }
    def button_is_down(self, button: int) -> bool:
        return bool(self._cg.CGEventSourceButtonState(COMBINED_SESSION_STATE, CG_BUTTON[button]))

    # JSON-like comment
    # {
    #   "責務": { "key_is_down": "キーが今押されているかを読む（確認用）" },
    #   "引数": { "key": "キーの名前" },
    #   "戻り値": { "down": "押されていれば真" }
    # }
    def key_is_down(self, key: str) -> bool:
        if bool(self._cg.CGEventSourceKeyState(COMBINED_SESSION_STATE, self.keycode(key))):
            return True
        # 修飾キー（Control・Option）は、キーごとの状態に出ないことがあるので、修飾フラグでも読む
        flag = MODIFIER_FLAGS.get(key)
        if flag is None:
            return False
        # 合成の入力は HID の状態に入るので、セッションの状態と HID の状態の両方を読む
        for state in (COMBINED_SESSION_STATE, HID_SYSTEM_STATE):
            if self._cg.CGEventSourceFlagsState(state) & flag:
                return True
        return False
