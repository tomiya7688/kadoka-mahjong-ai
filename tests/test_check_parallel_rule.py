"""並列の目安の検査スクリプトのテスト。

期待値は、scripts/check_parallel_rule.py の仕様（3文書に「約8件」と「8件を下回る時は」と「理由」が
あること、古い「約4件」が残らないこと）から導いた。
テストは一時ディレクトリに文書を作り、実際の文書の内容には依存しない（正常系だけ実リポジトリを見る）。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location(
    "check_parallel_rule", ROOT / "scripts" / "check_parallel_rule.py"
)
assert _SPEC is not None and _SPEC.loader is not None
check_parallel_rule = importlib.util.module_from_spec(_SPEC)
sys.modules["check_parallel_rule"] = check_parallel_rule
_SPEC.loader.exec_module(check_parallel_rule)

GOOD_TEXT = (
    "基本は約8件の独立した単位を並列で進める。8件を下回る時は、その理由を1行で書く。\n"
)


def _make_root(tmp_path: Path, text: str) -> Path:
    """3文書すべてを同じ本文で一時ディレクトリに作る。"""
    for rel in check_parallel_rule.TARGETS:
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return tmp_path


def test_real_repository_passes() -> None:
    """正常系: 実際の3文書が新しい目安に揃っていれば、問題は無い（exit 0 相当）。"""
    assert check_parallel_rule.check_all_targets(ROOT) == []
    assert check_parallel_rule.main() == 0


def test_old_four_remaining_is_reported(tmp_path: Path) -> None:
    """異常系: 1つの文書に「約4件」が残っていれば、その文書名を含む問題として報告される。"""
    root = _make_root(tmp_path, GOOD_TEXT)
    stale = root / "docs" / "process" / "work-unit.md"
    stale.write_text(GOOD_TEXT + "- 約4件を下回る時は理由を書く。\n", encoding="utf-8")

    problems = check_parallel_rule.check_all_targets(root)

    assert problems, "約4件が残っているのに問題が出ない"
    assert any("約4件" in p and "docs/process/work-unit.md" in p for p in problems)


def test_missing_ci_wait_rule_is_reported(tmp_path: Path) -> None:
    """異常系: CLAUDE.md に「CI の実行待ち」の規則が無ければ、その文書名と語句を含む問題として報告される。"""
    claude = tmp_path / "CLAUDE.md"
    claude.write_text(GOOD_TEXT, encoding="utf-8")
    work_unit = tmp_path / "docs" / "process" / "work-unit.md"
    work_unit.parent.mkdir(parents=True, exist_ok=True)
    work_unit.write_text(GOOD_TEXT + "CI の実行待ちで止めない。\n", encoding="utf-8")

    problems = check_parallel_rule.check_ci_wait_targets(tmp_path)

    assert any("CLAUDE.md" in p and "CI の実行待ち" in p for p in problems)
    assert not any("docs/process/work-unit.md" in p for p in problems)
