"""候補ファイルから、候補名の方策（policy）を作る。

候補ファイル（候補名 → 部品の重み の JSON）は register-candidates が読む形式をそのまま使う。
検査は league_cli の _read_candidate_file に任せ、ここでは新しい検査規則を作らない。
方策の作成は mahjong.components.make_policy に任せる。ファイルへの読み取り以外の副作用は無い。
"""

from collections.abc import Callable
from pathlib import Path

from mahjong.components import make_policy
from mahjong.state_view import StateView
from mahjong_app.league_cli import _read_candidate_file


# JSON-like comment
# {
#   "責務": { "load_candidate_policy": "候補ファイルの指定の候補名から重みを読み、その重みで作った方策を返す" },
#   "処理": [
#     "_read_candidate_file で候補ファイルを読み、形式（有限の数、空でない重み など）を検査する",
#     "候補名が候補ファイルに無ければ ValueError にする",
#     "候補の重みを make_policy に渡し、方策（状態ビューから行動の辞書を返す関数）を作る"
#   ],
#   "引数": {
#     "path": "候補ファイルのパス（候補名 → 部品の重み の JSON オブジェクト）",
#     "name": "使う候補の名前（gen{世代:03d}-c{番号:03d} の形式など、ファイル内のキー）"
#   },
#   "戻り値": { "policy": "StateView を受け取り、合法な行動の辞書を返す関数" },
#   "エラー": {
#     "ValueError": "ファイルが読めない・形式が誤っている（_read_candidate_file の検査）、候補名が無い、重みに有限でない数や bool がある、重みが空、未知の部品名がある（make_policy の検査）"
#   },
#   "補足": ["重みは _read_candidate_file が検査するため、ここでは重複して検査しない"]
# }
def load_candidate_policy(path: Path, name: str) -> Callable[[StateView], dict]:
    candidates = _read_candidate_file(Path(path))
    if name not in candidates:
        raise ValueError(f"候補名が候補ファイルにありません: {name!r}")
    return make_policy(candidates[name])
