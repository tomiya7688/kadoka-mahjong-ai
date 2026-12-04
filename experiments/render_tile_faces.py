"""牌の絵のSVGを、Chromium（ヘッドレス）で PNG に描く。

描画は1枚ずつではなく、全部を1ページに並べて1回のスクリーンショットにする（起動の回数を減らすため）。
出力の PNG は、牌1枚ごとに 150×200 の大きさで、フォルダ `<出力>/<デザイン名>/` に保存する。

使い方:
    CHROME=/path/to/chrome python3 experiments/render_tile_faces.py <出力フォルダ>

既定の Chromium は、CI やこの環境に入っている場所（/opt/pw-browsers）を使う。
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent
FACES = ROOT / "tile_faces"
CELL_W, CELL_H = 150, 200
COLUMNS = 8
DEFAULT_CHROME = "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome"


# JSON-like comment
# {
#   "責務": { "list_faces": "描画する牌の絵の一覧を作る（デザイン名、ファイル名の組）" },
#   "戻り値": { "faces": "(デザイン名, ファイル名) の列。ファイル名は種類の番号か red-番号" }
# }
def list_faces() -> list[tuple[str, str]]:
    names = []
    for design in ["riichi", "riichi-black"]:
        for kind in range(34):
            names.append((design, str(kind)))
        for kind in (4, 13, 22):
            names.append((design, f"red-{kind}"))
    return names


# JSON-like comment
# {
#   "責務": { "build_page": "全部の牌を格子に並べたHTMLを作る" },
#   "引数": { "faces": "list_faces の結果" },
#   "戻り値": { "html": "HTML文字列" }
# }
def build_page(faces: list[tuple[str, str]]) -> str:
    cells = []
    for i, (design, name) in enumerate(faces):
        x = (i % COLUMNS) * CELL_W
        y = (i // COLUMNS) * CELL_H
        src = (FACES / design / f"{name}.svg").as_uri()
        cells.append(
            f'<img src="{src}" style="position:absolute;left:{x}px;top:{y}px;'
            f'width:{CELL_W}px;height:{CELL_H}px">'
        )
    return '<html><body style="margin:0;background:#000">' + "".join(cells) + "</body></html>"


# JSON-like comment
# {
#   "責務": { "render": "全部の牌を1枚の画像にしてから、牌ごとに切り出して保存する" },
#   "引数": { "out": "出力フォルダ", "chrome": "Chromium の実行ファイル" },
#   "戻り値": { "count": "保存した PNG の数" }
# }
def render(out: Path, chrome: str) -> int:
    faces = list_faces()
    rows = (len(faces) + COLUMNS - 1) // COLUMNS
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(build_page(faces), encoding="utf8")
        shot = Path(tmp) / "sheet.png"
        subprocess.run(
            [chrome, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
             f"--window-size={COLUMNS * CELL_W},{rows * CELL_H}", f"--screenshot={shot}", page.as_uri()],
            check=True, timeout=120, capture_output=True,
        )
        sheet = Image.open(shot).convert("RGB")
    count = 0
    for i, (design, name) in enumerate(faces):
        x = (i % COLUMNS) * CELL_W
        y = (i // COLUMNS) * CELL_H
        target = out / design
        target.mkdir(parents=True, exist_ok=True)
        sheet.crop((x, y, x + CELL_W, y + CELL_H)).save(target / f"{name}.png")
        count += 1
    return count


# JSON-like comment
# {
#   "責務": { "main": "引数の出力先に、牌の絵の PNG を描く" },
#   "引数": { "argv": "コマンドライン引数（出力フォルダ）" },
#   "戻り値": { "status": "正常なら0" }
# }
def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    chrome = os.environ.get("CHROME", DEFAULT_CHROME)
    n = render(Path(argv[1]), chrome)
    print(f"{n} 枚の PNG を書き出した")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
