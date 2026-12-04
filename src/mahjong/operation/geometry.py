"""画面の座標の変換: 画像の上の位置を、画面の上の位置へ変える。

認識が返す位置は、取り込んだ画像の画素で表す。画面へ送る位置は、画面の上の画素（左上が原点）で表す。
画像の大きさと、画像が映している画面の範囲（領域）から、比例で求める。
"""

from dataclasses import dataclass


class OutOfRegionError(ValueError):
    """変換した位置が、画面の範囲の外に出たときの例外。"""


@dataclass(frozen=True)
class Rect:
    """画面の上の長方形の範囲。単位は画素。

    フィールド:
        left: 左端の x 座標
        top: 上端の y 座標
        width: 幅（1以上）
        height: 高さ（1以上）
    """

    left: int
    top: int
    width: int
    height: int

    def __post_init__(self) -> None:
        # 幅と高さは1以上でなければ、位置の変換が意味を持たない
        if self.width < 1 or self.height < 1:
            raise ValueError("幅と高さは1以上にする")

    def contains(self, x: int, y: int) -> bool:
        """座標（x, y）が範囲の中にあるかを返す。右と下の端は含まない。"""
        return self.left <= x < self.left + self.width and self.top <= y < self.top + self.height


# JSON-like comment
# {
#   "責務": { "to_screen": "画像の上の位置を、画面の上の位置へ比例で変換する" },
#   "処理": [
#     "画素の中心の位置を、領域の大きさに比例させる",
#     "整数の画素にする（切り捨て）",
#     "変換後の位置が領域の外なら例外にする（誤った場所を押さないため）"
#   ],
#   "引数": {
#     "x": "画像の上の x 座標（画素）",
#     "y": "画像の上の y 座標（画素）",
#     "image_size": "画像の大きさ（幅、高さ）",
#     "region": "画像が映している画面の範囲"
#   },
#   "戻り値": { "point": "画面の上の（x, y）" },
#   "エラー": { "OutOfRegionError": "画像の範囲の外の位置、または変換後に領域の外に出た位置" }
# }
def to_screen(x: int, y: int, image_size: tuple[int, int], region: Rect) -> tuple[int, int]:
    image_w, image_h = image_size
    if not (0 <= x < image_w and 0 <= y < image_h):
        raise OutOfRegionError(f"画像の範囲の外: ({x}, {y}) / {image_size}")
    sx = region.left + int((x + 0.5) * region.width / image_w)
    sy = region.top + int((y + 0.5) * region.height / image_h)
    if not region.contains(sx, sy):
        raise OutOfRegionError(f"領域の外: ({sx}, {sy}) / {region}")
    return sx, sy
