"""設計書とコードの未実装・未確認の印を集めるスクリプト（scripts/backlog_scan.py）のテスト。

期待値は、スクリプトの仕様（印を含む行を、ファイルと行番号つきで集める）から導いた。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("backlog_scan", ROOT / "scripts" / "backlog_scan.py")
assert _SPEC is not None and _SPEC.loader is not None
backlog_scan = importlib.util.module_from_spec(_SPEC)
sys.modules["backlog_scan"] = backlog_scan
_SPEC.loader.exec_module(backlog_scan)


def test_scan_text_reports_each_marked_line_with_its_number() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_scan_text_reports_each_marked_line_with_its_number": "印を含む行だけを、行番号つきで集めることを確かめる" }
    }
    """
    text = "一行目\n二行目は未実装\n三行目\n四行目 TODO: 直す\n"
    hits = backlog_scan.scan_text("docs/x.md", text)
    assert [(hit.path, hit.line) for hit in hits] == [("docs/x.md", 2), ("docs/x.md", 4)]


def test_scan_text_cuts_long_lines() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_scan_text_cuts_long_lines": "長い行は表示の上限で切ることを確かめる" }
    }
    """
    text = "未確認" + "あ" * 500
    (hit,) = backlog_scan.scan_text("docs/x.md", text)
    assert hit.text.endswith("…")
    assert len(hit.text) <= backlog_scan.MAX_TEXT + 1


def test_repository_scan_skips_the_backlog_itself() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_repository_scan_skips_the_backlog_itself": "台帳（候補の行き先）は走査しないことを確かめる" }
    }
    """
    hits = backlog_scan.scan_repository(ROOT)
    assert all(hit.path != "docs/process/backlog.md" for hit in hits)
    assert hits, "設計書には未実装の印があるはず"
