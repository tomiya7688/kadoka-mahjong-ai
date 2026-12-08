"""設計書とコードから、未実装・未確認の箇所を集めて台帳の補充候補を出すスクリプト。

役割:
    docs/ と src/ を走査し、「未実装」「未対応」「未決」「未確認」「TODO」などの
    印を含む行を、ファイルと行番号つきで表示する。
    作業単位が目安（5000行）に届かない時に、台帳へ足す項目の材料にする。
    台帳へ足すのは人（エージェント）の作業で、このスクリプトは候補の一覧だけを出す。

使い方:
    python3 scripts/backlog_scan.py                 # 既定の印で走査する
    python3 scripts/backlog_scan.py --limit 40      # 表示する件数を絞る

注意:
    台帳（docs/process/backlog.md）自身と、このスクリプトは走査から外す。
    同じ行を何度も候補にしないため、表示は「ファイル:行番号」の順に並べる。
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path


# 未実装・未確認を示す印。日本語の設計書で使われている語に合わせる。
MARKERS = ("未実装", "未対応", "未決", "未確認", "TODO", "FIXME")
# 走査するフォルダ（リポジトリの直下からの相対パス）
SCAN_DIRS = ("docs", "src")
# 走査から外すファイル。台帳は候補の行き先なので、走査の対象にしない。
EXCLUDED_FILES = frozenset({"docs/process/backlog.md"})
# 表示する行の長さの上限（長い設計の段落で表示が崩れないため）
MAX_TEXT = 120
MARKER_PATTERN = re.compile("|".join(re.escape(marker) for marker in MARKERS))


@dataclass(frozen=True)
class Hit:
    """印を含む1行を表す値。

    責務: 補充候補の材料になる1行の場所と内容を保持する。
    フィールド:
        path: リポジトリ相対のパス（区切りは /）。
        line: 行番号（1から数える）。
        text: 行の内容（前後の空白を除き、長すぎる時は切る）。
    """

    path: str
    line: int
    text: str


def scan_text(path: str, text: str) -> list[Hit]:
    """1つのファイルの本文から、印を含む行を集める。

    引数:
        path: リポジトリ相対のパス。
        text: ファイルの本文。
    戻り値: 印を含む行の一覧（行番号の順）。
    処理: 行ごとに印を探し、見つかった行を切り詰めて記録する。
    """
    hits: list[Hit] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if MARKER_PATTERN.search(line):
            content = line.strip()
            if len(content) > MAX_TEXT:
                content = content[:MAX_TEXT] + "…"
            hits.append(Hit(path=path, line=number, text=content))
    return hits


def scan_repository(root: Path) -> list[Hit]:
    """リポジトリの対象フォルダを走査し、印を含む行を集める。

    引数:
        root: リポジトリの直下のフォルダ。
    戻り値: 全ての印を含む行（パスと行番号の順）。
    処理: SCAN_DIRS の .md と .py を読む。EXCLUDED_FILES と __pycache__ は読まない。
    """
    hits: list[Hit] = []
    for folder in SCAN_DIRS:
        for file in sorted((root / folder).rglob("*")):
            if not file.is_file() or file.suffix not in (".md", ".py"):
                continue
            if "__pycache__" in file.parts:
                continue
            relative = file.relative_to(root).as_posix()
            if relative in EXCLUDED_FILES:
                continue
            text = file.read_text(encoding="utf-8", errors="replace")
            hits.extend(scan_text(relative, text))
    return hits


def main(argv: list[str] | None = None) -> int:
    """コマンドラインの入口。

    引数: argv（省略時は実行時の引数）。
    戻り値: 常に 0（候補の一覧を表示するだけ）。
    処理: 印を含む行を、件数の上限まで表示する。
    """
    parser = argparse.ArgumentParser(description="未実装・未確認の箇所を台帳の補充候補として出す")
    parser.add_argument("--root", default=".", help="リポジトリの直下のフォルダ")
    parser.add_argument("--limit", type=int, default=200, help="表示する件数の上限")
    args = parser.parse_args(argv)
    hits = scan_repository(Path(args.root))
    print(f"印を含む行: {len(hits)} 件（印: {' '.join(MARKERS)}）")
    for hit in hits[: args.limit]:
        print(f"{hit.path}:{hit.line}: {hit.text}")
    if len(hits) > args.limit:
        print(f"（残り {len(hits) - args.limit} 件は --limit で表示）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
