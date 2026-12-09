"""作業単位の大きさ（更新行数）を計り、目安との差を表示するスクリプト。

役割:
    git の差分から、基準（既定は origin/main との共通祖先）から HEAD までの
    追加行・削除行・変更ファイル数を数える。目安（既定 5000 行）に届いたかを
    1行で示し、届かない時は理由を書く欄があることを促す。

使い方:
    python3 scripts/work_unit_report.py                 # 既定: origin/main との差分
    python3 scripts/work_unit_report.py --base HEAD~3   # 直前3コミット分だけを数える
    python3 scripts/work_unit_report.py --target 5000

注意:
    このスクリプトは計測だけをし、失敗にはしない（終了コードは常に 0）。
    行数を増やすための空行や複製は、作業単位の基準に反する。
    目安に届かない時は、台帳に「届かなかった理由」を書く。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass, field


# 行数の計測から外すパス（生成物・ベンダリング・ロックファイル）。
# 生成物は生成元の変更として数えるため、ここでは除外する。
EXCLUDED_PREFIXES: tuple[str, ...] = (
    "third_party/",
    "src/mahjong_app/fan_table.py",
)


@dataclass
class FileStat:
    """1ファイルの差分の行数を表す値。

    責務: ファイル1つ分の追加・削除の行数を保持する。
    フィールド:
        path: リポジトリ相対のパス。
        added: 追加行数。バイナリは 0 とする。
        deleted: 削除行数。バイナリは 0 とする。
    """

    path: str
    added: int
    deleted: int


@dataclass
class UnitReport:
    """作業単位全体の計測結果を表す値。

    責務: 基準から HEAD までの差分の集計を保持する。
    フィールド:
        base: 計測の基準になったコミット。
        files: 計測対象になったファイルの一覧。
        excluded: 除外したファイルの数。
    """

    base: str
    files: list[FileStat] = field(default_factory=list)
    excluded: int = 0

    @property
    def added(self) -> int:
        """追加行の合計を返す。

        戻り値: 計測対象の追加行数の合計。
        """
        return sum(f.added for f in self.files)

    @property
    def deleted(self) -> int:
        """削除行の合計を返す。

        戻り値: 計測対象の削除行数の合計。
        """
        return sum(f.deleted for f in self.files)


def run_git(args: list[str]) -> str:
    """git コマンドを実行し、標準出力を返す。

    引数:
        args: git の後ろに続ける引数の一覧。
    戻り値: 標準出力の文字列（前後の空白は除く）。
    エラー: git が失敗した時は RuntimeError を送出する。
    """
    proc = subprocess.run(
        ["git", *args], capture_output=True, text=True, encoding="utf-8", check=False
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} に失敗: {proc.stderr.strip()}")
    return proc.stdout.strip()


def default_base() -> str:
    """既定の基準（origin/main と HEAD の共通祖先）を返す。

    戻り値: 共通祖先のコミットハッシュ。
    エラー: 共通祖先が見つからない時は RuntimeError を送出する。
    """
    return run_git(["merge-base", "HEAD", "origin/main"])


def collect(base: str) -> UnitReport:
    """基準から HEAD までの差分を集計する。

    引数:
        base: 計測の基準になるコミット。
    戻り値: 除外を除いた計測結果。
    処理: `git diff --numstat` の出力を1行ずつ読み、除外パスを外す。
    """
    report = UnitReport(base=base)
    text = run_git(["diff", "--numstat", base, "HEAD"])
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        added_text, deleted_text, path = parts
        if path.startswith(EXCLUDED_PREFIXES):
            report.excluded += 1
            continue
        # バイナリの差分は数値ではなく "-" になる
        added = int(added_text) if added_text.isdigit() else 0
        deleted = int(deleted_text) if deleted_text.isdigit() else 0
        report.files.append(FileStat(path=path, added=added, deleted=deleted))
    return report


def print_report(report: UnitReport, target: int) -> None:
    """計測結果を表示する。

    引数:
        report: collect が返した計測結果。
        target: 作業単位の目安の行数。
    処理: 追加・削除・ファイル数を出し、目安に届いたかを1行で示す。
    届かない時は、台帳に理由を書くよう促す。
    """
    print(f"基準: {report.base[:10]}（HEAD まで）")
    print(f"変更ファイル: {len(report.files)} 件（除外: {report.excluded} 件）")
    print(f"追加行: {report.added}  削除行: {report.deleted}")
    changed = report.added + report.deleted
    print(f"目安: {target} 行（追加＋削除の合計 {changed} 行）")
    if changed >= target:
        print("判定: 目安に達しています。")
    else:
        print("判定: 目安に届いていません。届かなかった理由を docs/process/backlog.md に書いてください。")
        print("      水増し（空行・複製・意味の無いコメント）で埋めないでください。")


def main(argv: list[str] | None = None) -> int:
    """コマンドラインの入口。

    引数: argv（省略時は実行時の引数）。
    戻り値: 常に 0（計測だけで失敗にしない）。
    エラー: git が使えない時は、理由を標準エラーへ出して 0 を返す。
    """
    parser = argparse.ArgumentParser(description="作業単位の更新行数を計測する")
    parser.add_argument("--base", help="計測の基準（既定は origin/main との共通祖先）")
    parser.add_argument("--target", type=int, default=5000, help="目安の行数（既定 5000）")
    args = parser.parse_args(argv)
    try:
        base = args.base or default_base()
        report = collect(base)
    except RuntimeError as error:
        print(f"計測できませんでした: {error}", file=sys.stderr)
        return 0
    print_report(report, args.target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
