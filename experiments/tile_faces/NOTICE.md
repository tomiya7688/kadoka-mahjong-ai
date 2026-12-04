# 牌の絵（riichi、riichi-black）の出典

このフォルダの SVG は、次の公開の牌の絵から取り出したものである（[extract_tile_faces.py](../extract_tile_faces.py) で作る）。

- 元の絵: **riichi-mahjong-tiles**（作者: FluffyStuff）。ライセンスは **パブリックドメイン（CC0 1.0）**。
  リポジトリの LICENSE.md に「This work is in the public domain.」とある。
  - https://github.com/FluffyStuff/riichi-mahjong-tiles
- 取り出した経路: npm パッケージ `@johnmorrisdotca/jarajara`（MIT）の `dist/designs/riichi.js` と `riichi-black.js`。
  このパッケージの CREDITS.md に、元の絵と CC0 のライセンスが記載されている。
  - https://www.npmjs.com/package/@johnmorrisdotca/jarajara
- 取り出した日: 2026-12-04。パッケージのコードは実行せず、文字列として読んだ。

ファイルの対応:

- `0.svg` 〜 `26.svg`: 萬・筒・索（0〜8 が萬1〜9、9〜17 が筒1〜9、18〜26 が索1〜9）
- `27.svg` 〜 `30.svg`: 東・南・西・北
- `31.svg` 白、`32.svg` 發、`33.svg` 中
- `red-4.svg`、`red-13.svg`、`red-22.svg`: 赤い5（5m、5p、5s）

注意: 文字の順は、描画した絵で確かめた（ジャラジャラの説明の順とは異なる）。
