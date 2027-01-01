"""並列の単位の表（docs/process/batches/*.md）を検査するスクリプト。

役割:
  「並列の目安（約8件）を下回る理由」を、単位を列挙せずに書けないようにする。
  単位ごとの「独立」と「競合ファイル」を表に書かせ、独立な単位の数を機械的に数える。
  標準ライブラリのみを使う。

書き方（Markdown）:
  - 単位: 採用判定の組み込み
  - 独立: はい
  - 競合ファイル: scripts/a.py, docs/b.md
  - 単位: 別の単位
  - 独立: いいえ
  - 理由: 1件目の結果を待つので、並列に進められない
  - 競合ファイル: なし
  - 8件未満の理由: 依存があり、2件目は1件目の結果を待つ（8件未満の時だけ必須）

判定:
  1. 単位が1件以上列挙されていることが必須（0件なら NG）
  2. 独立「いいえ」の単位ごとに「- 理由:」が必須。無い単位・否定の理由は NG
  3. 単位が8件以上あり、独立「はい」（競合で外れたものを除く）が8件以上 → OK
  4. 8件未満の時は「8件未満の理由」が必須。否定の文（「無い」「独立な単位が無い」など）は NG
  5. 競合ファイルを同じ単位どうしが持つ場合、両方とも独立「いいえ」として数える

使い方: python3 scripts/parallel_batch.py docs/process/batches/<名前>.md
戻り値: OK なら 0、NG（検査の失敗を含む）なら 1 を返す。
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# 並列の目安（これ未満の時は理由が必要）
MIN_PARALLEL = 8

# 行の書式（「- 単位:」などで始まる行を読む）
UNIT_RE = re.compile(r"^-\s*単位:\s*(.+?)\s*$")
INDEP_RE = re.compile(r"^-\s*独立:\s*(.*?)\s*$")
CONFLICT_RE = re.compile(r"^-\s*競合ファイル:\s*(.*?)\s*$")
REASON_RE = re.compile(r"^-\s*8件未満の理由:\s*(.*?)\s*$")
UNIT_REASON_RE = re.compile(r"^-\s*理由:\s*(.*?)\s*$")

# 競合ファイルの欄で「競合なし」を表す語
NO_CONFLICT_WORDS = {"", "なし", "無し", "ない", "無い", "-"}

# 理由として認めない語（列挙せずに「無い」と書く逃げ道を塞ぐ）
INVALID_REASON_WORDS = {"", "無い", "ない", "無し", "なし", "-"}

# 理由の文の末尾が否定（「〜が無い」「〜はない」など）の時の語
NEGATION_END_RE = re.compile(r"(無い|ない|無し|なし|無く)$")

# 「単位」「独立」「列挙」の後に否定が続く文（「独立な単位が無い」など）の語
NEGATION_SUBJECT_RE = re.compile(r"(単位|独立|列挙).{0,8}(無|ない|なし)")


# JSON-like comment
# {
#   "責務": { "unit": "表の1つの単位（名前・独立の可否・競合ファイル）を表す" },
#   "フィールド": {
#     "name": "単位の名前（「- 単位:」の後ろの文字列）",
#     "independent": "独立が「はい」なら true。「いいえ」や欄が無い時は false",
#     "conflicts": "競合ファイルの一覧（パスの文字列）。なしの時は空のリスト",
#     "has_independent_line": "「- 独立:」の行があったかどうか（無い時は表の書き漏れとして問題にする）",
#     "reason": "「- 理由:」の後ろの文字列。行が無い時は None（独立「いいえ」なら問題にする）"
#   },
#   "副作用": "なし（値を持つだけ）"
# }
@dataclass
class Unit:
    name: str
    independent: bool = False
    conflicts: list[str] = field(default_factory=list)
    has_independent_line: bool = False
    reason: str | None = None


# JSON-like comment
# {
#   "責務": { "split_conflicts": "競合ファイルの欄の文字列を、パスの一覧に分ける" },
#   "処理": [
#     "読点（、）またはカンマ（,）で分ける",
#     "前後の空白とバッククォートを取る",
#     "NO_CONFLICT_WORDS に当たる語と空の語を除く"
#   ],
#   "引数": { "value": "「- 競合ファイル:」の後ろの文字列" },
#   "戻り値": "パスの文字列のリスト（競合なしの時は空のリスト）",
#   "副作用": "なし"
# }
def split_conflicts(value: str) -> list[str]:
    parts = re.split(r"[,、]", value)
    files: list[str] = []
    for part in parts:
        item = part.strip().strip("`").strip()
        if item in NO_CONFLICT_WORDS:
            continue
        files.append(item)
    return files


# JSON-like comment
# {
#   "責務": { "is_invalid_reason": "理由の文が、列挙せずに否定しているだけの文かどうかを判定する" },
#   "処理": [
#     "前後の空白と末尾の句点（。・.）を取る",
#     "INVALID_REASON_WORDS の語、または空の文は無効とする",
#     "末尾が否定（無い・ない・無し・なし・無く）の文は無効とする",
#     "「単位」「独立」「列挙」の後に否定が続く文は無効とする"
#   ],
#   "引数": { "text": "理由の文字列（「- 理由:」または「- 8件未満の理由:」の後ろ）" },
#   "戻り値": "無効（NG とする）なら True、有効なら False",
#   "副作用": "なし"
# }
def is_invalid_reason(text: str) -> bool:
    cleaned = text.strip().rstrip("。.").strip()
    if cleaned in INVALID_REASON_WORDS:
        return True
    if NEGATION_END_RE.search(cleaned):
        return True
    return NEGATION_SUBJECT_RE.search(cleaned) is not None


# JSON-like comment
# {
#   "責務": { "parse_batch": "表（Markdown）から、単位の一覧と8件未満の理由を読む" },
#   "処理": [
#     "「- 単位:」の行で新しい単位を始める",
#     "その下の「- 独立:」「- 理由:」「- 競合ファイル:」を、直前の単位に結びつける",
#     "「- 8件未満の理由:」は表全体の理由として読む（行の位置は問わない）"
#   ],
#   "引数": { "text": "表（Markdown）の本文" },
#   "戻り値": "(単位の一覧, 8件未満の理由の文字列または None, 読み取りの問題の一覧) の組",
#   "エラー": "例外は投げず、単位の前の「独立」行などの書き漏れは問題の一覧に入れる",
#   "副作用": "なし"
# }
def parse_batch(text: str) -> tuple[list[Unit], str | None, list[str]]:
    units: list[Unit] = []
    reason: str | None = None
    problems: list[str] = []
    current: Unit | None = None
    for raw in text.splitlines():
        line = raw.strip()
        unit_match = UNIT_RE.match(line)
        if unit_match:
            current = Unit(name=unit_match.group(1))
            units.append(current)
            continue
        reason_match = REASON_RE.match(line)
        if reason_match:
            reason = reason_match.group(1)
            continue
        if current is None:
            continue
        unit_reason_match = UNIT_REASON_RE.match(line)
        if unit_reason_match:
            current.reason = unit_reason_match.group(1)
            continue
        indep_match = INDEP_RE.match(line)
        if indep_match:
            value = indep_match.group(1).strip()
            current.has_independent_line = True
            if value == "はい":
                current.independent = True
            elif value == "いいえ":
                current.independent = False
            else:
                problems.append(
                    f"単位「{current.name}」の独立は「はい」か「いいえ」で書いてください（今は「{value}」）。"
                )
            continue
        conflict_match = CONFLICT_RE.match(line)
        if conflict_match:
            current.conflicts = split_conflicts(conflict_match.group(1))
    return units, reason, problems


# JSON-like comment
# {
#   "責務": { "count_parallel": "並列に進められる単位の数を数える（独立「はい」で、競合で外れたものを除く）" },
#   "処理": [
#     "競合ファイルごとに、それを持つ単位の数を数える",
#     "2件以上の単位が持つファイルを競合とし、そのファイルを持つ単位を競合扱いにする",
#     "独立「はい」で、競合扱いでない単位の数を返す"
#   ],
#   "引数": { "units": "parse_batch が返した単位の一覧" },
#   "戻り値": "(並列に進められる件数, 競合で独立から外した件数) の組",
#   "副作用": "なし"
# }
def count_parallel(units: list[Unit]) -> tuple[int, int]:
    owners: dict[str, int] = {}
    for unit in units:
        for path in set(unit.conflicts):
            owners[path] = owners.get(path, 0) + 1
    parallel = 0
    dropped = 0
    for unit in units:
        if not unit.independent:
            continue
        shared = any(owners.get(path, 0) >= 2 for path in unit.conflicts)
        if shared:
            dropped += 1
        else:
            parallel += 1
    return parallel, dropped


# JSON-like comment
# {
#   "責務": { "judge_batch": "表の内容が並列の目安を満たすか、理由が正しく書かれているかを判定する" },
#   "処理": [
#     "単位が1件も無ければ問題にする",
#     "独立の欄が無い単位・独立の値が不正な単位を問題にする",
#     "独立「いいえ」の単位で「- 理由:」が無い・否定だけの時を問題にする（単位ごと）",
#     "同じ名前の単位が重複していれば問題にする",
#     "並列の件数が8件以上なら、8件未満の理由は不要として判定を終える",
#     "8件未満なら、理由が無い時と否定だけの時を問題にする"
#   ],
#   "引数": { "text": "表（Markdown）の本文" },
#   "戻り値": "(集計の行の一覧, 問題の一覧, 判定が OK かどうか) の組",
#   "副作用": "なし"
# }
def judge_batch(text: str) -> tuple[list[str], list[str], bool]:
    units, reason, problems = parse_batch(text)
    parallel, dropped = count_parallel(units)
    names = [u.name for u in units]
    for name in sorted({n for n in names if names.count(n) > 1}):
        problems.append(f"単位「{name}」が重複しています。名前を変えてください。")
    for unit in units:
        if not unit.has_independent_line:
            problems.append(
                f"単位「{unit.name}」に「- 独立: はい／いいえ」の行がありません。"
            )
        if not unit.independent:
            if unit.reason is None:
                problems.append(
                    f"単位「{unit.name}」は独立「いいえ」なので「- 理由: <並列にできない理由>」を書いてください。"
                )
            elif is_invalid_reason(unit.reason):
                problems.append(
                    f"単位「{unit.name}」の理由が「無い」などの否定だけです。並列にできない理由を具体的に書いてください。"
                )
    if not units:
        problems.append("単位が1件もありません。「- 単位: <名前>」で列挙してください。")
    if parallel < MIN_PARALLEL:
        if reason is None:
            problems.append(
                f"並列は{parallel}件で{MIN_PARALLEL}件未満です。「- 8件未満の理由: ...」を書いてください。"
            )
        elif is_invalid_reason(reason):
            problems.append(
                "8件未満の理由が「無い」などの否定だけです。単位を列挙してから理由を書いてください。"
            )
    summary = [
        f"単位の合計: {len(units)}件",
        f"独立「はい」（競合で外れたものを除く）: {parallel}件",
        f"競合で独立から外した件数: {dropped}件",
        f"8件未満の理由: {'あり' if reason is not None else 'なし'}",
    ]
    return summary, problems, not problems


# JSON-like comment
# {
#   "責務": { "main": "表のファイルを1つ検査し、内訳と判定を表示する" },
#   "処理": [
#     "引数のファイルを読む（無ければ NG として終える）",
#     "judge_batch で判定する",
#     "内訳・問題・判定（OK/NG）を標準出力に出す"
#   ],
#   "引数": { "argv": "コマンドライン引数（表のファイルのパスを1つ受け取る）" },
#   "戻り値": "OK なら 0、NG なら 1",
#   "エラー": "ファイルが無い・引数が不正な時は NG として 1 を返す",
#   "副作用": "標準出力に結果を書く（ファイルは書き換えない）"
# }
def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(
            "使い方: python3 scripts/parallel_batch.py docs/process/batches/<名前>.md"
        )
        return 1
    path = Path(argv[0])
    if not path.is_file():
        print(f"NG: 表のファイルが見つかりません: {path}")
        return 1
    summary, problems, ok = judge_batch(path.read_text(encoding="utf-8"))
    print(f"対象: {path.name}")
    for line in summary:
        print(line)
    for problem in problems:
        print(f"- 問題: {problem}")
    print(f"判定: {'OK' if ok else 'NG'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
