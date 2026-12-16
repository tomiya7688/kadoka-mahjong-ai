"""依存方向検査スクリプト scripts/check_architecture.py のテスト（Issue #47）。"""

import sys
from pathlib import Path

# テストファイルは tests/ にあるので、リポジトリ直下の scripts を import できるようにする
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import check_architecture as ca  # noqa: E402

# 実リポジトリの src（テストファイルの ../src）
REPO_SRC = Path(__file__).resolve().parent.parent / "src"


# JSON-like comment
# {
#   "責務": { "make_src": "tmp_path に最小の src 構造を作る（相対パス → 本文の辞書を書き出す）" },
#   "引数": { "tmp_path": "テスト用の一時ディレクトリ", "files": "src からの相対パスと本文の辞書" },
#   "戻り値": { "src": "作成した src ディレクトリのパス" }
# }
def make_src(tmp_path, files):
    src = tmp_path / "src"
    for rel, text in files.items():
        target = src / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return src


# JSON-like comment
# {
#   "責務": { "test_allowed_import_has_no_violation": "許可された依存（app→core など）が違反にならないことを確認する" },
#   "検証の意図": { "正常系": "core は標準ライブラリのみ、app は core を import する構成が通ること" }
# }
def test_allowed_import_has_no_violation(tmp_path):
    src = make_src(
        tmp_path,
        {
            "mahjong/a.py": "import json\n",
            "mahjong_app/b.py": "from mahjong.a import x\n",
        },
    )
    assert ca.find_violations(src) == []


# JSON-like comment
# {
#   "責務": { "test_core_to_app_from_import_is_violation": "core から app への from import が違反になることを確認する" },
#   "検証の意図": { "禁止": "core が app に依存する from 文を検出し、元と先のパッケージ名を説明に含めること" }
# }
def test_core_to_app_from_import_is_violation(tmp_path):
    src = make_src(
        tmp_path,
        {
            "mahjong/a.py": "from mahjong_app.b import y\n",
            "mahjong_app/b.py": "y = 1\n",
        },
    )
    violations = ca.find_violations(src)
    assert len(violations) == 1
    assert "mahjong -> mahjong_app" in violations[0]


# JSON-like comment
# {
#   "責務": { "test_core_to_app_plain_import_is_violation": "core から app への import 文（from なし）も違反になることを確認する" },
#   "検証の意図": { "禁止": "import 文の形でも層違反を取りこぼさないこと" }
# }
def test_core_to_app_plain_import_is_violation(tmp_path):
    src = make_src(
        tmp_path,
        {
            "mahjong/a.py": "import mahjong_app.b\n",
            "mahjong_app/b.py": "y = 1\n",
        },
    )
    assert len(ca.find_violations(src)) == 1


# JSON-like comment
# {
#   "責務": { "test_relative_import_is_ignored": "相対 import が検査対象外であることを確認する" },
#   "検証の意図": { "例外": "from . import c は同一パッケージ内の参照なので違反にしないこと" }
# }
def test_relative_import_is_ignored(tmp_path):
    src = make_src(
        tmp_path,
        {
            "mahjong/a.py": "from . import c\n",
            "mahjong/c.py": "z = 1\n",
        },
    )
    assert ca.find_violations(src) == []


# JSON-like comment
# {
#   "責務": { "test_real_repository_has_no_violation": "実リポジトリの src に依存方向の違反が無いことを確認する" },
#   "検証の意図": { "実態": "現在のコードベースが層の許可表を守っていることを継続的に保証すること" }
# }
def test_real_repository_has_no_violation():
    assert ca.find_violations(REPO_SRC) == []


# JSON-like comment
# {
#   "責務": { "test_main_exit_code": "main が違反ありで 1、違反なしで 0 を返すことを確認する" },
#   "検証の意図": { "終了コード": "CI が終了コードで成否を判定できるよう、引数指定の src で両方の戻り値を確かめること" }
# }
def test_main_exit_code(tmp_path):
    bad = make_src(
        tmp_path / "bad",
        {
            "mahjong/a.py": "import mahjong_app.b\n",
            "mahjong_app/b.py": "y = 1\n",
        },
    )
    good = make_src(
        tmp_path / "good",
        {
            "mahjong/a.py": "import json\n",
            "mahjong_app/b.py": "from mahjong.a import x\n",
        },
    )
    assert ca.main([str(bad)]) == 1
    assert ca.main([str(good)]) == 0
