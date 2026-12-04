"""公開の牌の絵（CC0）から、34種の牌の絵をSVGとして取り出す。

入力は `@johnmorrisdotca/jarajara` の npm パッケージ（MIT）の中の `dist/designs/riichi.js` と `riichi-black.js`。
この2つのデザインは、FluffyStuff の riichi-mahjong-tiles（CC0）が元になっている（同パッケージの CREDITS.md に記載）。
ファイルは文字列として読むだけで、パッケージのコードは実行しない。

使い方:
    python3 experiments/extract_tile_faces.py <jarajara パッケージの package フォルダ>

出力:
    experiments/tile_faces/<デザイン名>/<牌の種類 0-33>.svg（通常の牌）
    experiments/tile_faces/<デザイン名>/red-<5の種類>.svg（赤い5。5m=4、5p=13、5s=22）
"""

import re
import sys
from pathlib import Path

# 牌の絵の文字（jarajara の FACE_CODES の並び）を、牌の種類（0〜33）へ対応させる。
# 萬 a〜i、筒 j〜r、索 s〜A、風 B〜E（東南西北）、三元牌 F〜H（中・發・白）。
# 三元牌の対応は、描画した絵で確かめた（F=中、G=發、H=白）。
# 三元牌は、文字の並びの順（F、G、H）と牌の種類（31=白、32=發、33=中）が一致しない。
# 描いた絵で確かめた対応: F は中（赤い字）、G は發（緑の字）、H は白（無地）。
FACE_TO_KIND = {c: i for i, c in enumerate("abcdefghijklmnopqrstuvwxyzABCDE")}
FACE_TO_KIND.update({"F": 33, "G": 32, "H": 31})
# 赤い5の絵の文字（red オブジェクト）と、その牌の種類
RED_FACES = {"e": 4, "n": 13, "w": 22}
DESIGNS = ["riichi", "riichi-black"]
BOX = (300, 400)


# JSON-like comment
# {
#   "責務": { "parse_design": "デザインのJSファイルから、本体（背景）と絵の文字列を取り出す" },
#   "処理": ["body と back の文字列を読む", "faces と red の各項目を、文字と値の組にする"],
#   "引数": { "text": "デザインのJSファイルの中身" },
#   "戻り値": { "parts": "body、faces（文字→SVG）、red（文字→SVG）の辞書" }
# }
def parse_design(text: str) -> dict:
    body = re.search(r"\n    body: '(.*?)',\n", text, re.S).group(1)
    faces_block = text[text.find("\n    faces: {"):text.find("\n    red: {")]
    red_block = text[text.find("\n    red: {"):text.find("\n    colours: {")]
    return {"body": body, "faces": _entries(faces_block), "red": _entries(red_block)}


# JSON-like comment
# {
#   "責務": { "_entries": "`        X: '...'` の形の行から、文字と値の組を取り出す" },
#   "引数": { "block": "faces または red のブロックの文字列" },
#   "戻り値": { "entries": "文字をキー、SVG文字列を値とする辞書" }
# }
def _entries(block: str) -> dict:
    parts = re.split(r"\n        (\w+): ['\"]", block)
    entries = {}
    for i in range(1, len(parts), 2):
        entries[parts[i]] = parts[i + 1].split("',\n")[0].split('",\n')[0]
    return entries


# JSON-like comment
# {
#   "責務": { "tile_svg": "本体と絵を重ねた、1枚の牌のSVG文字列を作る" },
#   "引数": { "body": "牌の背景（本体）", "face": "絵のSVG", "overlay": "赤い5などの追加の絵（なければ空）" },
#   "戻り値": { "svg": "SVG文字列" }
# }
def tile_svg(body: str, face: str, overlay: str = "") -> str:
    # 元の絵には Inkscape 用の接頭辞（inkscape:、sodipodi:、xlink:）が残っているので、名前空間を宣言する
    namespaces = (
        'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
        'xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"'
    )
    return (
        f'<svg {namespaces} viewBox="0 0 {BOX[0]} {BOX[1]}" '
        f'width="{BOX[0]}" height="{BOX[1]}">{body}{face}{overlay}</svg>\n'
    )


# JSON-like comment
# {
#   "責務": { "extract": "1つのデザインの34種と赤い5を、SVGファイルとして書き出す" },
#   "引数": { "package": "jarajara パッケージの package フォルダ", "design": "デザイン名", "out": "出力フォルダ" },
#   "戻り値": { "count": "書き出したファイルの数" }
# }
def extract(package: Path, design: str, out: Path) -> int:
    text = (package / "dist" / "designs" / f"{design}.js").read_text(encoding="utf8")
    parts = parse_design(text)
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    for face, kind in FACE_TO_KIND.items():
        svg = tile_svg(parts["body"], parts["faces"].get(face, ""))
        (out / f"{kind}.svg").write_text(svg, encoding="utf8")
        count += 1
    for face, kind in RED_FACES.items():
        svg = tile_svg(parts["body"], parts["faces"][face], parts["red"].get(face, ""))
        (out / f"red-{kind}.svg").write_text(svg, encoding="utf8")
        count += 1
    return count


# JSON-like comment
# {
#   "責務": { "main": "2つのデザインを取り出し、出力先に書く" },
#   "引数": { "argv": "コマンドライン引数（jarajara の package フォルダ）" },
#   "戻り値": { "status": "正常なら0" }
# }
def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    package = Path(argv[1])
    root = Path(__file__).resolve().parent / "tile_faces"
    for design in DESIGNS:
        n = extract(package, design, root / design)
        print(f"{design}: {n} ファイル")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
