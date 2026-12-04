"""X11（Linux）の入力のバックエンド。XTEST 拡張で、実際のポインタとキーの入力を送る。

libX11 と libXtst を ctypes で呼ぶ（追加の Python パッケージは使わない）。
入力の送信の後は XFlush で届けさせる。状態の確認（ポインタの位置・ボタン・キーの押下）も、同じライブラリで行う。
"""

import ctypes
import ctypes.util

# X のマスク（XQueryPointer の mask）。ボタン n のビットは 8 + (n - 1)
BUTTON_MASK_SHIFT = 8
KEYMAP_BYTES = 32


# JSON-like comment
# {
#   "責務": { "load_x_libraries": "libX11 と libXtst を読み、使う関数の型を決める" },
#   "戻り値": { "x11": "libX11 のハンドル", "xtst": "libXtst のハンドル" },
#   "エラー": { "OSError": "ライブラリが見つからない（X11 が入っていない環境）" }
# }
def load_x_libraries():
    x11_name = ctypes.util.find_library("X11")
    xtst_name = ctypes.util.find_library("Xtst")
    if not x11_name or not xtst_name:
        raise OSError("libX11 か libXtst が見つからない")
    x11 = ctypes.CDLL(x11_name)
    xtst = ctypes.CDLL(xtst_name)

    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x11.XDefaultRootWindow.restype = ctypes.c_ulong
    x11.XFlush.argtypes = [ctypes.c_void_p]
    x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
    x11.XStringToKeysym.restype = ctypes.c_ulong
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XKeysymToKeycode.restype = ctypes.c_ubyte
    x11.XQueryPointer.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_uint),
    ]
    x11.XQueryPointer.restype = ctypes.c_int
    x11.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char * KEYMAP_BYTES]

    xtst.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
    xtst.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
    xtst.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
    return x11, xtst


class X11Backend:
    """X11 の XTEST で入力を送るバックエンド（Backend の約束を満たす）。

    フィールド（内部）:
        _x11: libX11 のハンドル
        _xtst: libXtst のハンドル
        _dpy: 開いたディスプレイ
    """

    # JSON-like comment
    # {
    #   "責務": { "__init__": "ディスプレイを開き、XTEST の入力を送れる状態にする" },
    #   "引数": { "display_name": "ディスプレイ名（None なら環境変数 DISPLAY）" },
    #   "エラー": { "RuntimeError": "ディスプレイを開けない", "OSError": "ライブラリがない" }
    # }
    def __init__(self, display_name: str | None = None) -> None:
        self._x11, self._xtst = load_x_libraries()
        name = display_name.encode() if display_name else None
        self._dpy = self._x11.XOpenDisplay(name)
        if not self._dpy:
            raise RuntimeError("X11 のディスプレイを開けない（DISPLAY を確認する）")

    # JSON-like comment
    # {
    #   "責務": { "close": "ディスプレイを閉じる" },
    #   "副作用": "ディスプレイの接続を閉じ、以後の入力はできない"
    # }
    def close(self) -> None:
        if self._dpy:
            self._x11.XCloseDisplay(self._dpy)
            self._dpy = None

    # JSON-like comment
    # {
    #   "責務": { "_flush": "送った入力を、X サーバーに届けて処理させる" },
    #   "副作用": "XFlush と XSync を呼ぶ"
    # }
    def _flush(self) -> None:
        self._x11.XFlush(self._dpy)
        self._x11.XSync(self._dpy, 0)

    # JSON-like comment
    # {
    #   "責務": { "move": "ポインタを画面の位置（x, y）へ動かす" },
    #   "引数": { "x": "x 座標（画素）", "y": "y 座標（画素）" },
    #   "副作用": "XTEST で移動を送って届ける"
    # }
    def move(self, x: int, y: int) -> None:
        self._xtst.XTestFakeMotionEvent(self._dpy, -1, int(x), int(y), 0)
        self._flush()

    # JSON-like comment
    # {
    #   "責務": { "button_down": "マウスのボタンを押し下げる" },
    #   "引数": { "button": "ボタン番号（1 が左）" },
    #   "副作用": "XTEST で押し下げを送って届ける"
    # }
    def button_down(self, button: int) -> None:
        self._xtst.XTestFakeButtonEvent(self._dpy, button, 1, 0)
        self._flush()

    # JSON-like comment
    # {
    #   "責務": { "button_up": "マウスのボタンを離す" },
    #   "引数": { "button": "ボタン番号" },
    #   "副作用": "XTEST で離す操作を送って届ける"
    # }
    def button_up(self, button: int) -> None:
        self._xtst.XTestFakeButtonEvent(self._dpy, button, 0, 0)
        self._flush()

    # JSON-like comment
    # {
    #   "責務": { "keycode": "キーシンボル名から、キーコードを求める" },
    #   "引数": { "key": "キーシンボル名（例: a、Return）" },
    #   "戻り値": { "code": "キーコード（0 は対応するキーがないことを表す）" },
    #   "エラー": { "ValueError": "キーシンボル名が不明、またはキーコードがない" }
    # }
    def keycode(self, key: str) -> int:
        sym = self._x11.XStringToKeysym(key.encode())
        if sym == 0:
            raise ValueError(f"キーシンボル名が不明: {key}")
        code = self._x11.XKeysymToKeycode(self._dpy, sym)
        if code == 0:
            raise ValueError(f"このキーボードにないキー: {key}")
        return int(code)

    # JSON-like comment
    # {
    #   "責務": { "key_down": "キーを押し下げる" },
    #   "引数": { "key": "キーシンボル名" },
    #   "副作用": "XTEST で押し下げを送って届ける"
    # }
    def key_down(self, key: str) -> None:
        self._xtst.XTestFakeKeyEvent(self._dpy, self.keycode(key), 1, 0)
        self._flush()

    # JSON-like comment
    # {
    #   "責務": { "key_up": "キーを離す" },
    #   "引数": { "key": "キーシンボル名" },
    #   "副作用": "XTEST で離す操作を送って届ける"
    # }
    def key_up(self, key: str) -> None:
        self._xtst.XTestFakeKeyEvent(self._dpy, self.keycode(key), 0, 0)
        self._flush()

    # JSON-like comment
    # {
    #   "責務": { "pointer": "ポインタの現在の位置と、押されているボタンを読む（確認用）" },
    #   "戻り値": { "state": "(x, y, mask)。mask の Button1Mask は 1 << 8" }
    # }
    def pointer(self) -> tuple[int, int, int]:
        root = ctypes.c_ulong()
        child = ctypes.c_ulong()
        root_x, root_y, win_x, win_y = ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
        mask = ctypes.c_uint()
        self._x11.XQueryPointer(
            self._dpy, self._x11.XDefaultRootWindow(self._dpy),
            ctypes.byref(root), ctypes.byref(child),
            ctypes.byref(root_x), ctypes.byref(root_y), ctypes.byref(win_x), ctypes.byref(win_y),
            ctypes.byref(mask),
        )
        return root_x.value, root_y.value, mask.value

    # JSON-like comment
    # {
    #   "責務": { "key_is_down": "キーが今押されているかを、キーマップから読む（確認用）" },
    #   "引数": { "key": "キーシンボル名" },
    #   "戻り値": { "down": "押されていれば真" }
    # }
    def key_is_down(self, key: str) -> bool:
        keys = (ctypes.c_char * KEYMAP_BYTES)()
        self._x11.XQueryKeymap(self._dpy, keys)
        code = self.keycode(key)
        return bool((keys.raw[code // 8] >> (code % 8)) & 1)


    # JSON-like comment
    # {
    #   "責務": { "button_is_down": "マウスのボタンが今押されているかを読む（確認用）" },
    #   "引数": { "button": "ボタン番号" },
    #   "戻り値": { "down": "押されていれば真" }
    # }
    def button_is_down(self, button: int) -> bool:
        _, _, mask = self.pointer()
        return bool(mask & button_mask(button))


# JSON-like comment
# {
#   "責務": { "button_mask": "ボタン番号を、XQueryPointer のマスクのビットへ変える" },
#   "引数": { "button": "ボタン番号" },
#   "戻り値": { "mask": "そのボタンのビット" }
# }
def button_mask(button: int) -> int:
    return 1 << (BUTTON_MASK_SHIFT + button - 1)
