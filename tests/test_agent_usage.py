"""サブエージェントの起動記録を集計・判定するスクリプトのテスト。

期待値は、scripts/agent_usage.py の仕様（目標の割合、失敗の件数、台帳の形式）から導いた。
テストは一時ディレクトリに台帳を作り、実際の docs/process/agent-ledger.jsonl には触れない。
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location("agent_usage", ROOT / "scripts" / "agent_usage.py")
assert _SPEC is not None and _SPEC.loader is not None
agent_usage = importlib.util.module_from_spec(_SPEC)
# dataclass は定義時にモジュールを sys.modules から引くため、先に登録する
sys.modules["agent_usage"] = agent_usage
_SPEC.loader.exec_module(agent_usage)


def _row(model: str, task: str = "作業A", outcome: str = "ok") -> str:
    """台帳1行分のJSON文字列を作る。"""
    return json.dumps(
        {"date": "2026-12-01", "type": "general-purpose", "model": model,
         "task": task, "outcome": outcome, "reason": "テスト"},
        ensure_ascii=False,
    )


def _write_ledger(path: Path, rows: list[str]) -> Path:
    """行のリストを台帳ファイルとして書く。"""
    path.write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")
    return path


def _run(argv: list[str], ledger: Path) -> int:
    """指定の台帳を使ってスクリプトの main を呼ぶ。"""
    return agent_usage.main(["--ledger", str(ledger), *argv])


def test_missing_ledger_report_is_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # 台帳が無い時は、総数0として表示し、終了コード 0
    ledger = tmp_path / "none.jsonl"
    assert _run(["report"], ledger) == 0
    out = capsys.readouterr().out
    assert "記録の総数: 0" in out
    assert "haiku: 0 回" in out


def test_gate_empty_ledger_sonnet_denied(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # 空の台帳では sonnet は不許可（起動後 1/1 = 100% > 5%）
    ledger = tmp_path / "empty.jsonl"
    code = _run(["gate", "--model", "sonnet", "--task", "T"], ledger)
    captured = capsys.readouterr()
    assert code == 1
    assert "不許可" in captured.out
    assert captured.err.strip() != ""


def test_gate_empty_ledger_haiku_allowed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # haiku は常に許可
    ledger = tmp_path / "empty.jsonl"
    assert _run(["gate", "--model", "haiku", "--task", "T"], ledger) == 0
    assert "許可" in capsys.readouterr().out


def test_gate_opus_always_denied_by_ratio(tmp_path: Path) -> None:
    # opus の目標は 0% なので、割合の条件では常に止まる（記録が多くても）
    ledger = _write_ledger(tmp_path / "l.jsonl", [_row("haiku") for _ in range(200)])
    assert _run(["gate", "--model", "opus", "--task", "T"], ledger) == 1


def test_gate_sonnet_ratio_boundary(tmp_path: Path) -> None:
    # haiku 19 件・sonnet 0 件: (0+1)/(19+1) = 5% ちょうどで許可
    ok_ledger = _write_ledger(tmp_path / "ok.jsonl", [_row("haiku") for _ in range(19)])
    assert _run(["gate", "--model", "sonnet", "--task", "T"], ok_ledger) == 0
    # haiku 18 件: 1/19 は 5% を超えるので不許可
    ng_ledger = _write_ledger(tmp_path / "ng.jsonl", [_row("haiku") for _ in range(18)])
    assert _run(["gate", "--model", "sonnet", "--task", "T"], ng_ledger) == 1


def test_gate_two_haiku_fails_same_task_allows_sonnet(tmp_path: Path) -> None:
    # 空の台帳でも、同じ作業の haiku の失敗が2件あれば sonnet を許可
    ledger = _write_ledger(
        tmp_path / "l.jsonl",
        [_row("haiku", "作業X", "fail"), _row("haiku", "作業X", "fail")],
    )
    assert _run(["gate", "--model", "sonnet", "--task", "作業X"], ledger) == 0


def test_gate_one_fail_or_other_task_denies_sonnet(tmp_path: Path) -> None:
    # 失敗が1件だけ、または別の作業の失敗なら、sonnet は不許可のまま
    one_fail = _write_ledger(tmp_path / "one.jsonl", [_row("haiku", "作業X", "fail")])
    assert _run(["gate", "--model", "sonnet", "--task", "作業X"], one_fail) == 1
    other = _write_ledger(
        tmp_path / "other.jsonl",
        [_row("haiku", "作業Y", "fail"), _row("haiku", "作業Y", "fail")],
    )
    assert _run(["gate", "--model", "sonnet", "--task", "作業X"], other) == 1


def test_gate_fail_count_ignores_non_haiku(tmp_path: Path) -> None:
    # 失敗の数えるのは haiku だけ。sonnet の失敗は数えない
    ledger = _write_ledger(
        tmp_path / "l.jsonl",
        [_row("sonnet", "作業X", "fail"), _row("sonnet", "作業X", "fail")],
    )
    assert _run(["gate", "--model", "sonnet", "--task", "作業X"], ledger) == 1


def test_add_then_report_count_increases(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # add で1行増え、report の総数が1増える
    ledger = tmp_path / "sub" / "l.jsonl"
    assert _run(["add", "--model", "haiku", "--type", "general-purpose", "--task", "T",
                 "--outcome", "ok", "--reason", "既定"], ledger) == 0
    assert _run(["report"], ledger) == 0
    out = capsys.readouterr().out
    assert "記録の総数: 1" in out
    assert "haiku: 1 回 (100.0%)" in out


def test_add_writes_today_date_and_japanese(tmp_path: Path) -> None:
    # add は今日の日付 (YYYY-MM-DD) を入れ、日本語をそのまま書く
    ledger = tmp_path / "l.jsonl"
    _run(["add", "--model", "sonnet", "--type", "general-purpose", "--task", "段階4",
          "--outcome", "fail", "--reason", "理由"], ledger)
    row = json.loads(ledger.read_text(encoding="utf-8").strip())
    assert row["model"] == "sonnet"
    assert row["task"] == "段階4"
    assert row["outcome"] == "fail"
    assert row["reason"] == "理由"
    assert len(row["date"]) == 10 and row["date"][4] == "-" and row["date"][7] == "-"
    assert "段階4" in ledger.read_text(encoding="utf-8")


def test_report_percent_and_difference(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # haiku 3 件・sonnet 1 件: haiku 75.0%、sonnet 25.0%、目標との差を表示する
    ledger = _write_ledger(
        tmp_path / "l.jsonl",
        [_row("haiku"), _row("haiku"), _row("haiku"), _row("sonnet")],
    )
    assert _run(["report"], ledger) == 0
    out = capsys.readouterr().out
    assert "記録の総数: 4" in out
    assert "haiku: 3 回 (75.0%)" in out
    assert "sonnet: 1 回 (25.0%)" in out
    assert "-20.0pt" in out  # haiku: 75 - 95


def test_invalid_lines_skipped_with_line_number(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # 不正な行は読み飛ばし、標準エラーに行番号を出す。正しい行は数える
    ledger = tmp_path / "l.jsonl"
    ledger.write_text(
        "\n".join([
            _row("haiku"),
            "これはJSONではない",
            json.dumps({"model": "haiku", "task": "T", "outcome": "maybe"}),
            "",
            _row("haiku"),
        ]) + "\n",
        encoding="utf-8",
    )
    assert _run(["report"], ledger) == 0
    captured = capsys.readouterr()
    assert "記録の総数: 2" in captured.out
    assert "2 行目" in captured.err
    assert "3 行目" in captured.err
    assert "5 行目" not in captured.err


def test_ledger_option_first_then_report_works(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # --ledger を先頭に置いた形で report が動き、終了コード 0 で総数を表示する
    ledger = _write_ledger(tmp_path / "l.jsonl", [_row("haiku"), _row("opus")])
    assert agent_usage.main(["--ledger", str(ledger), "report"]) == 0
    assert "記録の総数: 2" in capsys.readouterr().out


def test_add_blank_task_rejected_and_ledger_unchanged(tmp_path: Path) -> None:
    # task が空文字または空白だけの add は、終了コード 2 で止まり、台帳の内容を変えない
    ledger = _write_ledger(tmp_path / "l.jsonl", [_row("haiku")])
    before = ledger.read_bytes()
    for task in ("", "   "):
        with pytest.raises(SystemExit) as exc:
            _run(["add", "--model", "haiku", "--type", "general-purpose", "--task", task,
                  "--outcome", "ok", "--reason", "理由"], ledger)
        assert exc.value.code != 0
    assert ledger.read_bytes() == before


@pytest.mark.parametrize("trailing_newline", [True, False])
def test_add_after_ledger_increases_total_by_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], trailing_newline: bool
) -> None:
    # 末尾に改行が無い台帳へ add しても、新旧の行が連結されず、総数が元の件数+1 になる
    rows = [_row("haiku"), _row("sonnet")]
    ledger = tmp_path / "l.jsonl"
    ledger.write_text("\n".join(rows) + ("\n" if trailing_newline else ""), encoding="utf-8")
    assert _run(["add", "--model", "haiku", "--type", "general-purpose", "--task", "作業B",
                 "--outcome", "ok", "--reason", "既定"], ledger) == 0
    # 追記後は、行が3つになり、空行や連結された行が無いこと
    assert len(ledger.read_text(encoding="utf-8").splitlines()) == 3
    assert _run(["report"], ledger) == 0
    captured = capsys.readouterr()
    assert "記録の総数: 3" in captured.out
    assert captured.err == ""


def test_real_ledger_is_not_touched_by_tests() -> None:
    # テストは既定の台帳を使わない。既定パスは ROOT 配下の docs/process にある想定の確認のみ
    assert agent_usage.DEFAULT_LEDGER == ROOT / "docs" / "process" / "agent-ledger.jsonl"
