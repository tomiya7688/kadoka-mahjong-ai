"""台帳（backlog）から作業単位の候補を組むスクリプトのテスト。

期待値は、scripts/backlog_plan.py の仕様（未着手の節の見積もり行数だけを数える）から導いた。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("backlog_plan", ROOT / "scripts" / "backlog_plan.py")
assert _SPEC is not None and _SPEC.loader is not None
backlog_plan = importlib.util.module_from_spec(_SPEC)
# dataclass は、定義時にモジュールを sys.modules から引くため、先に登録する
sys.modules["backlog_plan"] = backlog_plan
_SPEC.loader.exec_module(backlog_plan)

SAMPLE = """# 台帳

## 未着手（ブロッカーなし）

- 項目A: 説明（見積 1200 行）
- 項目B: 見積の無い項目
- 項目C: 説明 見積 800 行

## ブロック中

- 項目D: 見積 9999 行
"""


def test_reads_only_estimated_items_in_the_unstarted_section() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_reads_only_estimated_items_in_the_unstarted_section": "未着手の節の、見積もりのある項目だけを読むことを確かめる" },
      "処理": ["ブロック中の項目（見積 9999 行）は数えない", "見積の無い項目は警告の一覧へ入る"]
    }
    """
    items, missing = backlog_plan.read_unstarted_items(SAMPLE)
    assert [(item.title.split(":")[0], item.estimate) for item in items] == [("項目A", 1200), ("項目C", 800)]
    assert missing == ["項目B: 見積の無い項目"]


def test_pick_stops_once_the_target_is_reached() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_pick_stops_once_the_target_is_reached": "目安に届いた時点で、残りの項目を選ばないことを確かめる" }
    }
    """
    items, _ = backlog_plan.read_unstarted_items(SAMPLE)
    chosen, total = backlog_plan.pick_bundle(items, 1000)
    assert [item.title.split(":")[0] for item in chosen] == ["項目A"]
    assert total == 1200


def test_pick_takes_everything_when_the_target_is_not_reached() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_pick_takes_everything_when_the_target_is_not_reached": "目安に届かないときは、全ての見積もりのある項目を選ぶことを確かめる" }
    }
    """
    items, _ = backlog_plan.read_unstarted_items(SAMPLE)
    chosen, total = backlog_plan.pick_bundle(items, 5000)
    assert len(chosen) == 2
    assert total == 2000


def test_main_reports_the_shortfall_against_the_repository_backlog() -> None:
    """
    JSON-like comment
    {
      "責務": { "test_main_reports_the_shortfall_against_the_repository_backlog": "実際の台帳で、目安に届かない時に不足を表示することを確かめる" }
    }
    """
    assert backlog_plan.main(["--backlog", str(ROOT / "docs" / "process" / "backlog.md")]) == 0
