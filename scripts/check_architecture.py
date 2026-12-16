#!/usr/bin/env python3
"""依存方向を機械検査するスクリプト（Issue #47）。

標準ライブラリの ast だけで .py を読み、層の許可表に反する import を検出する。
"""

# JSON-like comment
# {
#   "責務": { "LAYER_OF": "トップレベルパッケージ名から層名への対応表" },
#   "補足": { "値": "層名は ALLOWED のキーと一致させる" }
# }
LAYER_OF = {"mahjong": "core", "mahjong_app": "app"}

# JSON-like comment
# {
#   "責務": { "ALLOWED": "層ごとに import してよい層の集合を定める許可表" },
#   "補足": { "core": "core のみ", "app": "core と app" }
# }
ALLOWED = {"core": {"core"}, "app": {"core", "app"}}

import ast
import sys
from pathlib import Path


# JSON-like comment
# {
#   "責務": { "imported_top_modules": "1つの .py の import 文と from 文のトップレベル名を集める" },
#   "処理": { "ast": "ソースを構文木にして Import と ImportFrom を走査する", "相対import": "level が 0 より大きいものは除く" },
#   "引数": { "path": "読む .py ファイルのパス" },
#   "戻り値": { "names": "トップレベル名の集合" },
#   "エラー": { "SyntaxError": "構文として解釈できないファイルでは例外をそのまま送出する" }
# }
def imported_top_modules(path) -> set[str]:
    # ファイルを UTF-8 として読み、構文木を作る
    source = Path(path).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        # import a.b や import a を先頭要素で記録する
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[0])
        # from a.b import c を先頭要素で記録する。相対 import は対象外とする
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
    return names


# JSON-like comment
# {
#   "責務": { "find_violations": "層の許可表に反する import を集める" },
#   "処理": {
#     "走査": "LAYER_OF のキーに対応する src 直下のディレクトリ配下の全 .py を読む",
#     "判定": "import 先が LAYER_OF にあり、その層が許可表に無ければ違反とする",
#     "無視": "LAYER_OF に無い名前（標準ライブラリ・外部）と、存在しないパッケージは対象外とする"
#   },
#   "引数": { "src_root": "検査する src ディレクトリ" },
#   "戻り値": { "violations": "\"ファイルパス: 元パッケージ -> 先パッケージ\" 形式の違反説明の一覧" }
# }
def find_violations(src_root) -> list[str]:
    root = Path(src_root)
    violations: list[str] = []
    for pkg, src_layer in LAYER_OF.items():
        pkg_dir = root / pkg
        # 存在しないパッケージは検査対象が無いので飛ばす
        if not pkg_dir.is_dir():
            continue
        # 並びを安定させるため、ファイル名順に読む
        for py in sorted(pkg_dir.rglob("*.py")):
            for mod in sorted(imported_top_modules(py)):
                # 層の定義が無い名前（標準ライブラリ・外部）は無視する
                if mod not in LAYER_OF:
                    continue
                tgt_layer = LAYER_OF[mod]
                if tgt_layer not in ALLOWED[src_layer]:
                    violations.append(f"{py}: {pkg} -> {mod}")
    return violations


# JSON-like comment
# {
#   "責務": { "main": "依存方向を検査し、結果を標準出力に出して終了コードを返す" },
#   "処理": {
#     "既定値": "引数が無ければこのスクリプトの ../src を検査する",
#     "違反あり": "各違反を1行ずつ出力し 1 を返す",
#     "違反なし": "成功メッセージを出力し 0 を返す"
#   },
#   "引数": { "argv": "コマンドライン引数（先頭要素を検査する src のパスとして使う）" },
#   "戻り値": { "exit_code": "違反があれば 1、無ければ 0" }
# }
def main(argv) -> int:
    # 引数が無ければリポジトリの src を既定の検査対象にする
    if argv:
        src = Path(argv[0])
    else:
        src = Path(__file__).resolve().parent.parent / "src"
    violations = find_violations(src)
    if violations:
        for line in violations:
            print(line)
        return 1
    print("依存方向の検査: 違反なし")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
