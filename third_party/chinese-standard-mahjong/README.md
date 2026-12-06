# 中国標準麻雀の番種計算（取り込み元の表示）

- 出典: `ailab-pku/Chinese-Standard-Mahjong` の `fan-calculator-usage/ChineseOfficialMahjongHelper/Classes/mahjong-algorithm/`。その元は `summerinsects/ChineseOfficialMahjongHelper`。
- ライセンス: MIT。許諾文は `fan_calculator.h` の冒頭のコメントに含まれる。改変せずに残す。
- `fan_calculator.h` は、番種の名前と点数の表を生成する元にしている（`scripts/gen_fan_table.py`）。
- 番種計算の本体（`fan_calculator.cpp`）は、`src/mahjong_app/fan_calculator.py` に移植している。移植は MIT の条件（著作権表示と許諾文の保持）に従う。
