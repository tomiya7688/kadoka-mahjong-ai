"""並列の単位の表の検査スクリプト（scripts/parallel_batch.py）のテスト。

期待値は、スクリプトの判定規則（8件以上で独立、8件未満は理由必須、「無い」だけの理由は NG、
競合ファイルを持つ単位どうしは独立から外す）から導いた。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location(
    "parallel_batch", ROOT / "scripts" / "parallel_batch.py"
)
assert _SPEC is not None and _SPEC.loader is not None
parallel_batch = importlib.util.module_from_spec(_SPEC)
sys.modules["parallel_batch"] = parallel_batch
_SPEC.loader.exec_module(parallel_batch)


def _units_md(count: int, independent: bool = True, conflict: str = "なし") -> str:
    """単位を count 件並べた表の本文を作る（すべて同じ独立の値と競合の欄）。"""
    value = "はい" if independent else "いいえ"
    lines = []
    for i in range(count):
        lines.append(f"- 単位: 単位{i}")
        lines.append(f"- 独立: {value}")
        lines.append(f"- 競合ファイル: {conflict}")
    return "\n".join(lines) + "\n"


def test_eight_independent_units_are_ok() -> None:
    summary, problems, ok = parallel_batch.judge_batch(_units_md(8))
    assert ok is True
    assert problems == []
    assert "独立「はい」（競合で外れたものを除く）: 8件" in summary


def test_seven_independent_with_reason_is_ok() -> None:
    text = _units_md(7) + "- 8件未満の理由: 残り1件は1件目の結果を待つ。\n"
    _, problems, ok = parallel_batch.judge_batch(text)
    assert ok is True
    assert problems == []


def test_seven_independent_without_reason_is_ng() -> None:
    _, problems, ok = parallel_batch.judge_batch(_units_md(7))
    assert ok is False
    assert any("8件未満の理由" in p for p in problems)


def test_reason_only_nai_is_ng() -> None:
    for word in ("無い", "ない", "無い。"):
        text = _units_md(7) + f"- 8件未満の理由: {word}\n"
        _, problems, ok = parallel_batch.judge_batch(text)
        assert ok is False, word
        assert any("無い" in p and "列挙" in p for p in problems), word


def test_conflict_reduces_independent_count() -> None:
    # 8件すべて独立だが、2件が同じファイルを持つので、その2件は独立から外れる（8 → 6）
    text = (
        "- 単位: A\n- 独立: はい\n- 競合ファイル: scripts/x.py\n"
        "- 単位: B\n- 独立: はい\n- 競合ファイル: scripts/x.py\n" + _units_md(6)
    )
    summary, problems, ok = parallel_batch.judge_batch(text)
    assert ok is False
    assert "独立「はい」（競合で外れたものを除く）: 6件" in summary
    assert "競合で独立から外した件数: 2件" in summary
    assert any("8件未満" in p for p in problems)


def test_non_independent_units_are_not_counted() -> None:
    text = (
        _units_md(8)
        + "- 単位: 依存あり\n- 独立: いいえ\n- 理由: 1件目の結果を待つ\n- 競合ファイル: なし\n"
    )
    summary, _, ok = parallel_batch.judge_batch(text)
    assert ok is True
    assert "単位の合計: 9件" in summary
    assert "独立「はい」（競合で外れたものを除く）: 8件" in summary


def test_empty_batch_is_ng() -> None:
    _, problems, ok = parallel_batch.judge_batch("# 空の表\n")
    assert ok is False
    assert any("1件もありません" in p for p in problems)


def test_main_returns_codes_and_prints_verdict(tmp_path: Path, capsys) -> None:
    ok_file = tmp_path / "ok.md"
    ok_file.write_text(_units_md(8), encoding="utf-8")
    assert parallel_batch.main([str(ok_file)]) == 0
    assert "判定: OK" in capsys.readouterr().out

    ng_file = tmp_path / "ng.md"
    ng_file.write_text(_units_md(7), encoding="utf-8")
    assert parallel_batch.main([str(ng_file)]) == 1
    assert "判定: NG" in capsys.readouterr().out

    assert parallel_batch.main([str(tmp_path / "missing.md")]) == 1


def test_split_conflicts_handles_separators_and_none() -> None:
    assert parallel_batch.split_conflicts("なし") == []
    assert parallel_batch.split_conflicts("`a.py`、b.md, c.py") == [
        "a.py",
        "b.md",
        "c.py",
    ]


@pytest.mark.parametrize("bad", ["はい。", "yes", ""])
def test_invalid_independent_value_is_reported(bad: str) -> None:
    text = _units_md(8).replace("- 独立: はい", f"- 独立: {bad}", 1)
    _, problems, ok = parallel_batch.judge_batch(text)
    assert ok is False
    assert any("独立は「はい」か「いいえ」" in p for p in problems)


def test_independent_no_without_reason_is_ng() -> None:
    # 独立「いいえ」の単位に「- 理由:」が無ければ、8件独立でも NG
    text = _units_md(8) + "- 単位: 依存あり\n- 独立: いいえ\n- 競合ファイル: なし\n"
    _, problems, ok = parallel_batch.judge_batch(text)
    assert ok is False
    assert any("依存あり" in p and "理由" in p for p in problems)


def test_independent_no_with_reason_is_ok() -> None:
    text = (
        _units_md(8)
        + "- 単位: 依存あり\n- 独立: いいえ\n- 理由: 1件目の結果を待つ\n- 競合ファイル: なし\n"
    )
    _, problems, ok = parallel_batch.judge_batch(text)
    assert ok is True
    assert problems == []


@pytest.mark.parametrize(
    "reason",
    [
        "無い",
        "ない",
        "無し",
        "なし",
        "-",
        "独立な単位が無い",
        "独立な単位がない",
        "独立な単位は無く、全部依存",
    ],
)
def test_unit_reason_negation_is_ng(reason: str) -> None:
    text = (
        _units_md(8)
        + f"- 単位: 依存あり\n- 独立: いいえ\n- 理由: {reason}\n- 競合ファイル: なし\n"
    )
    _, problems, ok = parallel_batch.judge_batch(text)
    assert ok is False, reason
    assert any("依存あり" in p for p in problems), reason


def test_zero_units_with_only_reason_is_ng() -> None:
    # 単位を1件も列挙せず、8件未満の理由だけを書いても NG
    _, problems, ok = parallel_batch.judge_batch("- 8件未満の理由: 依存がある\n")
    assert ok is False
    assert any("1件もありません" in p for p in problems)


@pytest.mark.parametrize(
    "reason", ["独立な単位が無い", "独立な単位がない", "独立な単位は無し"]
)
def test_eight_minus_reason_negation_sentence_is_ng(reason: str) -> None:
    text = _units_md(7) + f"- 8件未満の理由: {reason}\n"
    _, problems, ok = parallel_batch.judge_batch(text)
    assert ok is False, reason
    assert any("列挙" in p for p in problems), reason
