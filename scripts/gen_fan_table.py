"""番種の名前と点数の表を、公式ヘッダ（fan_calculator.h）から生成する。

処理の流れ:
1. third_party/chinese-standard-mahjong/fan_calculator.h の enum fan_t を読み、番種の名前を得る。
2. 同じヘッダの fan_value_table を読み、点数を得る。
3. 名前と点数の件数が一致することを検査する（不一致なら終了コード1）。
4. src/mahjong_app/fan_table.py を書き出す（手で編集しないこと）。

使い方:
    python3 scripts/gen_fan_table.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = ROOT / "third_party" / "chinese-standard-mahjong" / "fan_calculator.h"
OUTPUT = ROOT / "src" / "mahjong_app" / "fan_table.py"


def parse_names(text: str) -> list[str]:
    """
    処理: enum fan_t の列挙子を、宣言の順に取り出す。
    引数: text — ヘッダ全文。
    戻り値: 番種の列挙子名の一覧（FAN_TABLE_SIZE の直前まで）。
    補足: 行末の /// コメントで列挙子を判定する。#if で囲まれた列挙子も含める。
    """
    block = re.search(r"enum fan_t \{(.*?)FAN_TABLE_SIZE", text, re.S)
    if block is None:
        raise ValueError("enum fan_t が見つからない")
    names = []
    for line in block.group(1).splitlines():
        match = re.match(r"\s*([A-Z][A-Z0-9_]*)\s*(=\s*0)?\s*,?\s*///", line)
        if match:
            names.append(match.group(1))
    return names


def parse_values(text: str) -> list[int]:
    """
    処理: fan_value_table の初期化子を、順に整数として取り出す。
    引数: text — ヘッダ全文。
    戻り値: 点数の一覧。
    補足: #if / #endif の行は除く。#if の中の値（明暗杠の5点）も含める。
    """
    body = re.search(r"fan_value_table\[FAN_TABLE_SIZE\]\s*=\s*\{(.*?)\};", text, re.S)
    if body is None:
        raise ValueError("fan_value_table が見つからない")
    lines = [line for line in body.group(1).splitlines() if not line.lstrip().startswith("#")]
    return [int(token) for token in re.findall(r"\d+", " ".join(lines))]


def render(names: list[str], values: list[int]) -> str:
    """
    処理: 生成する Python モジュールの本文を作る。
    引数: names — 番種の名前、values — 点数。
    戻り値: モジュールのソース。
    補足: 名前ごとに定数（FAN_XXX = 番号）を作る。
    """
    lines = [
        '"""番種の名前と点数の表（自動生成。手で編集しない）。',
        "",
        "出典: third_party/chinese-standard-mahjong/fan_calculator.h",
        "生成: scripts/gen_fan_table.py",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        f"FAN_TABLE_SIZE = {len(names)}",
        "",
        "FAN_NAMES: tuple[str, ...] = (",
    ]
    lines += [f'    "{name}",' for name in names]
    lines += [")", "", "FAN_VALUES: tuple[int, ...] = ("]
    lines += [f"    {value}," for value in values]
    lines += [")", ""]
    # 名前が既に FAN_ で始まる場合（FAN_NONE）は二重に付けない
    lines += [f"{name if name.startswith('FAN_') else 'FAN_' + name} = {index}" for index, name in enumerate(names)]
    lines += [""]
    return "\n".join(lines)


def main() -> int:
    """
    処理: ヘッダを読み、件数を検査してから表を書き出す。
    引数: なし。
    戻り値: 成功なら0、件数が合わないなら1。
    副作用: src/mahjong_app/fan_table.py を上書きする。
    """
    text = HEADER.read_text(encoding="utf-8-sig")
    names = parse_names(text)
    values = parse_values(text)
    if len(names) != len(values):
        print(f"件数が合わない: 名前 {len(names)}、点数 {len(values)}", file=sys.stderr)
        return 1
    names[0] = "FAN_NONE"
    OUTPUT.write_text(render(names, values), encoding="utf-8")
    print(f"生成: {OUTPUT.relative_to(ROOT)}（{len(names)} 件）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
