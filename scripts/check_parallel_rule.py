"""並列の目安の文言が、3か所の規則文書で同じ内容に揃っているかを確かめる検査。

対象は CLAUDE.md・docs/process/work-unit.md・.claude/skills/mahjong-work-unit/SKILL.md の3ファイル。
各ファイルに「約8件」と「8件を下回る時は」と「理由」が含まれること、
古い「約4件」が残っていないことを確かめる。標準ライブラリのみを使う。

使い方: python3 scripts/check_parallel_rule.py
戻り値: 問題がなければ 0、違いがあれば 1 を返す（check_all.sh で失敗させるため）。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 対象の3文書（相対パス）
TARGETS = [
    "CLAUDE.md",
    "docs/process/work-unit.md",
    ".claude/skills/mahjong-work-unit/SKILL.md",
]

# 必ず含むべき語句（新しい目安の「約8件」と、8件を下回る時の理由の規則）
REQUIRED = ["約8件", "8件を下回る時は", "理由"]

# 残っていてはいけない古い語句（旧い目安「約4件」）
FORBIDDEN = ["約4件"]

# CI 待ちの規則を必ず含む文書（相対パス）
CI_WAIT_TARGETS = [
    "CLAUDE.md",
    "docs/process/work-unit.md",
]

# CI 待ちの規則に必ず含む語句（CI 待ちで止めないための文言）
CI_WAIT_REQUIRED = ["CI の実行待ち", "約8件"]


# JSON-like comment
# {
#   "責務": { "check_rule_text": "1つの文書に、並列の目安の必須語句があり、古い語句が無いかを確かめる" },
#   "処理": [
#     "文書を読む（無ければ問題として記録する）",
#     "REQUIRED の各語句が含まれるかを確かめる",
#     "FORBIDDEN の各語句が含まれないかを確かめる"
#   ],
#   "引数": {
#     "path": "検査する文書の絶対パス",
#     "label": "問題文に出す文書の相対パス"
#   },
#   "戻り値": "問題の日本語の説明の一覧（問題が無ければ空のリスト）",
#   "エラー": "読めない文書は、例外にせず問題として返す",
#   "副作用": "ファイルを読むだけで、書き換えない"
# }
def check_rule_text(path: Path, label: str) -> list[str]:
    if not path.is_file():
        return [f"{label}: 文書が見つかりません。並列の目安の検査ができません。"]
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    for phrase in REQUIRED:
        if phrase not in text:
            problems.append(
                f"{label}: 「{phrase}」が含まれていません。並列の目安（約8件と、8件を下回る時の理由）を書いてください。"
            )
    for phrase in FORBIDDEN:
        if phrase in text:
            problems.append(
                f"{label}: 古い並列の目安「{phrase}」が残っています。「約8件」に直してください。"
            )
    return problems


# JSON-like comment
# {
#   "責務": { "check_ci_wait_text": "1つの文書に、CI の実行待ちの規則と約8件が含まれるかを確かめる" },
#   "処理": [
#     "文書を読む（無ければ問題として記録する）",
#     "CI_WAIT_REQUIRED の各語句が含まれるかを確かめる"
#   ],
#   "引数": {
#     "path": "検査する文書の絶対パス",
#     "label": "問題文に出す文書の相対パス"
#   },
#   "戻り値": "問題の日本語の説明の一覧（問題が無ければ空のリスト）",
#   "エラー": "読めない文書は、例外にせず問題として返す",
#   "副作用": "ファイルを読むだけで、書き換えない"
# }
def check_ci_wait_text(path: Path, label: str) -> list[str]:
    if not path.is_file():
        return [f"{label}: 文書が見つかりません。CI 待ちの規則の検査ができません。"]
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    for phrase in CI_WAIT_REQUIRED:
        if phrase not in text:
            problems.append(
                f"{label}: 「{phrase}」が含まれていません。CI の実行待ちで止めない規則と約8件を書いてください。"
            )
    return problems


# JSON-like comment
# {
#   "責務": { "check_ci_wait_targets": "CI 待ちの規則を持つ文書すべてについて、文言を確かめる" },
#   "処理": ["CI_WAIT_TARGETS の各文書に check_ci_wait_text を適用し、問題を集める"],
#   "引数": { "root": "リポジトリのルートのパス" },
#   "戻り値": "問題の日本語の説明の一覧（問題が無ければ空のリスト）",
#   "副作用": "ファイルを読むだけで、書き換えない"
# }
def check_ci_wait_targets(root: Path) -> list[str]:
    problems: list[str] = []
    for rel in CI_WAIT_TARGETS:
        problems.extend(check_ci_wait_text(root / rel, rel))
    return problems


# JSON-like comment
# {
#   "責務": { "check_all_targets": "対象の3文書すべてについて、並列の目安の文言を確かめる" },
#   "処理": ["TARGETS の各文書に check_rule_text を適用し、問題を集める"],
#   "引数": { "root": "リポジトリのルートのパス" },
#   "戻り値": "問題の日本語の説明の一覧（問題が無ければ空のリスト）",
#   "副作用": "ファイルを読むだけで、書き換えない"
# }
def check_all_targets(root: Path) -> list[str]:
    problems: list[str] = []
    for rel in TARGETS:
        problems.extend(check_rule_text(root / rel, rel))
    return problems


# JSON-like comment
# {
#   "責務": { "main": "並列の目安の検査を実行し、結果を終了コードで返す" },
#   "処理": [
#     "check_all_targets で問題を集める",
#     "問題があれば標準エラーに1行ずつ出し、終了コード 1 を返す",
#     "問題が無ければ成功の1行を出し、終了コード 0 を返す"
#   ],
#   "引数": "なし（ROOT を検査する）",
#   "戻り値": { "exit_code": "問題がなければ 0、あれば 1" },
#   "副作用": "標準出力または標準エラーへ結果を書く"
# }
def main() -> int:
    problems = check_all_targets(ROOT)
    problems.extend(check_ci_wait_targets(ROOT))
    if problems:
        for line in problems:
            print(f"並列の目安の検査で問題: {line}", file=sys.stderr)
        return 1
    print("並列の目安は3文書とも「約8件」に揃っています。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
