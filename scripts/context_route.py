#!/usr/bin/env python3
"""AI_CONTEXT.md の表から、作業のキーワードで行を絞って表示するスクリプト。

使い方:
    python3 scripts/context_route.py 対局        # 「作業」列にキーワードを含む行を出す
    python3 scripts/context_route.py --all       # 全行を出す

終了コード:
    0: 該当する行を出した
    1: 該当する作業がない
    2: キーワードも --all もない（使い方を出す）
"""

import re
import sys
from pathlib import Path

# このスクリプトは scripts/ にあるので、親の親がリポジトリのルート
REPO_ROOT = Path(__file__).resolve().parent.parent
CONTEXT_PATH = REPO_ROOT / "AI_CONTEXT.md"

# 区切り行（| --- | --- |）のセルを判定する正規表現
_SEPARATOR_CELL = re.compile(r"^:?-+:?$")

# 表のヘッダーの先頭セル（「| 作業 |」の行）
_HEADER_FIRST_CELL = "作業"

# 列数（作業・対象・設計書・検証コマンド）
_COLUMN_COUNT = 4


# JSON-like comment
# {
#   "責務": { "parse_rows": "AI_CONTEXT.md の表の行を列に分ける（区切り行とヘッダー行は除く）" },
#   "引数": { "text": "AI_CONTEXT.md の全文" },
#   "戻り値": { "rows": "作業・対象・設計書・検証コマンドの組の一覧" }
# }
def parse_rows(text: str) -> list[tuple[str, str, str, str]]:
    # 表の各行を「|」で割り、区切り行・ヘッダー行・列数の合わない行を除く
    rows: list[tuple[str, str, str, str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        # 先頭と末尾の「|」を外してから、セルごとに前後の空白を除く
        body = stripped.strip("|")
        cells = [cell.strip() for cell in body.split("|")]
        if len(cells) != _COLUMN_COUNT:
            continue
        # 区切り行（すべてのセルが --- 形式）は除く
        if all(_SEPARATOR_CELL.match(cell) for cell in cells):
            continue
        # ヘッダー行（先頭セルが「作業」）は除く
        if cells[0] == _HEADER_FIRST_CELL:
            continue
        rows.append((cells[0], cells[1], cells[2], cells[3]))
    return rows


# JSON-like comment
# {
#   "責務": { "load_rows": "AI_CONTEXT.md を読み、表の行の一覧を返す" },
#   "引数": { "path": "読み込む AI_CONTEXT.md のパス" },
#   "戻り値": { "rows": "作業・対象・設計書・検証コマンドの組の一覧" }
# }
def load_rows(path: Path = CONTEXT_PATH) -> list[tuple[str, str, str, str]]:
    # UTF-8 として読み、表の行に分ける
    return parse_rows(path.read_text(encoding="utf-8"))


# JSON-like comment
# {
#   "責務": { "format_row": "1行分の組を、見出しと3つの項目の表示文字列にする" },
#   "引数": { "row": "作業・対象・設計書・検証コマンドの組" },
#   "戻り値": { "text": "「## 作業名」と対象・設計書・検証コマンドを改行でつないだ文字列" }
# }
def format_row(row: tuple[str, str, str, str]) -> str:
    work, target, design, command = row
    return f"## {work}\n対象（コード・テスト）: {target}\n設計書: {design}\n検証コマンド: {command}\n"


# JSON-like comment
# {
#   "責務": { "select_rows": "キーワードのどれかを「作業」列に含む行を選ぶ（大文字小文字は無視）" },
#   "引数": { "rows": "表の行の一覧", "keywords": "検索するキーワードの一覧" },
#   "戻り値": { "rows": "該当する行の一覧（元の順序を保つ）" }
# }
def select_rows(
    rows: list[tuple[str, str, str, str]], keywords: list[str]
) -> list[tuple[str, str, str, str]]:
    # 空のキーワードは無視し、比較は小文字にそろえる
    lowered = [keyword.lower() for keyword in keywords if keyword]
    return [row for row in rows if any(keyword in row[0].lower() for keyword in lowered)]


# JSON-like comment
# {
#   "責務": { "main": "引数に応じて表の行を絞り、表示する。終了コードを返す" },
#   "引数": { "argv": "コマンドライン引数（スクリプト名を除く）" },
#   "戻り値": { "code": "0: 表示した、1: 該当なし、2: 使い方の誤り" }
# }
def main(argv: list[str]) -> int:
    # 「--」で始まらない引数をキーワードとする
    keywords = [arg for arg in argv if not arg.startswith("--")]

    # --all が無く、キーワードも無いときは使い方を出して終了コード 2
    if "--all" not in argv and not keywords:
        print("使い方: python3 scripts/context_route.py <キーワード...> | --all", file=sys.stderr)
        return 2

    rows = load_rows()
    if "--all" in argv:
        selected = rows
    else:
        # キーワードは複数指定でき、どれか一致した行を出す
        selected = select_rows(rows, keywords)

    if not selected:
        print("該当する作業がありません")
        return 1

    for row in selected:
        print(format_row(row))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
