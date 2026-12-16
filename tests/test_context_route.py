"""AI_CONTEXT.md の表と、表から絞るスクリプト scripts/context_route.py のテスト。"""

import re
import sys
from pathlib import Path

import pytest

# テストファイルは tests/ にあるので、リポジトリ直下の scripts を import できるようにする
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import context_route as cr  # noqa: E402

# バッククォートで囲んだ文字列（パスの候補）
_BACKTICK = re.compile(r"`([^`]+)`")
# Markdown のリンク [文字](相対パス) の相対パス部分
_MD_LINK = re.compile(r"\[[^\]]*\]\(([^)\s#]+)\)")
# 検証コマンドの「python3 -m pytest -q tests/...」のテストファイル部分
_PYTEST_FILE = re.compile(r"python3 -m pytest -q ([^\s`]+)")


# JSON-like comment
# {
#   "責務": { "referenced_paths": "1行から、実在を確かめるべきパスを抜き出す（対象・設計書・検証コマンド）" },
#   "引数": { "row": "作業・対象・設計書・検証コマンドの組" },
#   "戻り値": { "paths": "AI_CONTEXT.md からの相対パス（リポジトリルートからの相対として扱う）の一覧" }
# }
def referenced_paths(row: tuple[str, str, str, str]) -> list[str]:
    _work, target, design, command = row
    # 対象列は、バッククォートを外してからカンマで区切ったパスを確かめる
    paths = [part.strip() for part in target.replace("`", "").split(",") if part.strip()]
    paths += _BACKTICK.findall(design)
    paths += _MD_LINK.findall(design)
    paths += _PYTEST_FILE.findall(command)
    return paths


# JSON-like comment
# {
#   "責務": { "missing_paths": "表の全行で参照されているパスのうち、リポジトリに無いものを列挙する" },
#   "引数": { "rows": "表の行の一覧" },
#   "戻り値": { "missing": "実在しなかったパス（「作業: パス」の形の文字列）の一覧" }
# }
def missing_paths(rows: list[tuple[str, str, str, str]]) -> list[str]:
    missing: list[str] = []
    for row in rows:
        for path in referenced_paths(row):
            if not (REPO_ROOT / path).exists():
                missing.append(f"{row[0]}: {path}")
    return missing


# JSON-like comment
# {
#   "責務": { "test_parse_rows_drops_separator_and_header": "区切り行とヘッダー行が除かれ、4列の組になることを確かめる" },
#   "引数": { "tmp_path": "テスト用の一時ディレクトリ" },
#   "戻り値": { "none": "なし（検証の失敗は assert で表す）" },
#   "検証の意図": "表の形の行だけが組になり、前後の空白が除かれることを確かめる"
# }
def test_parse_rows_drops_separator_and_header(tmp_path):
    text = (
        "# 見出し\n"
        "| 作業 | 対象（コード・テスト） | 設計書 | 検証コマンド |\n"
        "| --- | --- | --- | --- |\n"
        "|  対局  | src/a.py, tests/test_a.py |  [対局](docs/a.md) | `python3 -m pytest -q tests/test_a.py` |\n"
        "本文の行\n"
        "| 不完全 | 1列だけ |\n"
    )
    rows = cr.parse_rows(text)
    assert rows == [
        (
            "対局",
            "src/a.py, tests/test_a.py",
            "[対局](docs/a.md)",
            "`python3 -m pytest -q tests/test_a.py`",
        )
    ]


# JSON-like comment
# {
#   "責務": { "test_main_keyword_match": "キーワードに一致する作業名を出し、終了コード 0 を返すことを確かめる" },
#   "引数": { "capsys": "標準出力と標準エラーを取る pytest の仕組み" },
#   "戻り値": { "none": "なし（検証の失敗は assert で表す）" },
#   "検証の意図": "大文字小文字を無視して該当の作業名が出ることを確かめる"
# }
def test_main_keyword_match(capsys, monkeypatch):
    assert cr.main(["対局"]) == 0
    out = capsys.readouterr().out
    assert "## 対局エンジン" in out
    assert "python3 -m pytest -q tests/test_scoring.py" in out

    # 大文字小文字を無視することを、固定の行で確かめる
    monkeypatch.setattr(cr, "load_rows", lambda path=None: [("Alpha Work", "a", "b", "c"), ("Beta", "d", "e", "f")])
    assert cr.main(["alpha"]) == 0
    out = capsys.readouterr().out
    assert "## Alpha Work" in out
    assert "## Beta" not in out


# JSON-like comment
# {
#   "責務": { "test_main_no_match": "該当する作業がないときに終了コード 1 を返すことを確かめる" },
#   "引数": { "capsys": "標準出力と標準エラーを取る pytest の仕組み" },
#   "戻り値": { "none": "なし（検証の失敗は assert で表す）" },
#   "検証の意図": "該当なしの場合に、誤って全行を出さないことを確かめる"
# }
def test_main_no_match(capsys):
    assert cr.main(["存在しない作業キーワード"]) == 1
    out = capsys.readouterr().out
    assert "該当する作業がありません" in out


# JSON-like comment
# {
#   "責務": { "test_main_without_keyword": "キーワードも --all も無いときに使い方を出し、終了コード 2 を返す" },
#   "引数": { "capsys": "標準出力と標準エラーを取る pytest の仕組み" },
#   "戻り値": { "none": "なし（検証の失敗は assert で表す）" },
#   "検証の意図": "引数の無い実行で全行を出さず、使い方だけを出すことを確かめる"
# }
def test_main_without_keyword(capsys):
    assert cr.main([]) == 2
    captured = capsys.readouterr()
    assert "使い方" in captured.err
    assert "## " not in captured.out


# JSON-like comment
# {
#   "責務": { "test_main_all_prints_every_row": "--all で表の全行が出ることを確かめる" },
#   "引数": { "capsys": "標準出力と標準エラーを取る pytest の仕組み" },
#   "戻り値": { "none": "なし（検証の失敗は assert で表す）" },
#   "検証の意図": "--all の出力に、表の作業名がすべて含まれることを確かめる"
# }
def test_main_all_prints_every_row(capsys):
    assert cr.main(["--all"]) == 0
    out = capsys.readouterr().out
    rows = cr.load_rows()
    assert len(rows) > 0
    for work, _target, _design, _command in rows:
        assert f"## {work}" in out


# JSON-like comment
# {
#   "責務": { "test_referenced_paths_exist": "AI_CONTEXT.md の全行で参照されるパスが実在することを確かめる" },
#   "引数": { "none": "引数なし（実リポジトリの AI_CONTEXT.md を読む）" },
#   "戻り値": { "none": "なし（実在しないパスがあれば assert で失敗させる）" },
#   "検証の意図": "表の参照先（コード・テスト・設計書）が実在し、表と実物のずれを検出できることを確かめる"
# }
def test_referenced_paths_exist():
    rows = cr.load_rows()
    assert rows, "AI_CONTEXT.md の表の行が1つも読めませんでした"
    missing = missing_paths(rows)
    assert not missing, "AI_CONTEXT.md に実在しないパスがあります:\n" + "\n".join(missing)


# JSON-like comment
# {
#   "責務": { "test_each_row_has_reference": "表の各行に、確かめるべき参照（パス）が1つ以上あることを確かめる" },
#   "引数": { "row": "表の1行（作業・対象・設計書・検証コマンドの組）" },
#   "戻り値": { "none": "なし（検証の失敗は assert で表す）" },
#   "検証の意図": "参照が抜けた行（確かめられない行）が表に残らないことを確かめる"
# }
@pytest.mark.parametrize("row", cr.load_rows(), ids=lambda row: row[0])
def test_each_row_has_reference(row):
    assert referenced_paths(row), f"参照パスが見つかりません: {row[0]}"
