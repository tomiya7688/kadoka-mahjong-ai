"""次の並列バッチの候補収集スクリプトのテスト。

期待値は、scripts/next_batch.py の仕様（候補3種類、件数8未満で終了コード3、8〜12で0、
12超で先頭12件がバッチ、台帳は「## 未着手」だけを読む、gh の失敗は0件と警告）から導いた。
gh は差し替えた関数で代用し、実際の GitHub には接続しない。
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_SPEC = importlib.util.spec_from_file_location(
    "next_batch", ROOT / "scripts" / "next_batch.py"
)
assert _SPEC is not None and _SPEC.loader is not None
next_batch = importlib.util.module_from_spec(_SPEC)
sys.modules["next_batch"] = next_batch
_SPEC.loader.exec_module(next_batch)


def _backlog(n: int) -> str:
    """「## 未着手」に n 行の候補がある台帳の文字列を作る。"""
    lines = ["## 要約", "- 要約の行は候補にしない", "## 未着手（ブロッカーなし）"]
    lines += [f"- 未着手の項目 {i}" for i in range(n)]
    lines += ["## 完了", "- 完了の行は候補にしない"]
    return "\n".join(lines) + "\n"


def _fake_fetch(prs: int, issues: int):
    """PR と Issue の件数を指定した、gh の代用関数を返す。"""

    def fetch(endpoint: str) -> list:
        if "/pulls?" in endpoint:
            return [{"number": i, "title": f"PR {i}"} for i in range(prs)]
        if "/issues?" in endpoint:
            return [{"number": 100 + i, "title": f"Issue {i}"} for i in range(issues)]
        raise AssertionError(endpoint)

    return fetch


def _rows(capsys) -> tuple[list[dict], dict]:
    """標準出力を読み、候補の行と最後の合計の行に分ける。"""
    out = capsys.readouterr().out.strip().splitlines()
    rows = [json.loads(line) for line in out[:-1]]
    return rows, json.loads(out[-1])


def test_under_eight_exits_3_and_lists_all(capsys) -> None:
    # PR 2 件 + Issue 1 件 + 台帳 3 件 = 6 件は、8 未満なので終了コード 3
    rc = next_batch.main([], fetch=_fake_fetch(2, 1), backlog_text=_backlog(3))
    rows, summary = _rows(capsys)
    assert rc == 3
    assert len(rows) == 6
    assert summary["合計"] == 6


@pytest.mark.parametrize("total", [8, 10, 12])
def test_eight_to_twelve_exits_0(capsys, total: int) -> None:
    # 8〜12 件は、すべてバッチになり終了コード 0
    rc = next_batch.main([], fetch=_fake_fetch(0, 0), backlog_text=_backlog(total))
    rows, summary = _rows(capsys)
    assert rc == 0
    assert summary["合計"] == total
    assert summary["補充件数"] == 0
    assert all(row["区分"] == "バッチ" for row in rows)


def test_over_twelve_first_twelve_are_batch(capsys) -> None:
    # 15 件あれば、先頭 12 件がバッチ、残り 3 件が補充。終了コードは 0
    rc = next_batch.main([], fetch=_fake_fetch(0, 0), backlog_text=_backlog(15))
    rows, summary = _rows(capsys)
    assert rc == 0
    assert [row["区分"] for row in rows[:12]] == ["バッチ"] * 12
    assert [row["区分"] for row in rows[12:]] == ["補充"] * 3
    assert summary["バッチ件数"] == 12
    assert summary["補充件数"] == 3


def test_limit_option_changes_batch_size(capsys) -> None:
    # --limit 8 なら、10 件のうち先頭 8 件がバッチ
    rc = next_batch.main(["--limit", "8"], fetch=_fake_fetch(0, 0), backlog_text=_backlog(10))
    rows, summary = _rows(capsys)
    assert rc == 0
    assert summary["バッチ件数"] == 8
    assert summary["補充件数"] == 2
    assert rows[8]["区分"] == "補充"


def test_limit_below_eight_is_rejected() -> None:
    # --limit が 8 未満は、引数の誤りとして終了コード 2
    with pytest.raises(SystemExit) as info:
        next_batch.main(["--limit", "7"], fetch=_fake_fetch(0, 0), backlog_text=_backlog(10))
    assert info.value.code == 2


def test_backlog_only_unstarted_section() -> None:
    # 「## 未着手」の中の「- 」行だけを拾い、入れ子の行・他の見出しの行は拾わない
    text = (
        "## 要約\n- 要約の行\n"
        "## 未着手\n- 候補 A\n  - 入れ子の行\n- 候補 B\n"
        "## 完了\n- 完了の行\n"
    )
    assert next_batch.read_backlog_items(text) == ["- 候補 A", "- 候補 B"]


def test_backlog_label_is_first_60_chars() -> None:
    # 台帳のラベルは行の先頭 60 文字
    long_line = "- " + "あ" * 100
    text = f"## 未着手\n{long_line}\n"
    assert next_batch.read_backlog_items(text) == [long_line[:60]]


def test_gh_failure_counts_as_zero_and_warns(capsys) -> None:
    # gh が失敗したら、PR の候補を 0 件として扱い、標準エラーに理由を1行出す
    def failing(endpoint: str) -> list:
        if "/pulls?" in endpoint:
            raise next_batch.GhError("テスト用の失敗")
        return []

    rc = next_batch.main([], fetch=failing, backlog_text=_backlog(8))
    captured = capsys.readouterr()
    assert rc == 0
    assert "PRの候補を0件として扱います" in captured.err
    assert "テスト用の失敗" in captured.err
    assert captured.err.count("\n") == 1
    summary = json.loads(captured.out.strip().splitlines()[-1])
    assert summary["種類ごと"]["PRの処理"] == 0
    assert summary["種類ごと"]["実装または設計"] == 8


def test_issue_excludes_pull_request() -> None:
    # pull_request を含む項目は Issue ではないので除く
    def fetch(endpoint: str) -> list:
        if "/issues?" in endpoint:
            return [
                {"number": 1, "title": "本物の Issue"},
                {"number": 2, "title": "PR", "pull_request": {"url": "x"}},
            ]
        return []

    cands, warnings = next_batch.collect_candidates(fetch, None)
    issue_labels = [c.label for c in cands if c.kind == "Issueの確認"]
    assert issue_labels == ["Issue #1 本物の Issue"]
    assert warnings == ["台帳の候補を0件として扱います: 台帳を読めません"]


def test_labels_for_pr_and_issue() -> None:
    # PR と Issue のラベルは「番号」と「題名」の形
    cands, _ = next_batch.collect_candidates(_fake_fetch(1, 1), None)
    labels = {c.kind: c.label for c in cands}
    assert labels["PRの処理"] == "PR処理 #0 PR 0"
    assert labels["Issueの確認"] == "Issue #100 Issue 0"


def test_open_words_outside_section_become_candidates() -> None:
    # 「実装済み」の字下げ行に「残り」があれば、未完了の候補になる。完了の行と「未着手」の節は除く
    text = (
        "## 未着手\n- 候補 A\n"
        "## 進行中\n"
        "- 雀魂の作業\n"
        "  - 実装済み。残りは評価の組み込み\n"
        "- 別の判断を待つ項目\n"
        "- 完了した作業の残り\n"
        "## 完了\n- 未確認の項目（完了の節）\n"
    )
    assert next_batch.read_backlog_items(text) == ["- 候補 A"]
    assert next_batch.read_backlog_open_items(text) == [
        "- 実装済み。残りは評価の組み込み",
        "- 別の判断を待つ項目",
    ]


def test_pr_endpoint_is_open_only() -> None:
    # PR は開いている PR（state=open）だけを候補にする
    endpoints: list[str] = []

    def fetch(endpoint: str) -> list:
        endpoints.append(endpoint)
        return []

    next_batch.collect_candidates(fetch, None)
    pr_endpoints = [e for e in endpoints if "/pulls?" in e]
    assert pr_endpoints == ["repos/tomiya7688/kadoka-mahjong-ai/pulls?state=open&per_page=100"]
