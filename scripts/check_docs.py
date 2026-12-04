"""設計書の検査。相対リンクの先のファイルと、見出しへのリンク（#）を確かめる。

使い方: python3 scripts/check_docs.py
戻り値: 問題がなければ 0、リンク切れがあれば 1 を返す（CIで失敗させるため）。
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# 検査する文書（docs配下と、リポジトリ直下の主要な文書）
TARGETS = sorted(list((ROOT / "docs").rglob("*.md")) + [ROOT / "README.md", ROOT / "CONTRIBUTING.md"])
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)


# JSON-like comment
# {
#   "責務": { "slugify": "見出しの文字列を、GitHubのアンカー名の形に変える" },
#   "処理": ["小文字にする", "英数字・ハイフン・アンダーバー・日本語以外を取り除く", "空白をハイフンにする"],
#   "引数": { "text": "見出しの文字列" },
#   "戻り値": { "slug": "アンカー名" }
# }
def slugify(text: str) -> str:
    text = re.sub(r"`", "", text).strip().lower()
    text = re.sub(r"[^\w\- ぀-ヿ一-鿿]", "", text)
    return text.replace(" ", "-")


# JSON-like comment
# {
#   "責務": { "anchors_of": "文書の見出しのアンカー名の集合を作る" },
#   "引数": { "path": "文書のパス" },
#   "戻り値": { "anchors": "アンカー名の集合" }
# }
def anchors_of(path: Path) -> set[str]:
    text = path.read_text(encoding="utf-8")
    return {slugify(match) for match in HEADING.findall(text)}


# JSON-like comment
# {
#   "責務": { "_shown": "問題の表示用に、文書のパスをリポジトリからの相対パスにする（外なら全体のパス）" },
#   "引数": { "path": "文書のパス" },
#   "戻り値": { "shown": "表示用のパス" }
# }
def _shown(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


# JSON-like comment
# {
#   "責務": { "check_file": "1つの文書のリンクを検査し、問題の一覧を返す" },
#   "処理": [
#     "外部のURL（http・https・mailto）は対象外",
#     "相対リンクは、リンク元の場所から解決してファイルの存在を確かめる",
#     "#付きのリンクは、その文書内か移動先の見出しにアンカーがあるかを確かめる"
#   ],
#   "引数": { "path": "検査する文書のパス" },
#   "戻り値": { "problems": "問題の説明の列" }
# }
def check_file(path: Path) -> list[str]:
    problems = []
    text = path.read_text(encoding="utf-8")
    for target in LINK.findall(text):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        file_part, _, anchor = target.partition("#")
        dest = path if file_part == "" else (path.parent / file_part).resolve()
        if not dest.exists():
            problems.append(f"{_shown(path)}: リンク先がありません: {target}")
            continue
        if anchor and dest.suffix == ".md" and anchor not in anchors_of(dest):
            problems.append(f"{_shown(path)}: 見出しがありません: {target}")
    return problems


# JSON-like comment
# {
#   "責務": { "main": "全ての対象文書を検査し、問題があれば表示して終了コードを返す" },
#   "戻り値": { "code": "問題がなければ0、あれば1" }
# }
def main() -> int:
    problems = []
    for path in TARGETS:
        if path.exists():
            problems.extend(check_file(path))
    for problem in problems:
        print(problem)
    print(f"検査した文書: {len(TARGETS)}、問題: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
