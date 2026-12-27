"""打牌の評価を、単純なモンテカルロ（ランダムな展開の平均）で求める部品。

木探索ではない（UCB などの選択は行わない。深さ1の単純なモンテカルロ）。
打牌ごとに、ランダムな展開を simulations 回行い、その平均の結果を評価とする。
展開は「打牌後に、未見の牌から1枚引き、手牌から1枚ランダムに捨てて終える」という単純な模擬にする。
手がかりは StateView の自分の手牌だけで、相手の応手の仕組みは使わない。
部品は components.py の Component と同じ形（name と scores）を満たす。未登録（registry と components には入れない）。
"""

from dataclasses import dataclass

from mahjong.components import WIN_SCORE, action_key
from mahjong.rng import SplitMix64
from mahjong.shanten import shanten
from mahjong.state_view import StateView

# 既定の展開の回数（打牌ごと）
DEFAULT_SIMULATIONS = 50
# 同じ牌の枚数の上限（1種類は4枚）
COPIES_PER_KIND = 4


@dataclass
class _Node:
    # JSON-like comment
    # {
    #   "責務": { "_Node": "打牌の候補1つ分の、訪問回数と結果の合計を持つ木のノード" },
    #   "フィールド": {
    #     "kind": "打牌の種類（0〜33）",
    #     "visits": "このノードの展開の回数",
    #     "total": "展開の結果（評価）の合計"
    #   },
    #   "補足": ["根の直下に打牌の候補を置く（木の深さは1）"]
    # }
    kind: int
    visits: int = 0
    total: float = 0.0


# JSON-like comment
# {
#   "責務": { "_rollout": "打牌の後の、ランダムな展開を1回行い、終局の評価を求める" },
#   "処理": [
#     "手牌から打牌の種類を1枚減らす（手牌は変えない）",
#     "手牌の枚数が 13 枚になるので、未見の牌（自分の手牌から見て4枚未満の種類）から重み付きで1枚引く",
#     "手牌（14枚）から一様に1枚ランダムに捨て、13枚の型に戻す",
#     "13枚の型の向聴数を求め、評価は負の向聴数（小さいほど良い）とする"
#   ],
#   "引数": {
#     "own_hand": "自分の手牌の枚数（長さ34）",
#     "fixed": "副露の数",
#     "kind": "打牌の種類（0〜33）",
#     "rng": "展開に使う乱数生成器"
#   },
#   "戻り値": { "value": "展開の評価（負の向聴数、大きいほど良い）" },
#   "補足": ["同じ乱数生成器の状態からは、同じ値になる"]
# }
def _rollout(own_hand: tuple, fixed: int, kind: int, rng: SplitMix64) -> float:
    hand = list(own_hand)
    hand[kind] -= 1
    # 未見の牌（自分の手牌から見て、4枚未満の種類）の枚数を重みにして1枚引く
    unseen = [max(0, COPIES_PER_KIND - copies) for copies in hand]
    pool = sum(unseen)
    if pool > 0:
        pick = rng.randbelow(pool)
        for index, copies in enumerate(unseen):
            if pick < copies:
                hand[index] += 1
                break
            pick -= copies
        # 14枚になったので、手牌から一様に1枚捨てて13枚に戻す
        pick = rng.randbelow(sum(hand))
        for index, copies in enumerate(hand):
            if pick < copies:
                hand[index] -= 1
                break
            pick -= copies
    return -float(shanten(tuple(hand), fixed))


# JSON-like comment
# {
#   "責務": { "MctsComponent": "単純なモンテカルロ（ランダムな展開の平均）で打牌を評価する部品。木探索ではなく、UCB などの選択は行わない（深さ1）。打牌は展開の平均、和了は大きな定数、その他は 0 の点数を付ける" },
#   "フィールド": {
#     "name": "部品の名前（mc_rollout）",
#     "simulations": "打牌ごとの展開の回数",
#     "seed": "乱数の種（同じ種なら同じ結果になる）"
#   },
#   "処理": [
#     "打牌ごとに、選択（その打牌の節を選ぶ）、展開と評価（ランダムな展開）、逆伝播（訪問回数と合計の更新）を simulations 回繰り返す",
#     "打牌の点数は、その節の合計を訪問回数で割った平均にする（訪問が無ければ 0）"
#   ],
#   "補足": [
#     "展開の乱数は、点数を求めるたびに seed から作り直すため、同じ視点と同じ seed なら同じ結果になる",
#     "相手の手牌は使わない（StateView の自分の手牌だけを使う）"
#   ]
# }
class MctsComponent:
    name = "mc_rollout"

    # JSON-like comment
    # {
    #   "責務": { "__init__": "展開の回数と乱数の種を決めて、部品を作る" },
    #   "引数": {
    #     "simulations": "打牌ごとの展開の回数（0 以上。既定 50）",
    #     "seed": "乱数の種（既定 0）"
    #   },
    #   "エラー": { "ValueError": "simulations が 0 未満" }
    # }
    def __init__(self, simulations: int = DEFAULT_SIMULATIONS, seed: int = 0) -> None:
        if simulations < 0:
            raise ValueError("展開の回数 simulations は 0 以上にする")
        self.simulations = simulations
        self.seed = seed

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、単純なモンテカルロの点数を求める" },
    #   "処理": [
    #     "打牌の種類ごとに節を作り、乱数生成器を seed から1つ作る",
    #     "simulations 回、打牌の節ごとにランダムな展開で評価し、訪問回数と合計を更新する",
    #     "打牌は節の平均を点数にする。和了（tsumo、ron）は WIN_SCORE、それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        fixed = len(view.own_melds)
        rng = SplitMix64(self.seed)
        # 打牌の種類ごとに、1つの節を作る（同じ種類の打牌は同じ節を共有する）
        nodes: dict[int, _Node] = {}
        for action in view.legal:
            if action["type"] == "discard" and action["kind"] not in nodes:
                nodes[action["kind"]] = _Node(kind=action["kind"])

        for _ in range(self.simulations):
            for node in nodes.values():
                # 選択と展開（この節の打牌を、ランダムな展開で評価する）
                value = _rollout(view.own_hand, fixed, node.kind, rng)
                # 逆伝播（訪問回数と合計を更新する）
                node.visits += 1
                node.total += value

        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                node = nodes[action["kind"]]
                result[key] = node.total / node.visits if node.visits else 0.0
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
