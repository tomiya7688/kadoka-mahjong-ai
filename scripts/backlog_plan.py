"""台帳の未着手項目から、1作業単位の候補を組むスクリプト。

役割:
    docs/process/backlog.md の「未着手（ブロッカーなし）」の各項目から、
    見積もり行数（「見積 N 行」）を読み、目安（既定 5000 行）に届くまで順に選ぶ。
    届かない時は、届かない量と、台帳に書く理由を表示する。
    行数を増やすための水増しは、この仕組みでも行わない（見積もりは実際の作業の大きさに合わせて書く）。

使い方:
    python3 scripts/backlog_plan.py                  # 既定: 目安 5000 行
    python3 scripts/backlog_plan.py --target 3000
    python3 scripts/backlog_plan.py --backlog docs/process/backlog.md

台帳の書き方:
    未着手の各項目は「- 項目名: 説明（見積 1200 行）」の形にする。
    見積の書き方は「見積 N 行」のみを認識する。見積が無い項目は選ばず、警告を出す。
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path


# 未着手の節の見出し。この節の中の箇条書きだけを候補にする。
SECTION_HEADING = "## 未着手"
# 見積もり行数の書き方（例: 見積 1200 行）
ESTIMATE_PATTERN = re.compile(r"見積\s*(\d+)\s*行")


@dataclass(frozen=True)
class Item:
    """台帳の未着手の1項目を表す値。

    責務: 候補1つ分の名前と見積もり行数を保持する。
    フィールド:
        title: 箇条書きの本文（先頭の「- 」を除く）。
        estimate: 見積もり行数。
    """

    title: str
    estimate: int


def read_unstarted_items(text: str) -> tuple[list[Item], list[str]]:
    """台帳の本文から、未着手の項目と、見積もりが無い項目の名前を取り出す。

    引数:
        text: 台帳（backlog.md）の本文全体。
    戻り値: (見積もりのある項目の一覧, 見積もりの無い項目の名前の一覧)。
    処理: 「## 未着手」から次の「## 」までの「- 」で始まる行を読む。
    """
    items: list[Item] = []
    missing: list[str] = []
    in_section = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_section = line.startswith(SECTION_HEADING)
            continue
        if not in_section or not line.startswith("- "):
            continue
        body = line[2:].strip()
        match = ESTIMATE_PATTERN.search(body)
        if match is None:
            missing.append(body)
            continue
        items.append(Item(title=body, estimate=int(match.group(1))))
    return items, missing


def pick_bundle(items: list[Item], target: int) -> tuple[list[Item], int]:
    """目安に届くまで、台帳の順に項目を選ぶ。

    引数:
        items: 見積もりのある未着手の項目（台帳の順）。
        target: 目安の行数。
    戻り値: (選んだ項目の一覧, 選んだ項目の見積もりの合計)。
    処理: 台帳の順に項目を足し、合計が目安に届いた時点で止める。
        届かなければ、全ての項目を選ぶ（足りない量は呼び出し側が報告する）。
    """
    chosen: list[Item] = []
    total = 0
    for item in items:
        if total >= target:
            break
        chosen.append(item)
        total += item.estimate
    return chosen, total


def main(argv: list[str] | None = None) -> int:
    """コマンドラインの入口。

    引数: argv（省略時は実行時の引数）。
    戻り値: 0（候補を表示できた）か 1（台帳が読めなかった）。
    処理: 台帳から候補を組み、目安との差を表示する。
    """
    parser = argparse.ArgumentParser(description="台帳から1作業単位の候補を組む")
    parser.add_argument("--backlog", default="docs/process/backlog.md", help="台帳のパス")
    parser.add_argument("--target", type=int, default=5000, help="目安の行数（既定 5000）")
    args = parser.parse_args(argv)
    path = Path(args.backlog)
    if not path.is_file():
        print(f"台帳が見つかりません: {path}", file=sys.stderr)
        return 1
    items, missing = read_unstarted_items(path.read_text(encoding="utf-8"))
    for name in missing:
        print(f"警告: 見積もりが無いので選びません: {name}")
    chosen, total = pick_bundle(items, args.target)
    print(f"目安: {args.target} 行")
    for item in chosen:
        print(f"- 選ぶ: {item.title}")
    print(f"候補の合計: {total} 行")
    if total >= args.target:
        print("判定: 目安に届く候補を組めました。")
    else:
        print(f"判定: 目安に {args.target - total} 行足りません。")
        print("      台帳に、足りない理由（ブロッカー、または作業が無い理由）を書いてください。")
        print("      補充の材料は `python3 scripts/backlog_scan.py` で出せます（未実装・未確認の箇所）。")
        print("      見積もり付きで未着手へ足してから、組み直してください（水増しで埋めない）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
