"""αβ法（枝刈り付きの探索）の部品（AlphaBetaComponent）。

設計: docs/features/ai-method-search.md（最初の対象の決定）
同じ評価（method_minimax.py の MinimaxComponent）を、α-β の枝刈りで探索する。
入力は自分の視点（StateView）だけで、相手の手牌は使わない。
部品は components.py の Component と同じ形（name と scores）を満たす。未登録（COMPONENTS には入れない）。
"""

import math
from collections.abc import Callable, Sequence
from typing import Any

from mahjong.components import action_key
from mahjong.method_minimax import MinimaxComponent
from mahjong.state_view import StateView


# JSON-like comment
# {
#   "責務": { "SearchCounter": "探索で訪れたノードの数を数える" },
#   "フィールド": { "nodes": "訪れたノードの数（葉を含む）" },
#   "副作用": "alphabeta と minimax の呼び出しごとに nodes が増える"
# }
class SearchCounter:
    def __init__(self) -> None:
        self.nodes = 0


# JSON-like comment
# {
#   "責務": { "alphabeta": "α-β の枝刈りを使って、深さ depth までの探索値を求める" },
#   "処理": [
#     "訪れたノードを counter に数える",
#     "深さが 0、または子が無ければ葉の値 value(node) を返す",
#     "最大化の節は子の最大値、最小化の節は子の最小値を取り、α と β で枝刈りする",
#     "α が β 以上になったら残りの子を調べない"
#   ],
#   "引数": {
#     "node": "探索する節",
#     "depth": "残りの探索の深さ（0 なら葉として評価する）",
#     "alpha": "最大化側が既に保証している下限",
#     "beta": "最小化側が既に保証している上限",
#     "maximizing": "True なら最大化の節、False なら最小化の節",
#     "children": "節から子の節の列を返す関数",
#     "value": "葉の節の値を返す関数",
#     "counter": "訪れたノードを数える SearchCounter"
#   },
#   "戻り値": { "value": "この節の探索値。全窓（alpha=-inf, beta=+inf）で呼んだ時だけ minimax と同じ値になる" },
#   "補足": [
#     "子が無い節は深さが残っていても葉として扱う",
#     "minimax と一致する保証は、根を全窓で呼んだ時だけ。窓付きの呼び出しは fail-soft のため、窓の外の値を返すことがある（内部用に限定する）",
#     "AlphaBetaComponent の根の呼び出しは必ず全窓にする"
#   ]
# }
def alphabeta(
    node: Any,
    depth: int,
    alpha: float,
    beta: float,
    maximizing: bool,
    children: Callable[[Any], Sequence[Any]],
    value: Callable[[Any], float],
    counter: SearchCounter,
) -> float:
    counter.nodes += 1
    kids = children(node) if depth > 0 else ()
    if depth == 0 or not kids:
        return value(node)
    if maximizing:
        best = -math.inf
        for kid in kids:
            best = max(best, alphabeta(kid, depth - 1, alpha, beta, False, children, value, counter))
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = math.inf
    for kid in kids:
        best = min(best, alphabeta(kid, depth - 1, alpha, beta, True, children, value, counter))
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


# JSON-like comment
# {
#   "責務": { "minimax": "枝刈りなしで深さ depth までの探索値を求める（alphabeta と比べるための基準）" },
#   "引数": {
#     "node": "探索する節",
#     "depth": "残りの探索の深さ",
#     "maximizing": "True なら最大化の節、False なら最小化の節",
#     "children": "節から子の節の列を返す関数",
#     "value": "葉の節の値を返す関数",
#     "counter": "訪れたノードを数える SearchCounter"
#   },
#   "戻り値": { "value": "この節の探索値" }
# }
def minimax(
    node: Any,
    depth: int,
    maximizing: bool,
    children: Callable[[Any], Sequence[Any]],
    value: Callable[[Any], float],
    counter: SearchCounter,
) -> float:
    counter.nodes += 1
    kids = children(node) if depth > 0 else ()
    if depth == 0 or not kids:
        return value(node)
    results = [minimax(kid, depth - 1, not maximizing, children, value, counter) for kid in kids]
    return max(results) if maximizing else min(results)


# JSON-like comment
# {
#   "責務": { "AlphaBetaComponent": "α-β 法の探索の部品。評価は MinimaxComponent と同じものを使い、探索だけを α-β の枝刈りで行う" },
#   "フィールド": {
#     "name": "部品の名前（alphabeta）",
#     "depth": "探索の深さ（既定 1）"
#   },
#   "処理": [
#     "深さ 1 の探索は、合法な打牌と和了などの行動を葉として、同じ評価の点数を求める",
#     "深さ 2 以上は、打牌後の相手の応手を表す手順がまだ無いため NotImplementedError にする"
#   ],
#   "補足": [
#     "相手の手牌は使わない（StateView の自分の情報だけを使う）",
#     "レジストリ（COMPONENTS）には登録しない"
#   ]
# }
class AlphaBetaComponent:
    name = "alphabeta"

    # JSON-like comment
    # {
    #   "責務": { "__init__": "探索の深さを決める" },
    #   "引数": { "depth": "探索の深さ（1 以上。既定 1）" },
    #   "副作用": "depth が 1 未満なら ValueError、2 以上なら NotImplementedError を送出する",
    #   "補足": ["深さ 2 以上の探索には、打牌後の状態を表す手順（遷移）が必要で、まだ無い"]
    # }
    def __init__(self, depth: int = 1) -> None:
        if depth < 1:
            raise ValueError("depth は 1 以上にしてください")
        if depth > 1:
            raise NotImplementedError("深さ 2 以上は、打牌後の応手を表す遷移がまだ無いため未対応です")
        self.depth = depth

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、α-β 探索で求めた点数を求める" },
    #   "処理": [
    #     "MinimaxComponent の評価で、各行動の葉の値を求める",
    #     "根の節の子を行動として、alphabeta を全窓（alpha=-inf, beta=+inf）で呼び、探索値を求める",
    #     "行動の識別子ごとに探索値を辞書へ入れる"
    #   ],
    #   "補足": ["窓付きの alphabeta は内部用で、ここからは全窓だけを使う（minimax と一致するのは全窓の時だけ）"],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から有限の点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        leaf = MinimaxComponent().scores(view)
        actions = list(view.legal)
        keys = [action_key(action) for action in actions]
        result: dict[str, float] = {}
        counter = SearchCounter()
        # 根の子は行動そのもの（識別子）で、葉の値は評価の点数
        for key in keys:
            result[key] = alphabeta(
                key,
                self.depth - 1,
                -math.inf,
                math.inf,
                True,
                lambda _node: (),
                lambda node: leaf[node],
                counter,
            )
        return result
