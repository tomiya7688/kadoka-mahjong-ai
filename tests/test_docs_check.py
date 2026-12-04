"""設計書の検査スクリプト（scripts/check_docs.py）のテスト。切れたリンクを見つけることを確かめる。"""

import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "check_docs", Path(__file__).resolve().parent.parent / "scripts" / "check_docs.py"
)
check_docs = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_docs)


def test_broken_file_link_is_reported(tmp_path):
    # 存在しないファイルへのリンクは問題として報告される
    page = tmp_path / "page.md"
    page.write_text("[存在しない](missing.md)\n", encoding="utf-8")
    assert check_docs.check_file(page)


def test_existing_link_and_anchor_pass(tmp_path):
    # 存在するファイルと、その見出しへのリンクは問題にならない
    other = tmp_path / "other.md"
    other.write_text("# 見出し\n\n本文\n", encoding="utf-8")
    page = tmp_path / "page.md"
    page.write_text("[別の文書](other.md) と [見出し](other.md#見出し)\n", encoding="utf-8")
    assert check_docs.check_file(page) == []


def test_missing_anchor_is_reported(tmp_path):
    # 見出しがないアンカーは問題として報告される
    other = tmp_path / "other.md"
    other.write_text("# 見出し\n", encoding="utf-8")
    page = tmp_path / "page.md"
    page.write_text("[別の見出し](other.md#ない見出し)\n", encoding="utf-8")
    assert check_docs.check_file(page)


def test_external_links_are_not_checked(tmp_path):
    # 外部のURLは検査の対象外（ネットワークを使わない）
    page = tmp_path / "page.md"
    page.write_text("[外部](https://example.com/none)\n", encoding="utf-8")
    assert check_docs.check_file(page) == []
