"""評価の部品と、重み付き合計で行動を選ぶ仕組み。

設計: docs/features/ai-components.md
部品は状態ビューを受け取り、行動ごとの点数（大きいほど良い）を返す。
"""

from typing import Callable, Protocol

from mahjong.state_view import StateView

# 和了の点数（部品の点数に関係なく最優先にするための大きな値）
WIN_SCORE = 1000.0
# 向聴数が分からない打牌の既定の向聴数（大きすぎる値で、最も悪い扱いにする）
UNKNOWN_SHANTEN = 99
# 数牌の数字（1〜9）ごとの位置の価値（1 と 9 は端で低く、5 付近ほど高い）
_NUMBER_WEIGHT = (1.0, 2.0, 3.0, 4.0, 4.0, 4.0, 3.0, 2.0, 1.0)
# JSON-like comment
# {
#   "責務": { "POSITION_WEIGHT": "牌の種類（0〜33）ごとの位置の価値の表（オセロの位置の重み表に当たる）" },
#   "処理": [
#     "数牌（0〜26）は、kind % 9 の位置を _NUMBER_WEIGHT で引く（数字 1〜9 に対応）",
#     "字牌（27〜33）は 1.0 とする"
#   ],
#   "フィールド": { "POSITION_WEIGHT": "長さ34のタプル。添字は牌の種類、値は価値（小さいほど捨てやすい）" },
#   "補足": ["値の並びは 1・9 が 1.0、2・8 が 2.0、3・7 が 3.0、4〜6 が 4.0"]
# }
POSITION_WEIGHT: tuple[float, ...] = tuple(
    1.0 if kind >= 27 else _NUMBER_WEIGHT[kind % 9] for kind in range(34)
)


# JSON-like comment
# {
#   "責務": { "action_key": "行動の辞書から、行動の識別子の文字列を作る" },
#   "処理": [
#     "打牌なら 'discard:<牌の種類>' を作る",
#     "立直を伴う打牌（riichi が真）なら、末尾に ':riichi' を付ける",
#     "副露（type が call）なら 'call:<meld>:<kind>' を作る",
#     "打牌と副露以外なら、行動の型（tsumo、ron、pass など）をそのまま返す"
#   ],
#   "引数": { "action": "合法な行動の辞書（type と、打牌なら kind と riichi を、副露なら meld と kind を持つ）" },
#   "戻り値": { "key": "行動の識別子の文字列" },
#   "補足": [
#     "riichi キーが無い、または False の打牌には ':riichi' を付けない",
#     "副露は meld と kind の組で区別し、チー・ポン・大明槓などを別々の点数にできるようにする"
#   ]
# }
def action_key(action: dict) -> str:
    if action["type"] == "discard":
        key = f"discard:{action['kind']}"
        # 立直を伴う打牌は、別の行動として区別する
        if action.get("riichi"):
            key += ":riichi"
        return key
    if action["type"] == "call":
        # 副露は meld と kind の組で区別する（同じ牌でも副露の種類が違えば別の行動）
        return f"call:{action['meld']}:{action['kind']}"
    return action["type"]


# JSON-like comment
# {
#   "責務": { "Component": "評価の部品の形（名前と、行動ごとの点数を返す関数）を決める" },
#   "フィールド": { "name": "部品の名前（重みの辞書のキーになる）" },
#   "補足": ["部品は、点数の辞書（行動の識別子 → 点数）を返す。点数は大きいほど良い"]
# }
class Component(Protocol):
    name: str

    # JSON-like comment
    # {
    #   "責務": { "scores": "状態ビューの合法な行動ごとに、部品の点数を求める" },
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]: ...


# JSON-like comment
# {
#   "責務": { "ShantenComponent": "向聴数の部品。打牌は捨てた後の向聴数の負の値、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（shanten）" },
#   "処理": [
#     "打牌は、捨てた後の向聴数の負の値を点数にする（向聴数が無い種類は 99 とする）",
#     "ツモ和了とロン和了は、大きな定数を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": ["既存の pick_min_shanten と同じ向きの評価（向聴数が小さいほど良い）"]
# }
class ShantenComponent:
    name = "shanten"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、向聴数に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、捨てた後の向聴数の負の値を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = -float(
                    view.discard_shanten.get(action["kind"], UNKNOWN_SHANTEN)
                )
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result


# JSON-like comment
# {
#   "責務": { "UkeireComponent": "受け入れ枚数の部品。打牌は捨てた後の受け入れ枚数（残り枚数の合計）、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（ukeire）" },
#   "処理": [
#     "打牌は、捨てた後の受け入れ枚数を点数にする（受け入れが無い種類は 0 とする）",
#     "ツモ和了とロン和了は、大きな定数を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": ["オセロの着手可能数に当たる考え方。受け入れが多い打牌ほど良い（点数は大きいほど良い）"]
# }
class UkeireComponent:
    name = "ukeire"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、受け入れ枚数に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、view.discard_ukeire の値を点数にする（無ければ 0）",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = float(view.discard_ukeire.get(action["kind"], 0))
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result


# JSON-like comment
# {
#   "責務": { "PositionComponent": "位置の重みの部品。打牌は牌の種類ごとの価値の負の値（価値が低い牌ほど良い）、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（position）" },
#   "処理": [
#     "打牌は、POSITION_WEIGHT の価値の負の値を点数にする",
#     "ツモ和了とロン和了は、大きな定数を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": ["オセロの位置の重み表に当たる考え方。価値の低い牌から捨てる評価（点数は大きいほど良い）"]
# }
class PositionComponent:
    name = "position"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、牌の位置の重みに基づく点数を求める" },
    #   "処理": [
    #     "打牌は、POSITION_WEIGHT の値の負の値を点数にする",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                result[key] = -POSITION_WEIGHT[action["kind"]]
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result


# JSON-like comment
# {
#   "責務": { "ConnectionComponent": "連の数の部品。打牌は捨てる牌の連の数の負の値（連が多い牌ほど残す）、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（connection）" },
#   "処理": [
#     "打牌は、手牌で同じ数牌の種類の差が1または2（隣または隔て）の枚数を数え、その負の値を点数にする（字牌は 0）",
#     "ツモ和了とロン和了は、大きな定数を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": ["五目並べの連の考え方に当たる。連が多い牌は手牌の形を作りやすいので、捨てにくくする（点数は大きいほど良い）"]
# }
class ConnectionComponent:
    name = "connection"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、連の数に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、連の数の負の値を点数にする（連の数は手牌の同じ数牌の種類の差が1または2の枚数の合計）",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        hand = view.own_hand
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                kind = action["kind"]
                # 字牌（27 以上）は連を作らないので 0 とする
                if kind >= 27:
                    result[key] = 0.0
                    continue
                # 同じ数牌の種類（3 色ごとの 9 種）の中で、差が1または2の種類の枚数を数える
                suit_start = (kind // 9) * 9
                count = 0
                for other in (kind - 2, kind - 1, kind + 1, kind + 2):
                    if suit_start <= other < suit_start + 9:
                        count += hand[other]
                result[key] = -float(count)
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result


# 既定の部品の登録（部品の名前 → 部品）。make_policy はこの登録から部品を選ぶ
COMPONENTS: dict[str, Component] = {
    "shanten": ShantenComponent(),
    "ukeire": UkeireComponent(),
    "position": PositionComponent(),
    "connection": ConnectionComponent(),
}


# JSON-like comment
# {
#   "責務": { "tie_key": "同点の比較に使う並び順のキー（小さいものを先に選ぶ）を行動から作る" },
#   "処理": [
#     "行動の型の順位を最初の要素にする（tsumo と ron は 0、discard は 1、pass は 2、それ以外は 3）",
#     "打牌なら牌の種類（kind）を、それ以外は 0 を次の要素にする",
#     "立直を伴わない（riichi が真でない）なら 0、立直なら 1 を最後の要素にする"
#   ],
#   "引数": { "action": "合法な行動の辞書（type と、打牌なら kind と riichi を持つ）" },
#   "戻り値": { "key": "行動の型の順位、牌の種類、立直の有無の3要素の組（小さいほど先）" },
#   "補足": ["同点の決め方を一箇所にまとめる。combine の和了の選択と、合計が同点の選択の両方で使う"]
# }
def tie_key(action: dict) -> tuple[int, int, int]:
    if action["type"] in ("tsumo", "ron"):
        type_rank = 0
    elif action["type"] == "discard":
        type_rank = 1
    elif action["type"] == "pass":
        type_rank = 2
    else:
        type_rank = 3
    kind = action["kind"] if action["type"] == "discard" else 0
    riichi = 1 if action.get("riichi") else 0
    return (type_rank, kind, riichi)


# JSON-like comment
# {
#   "責務": { "combine": "部品の点数を重み付きで足し、合計が最大の合法な行動を選ぶ" },
#   "処理": [
#     "重みの辞書にある部品名が、部品の辞書に無ければ ValueError にする",
#     "合法な行動が無ければ ValueError にする",
#     "和了（tsumo、ron）があれば、その中で tie_key が最も小さいものを返す（部品の点数は見ない）",
#     "それ以外は、重みを掛けた部品の点数を行動ごとに足し、合計が最大の行動の中で tie_key が最も小さいものを返す"
#   ],
#   "引数": {
#     "components": "部品の名前から部品への辞書",
#     "weights": "部品の名前から重みへの辞書（部品の辞書に無い名前が無いこと）",
#     "view": "1家の視点の状態ビュー"
#   },
#   "戻り値": { "action": "合法な行動の辞書（view.legal の要素をそのまま返す）" },
#   "エラー": { "ValueError": "未知の部品名がある、または合法な行動が無い場合" },
#   "補足": ["重みに無い部品は使わない", "同点の決め方は tie_key に従う"]
# }
def combine(
    components: dict[str, Component], weights: dict[str, float], view: StateView
) -> dict:
    for name in weights:
        if name not in components:
            raise ValueError(f"未知の部品名です: {name}")
    legal = list(view.legal)
    if not legal:
        raise ValueError("合法な行動がありません")
    # 和了は部品の点数に関係なく最優先にする
    wins = [action for action in legal if action["type"] in ("tsumo", "ron")]
    if wins:
        return min(wins, key=tie_key)
    # 重み付きの合計を、行動の識別子ごとに求める
    totals: dict[str, float] = {action_key(action): 0.0 for action in legal}
    for name, weight in weights.items():
        part_scores = components[name].scores(view)
        for key in totals:
            totals[key] += weight * part_scores.get(key, 0.0)
    # 合計が最大の行動の中から、tie_key が最も小さいものを返す
    best_total = max(totals.values())
    best_actions = [
        action for action in legal if totals[action_key(action)] == best_total
    ]
    return min(best_actions, key=tie_key)


# JSON-like comment
# {
#   "責務": { "make_policy": "重みの辞書から、状態ビューを受け取って行動を返す方針の関数を作る" },
#   "処理": [
#     "重みの辞書の部品名が、既定の部品の登録（COMPONENTS）に無ければ ValueError にする",
#     "既定の部品と重みを使い、combine で行動を選ぶ関数を返す"
#   ],
#   "引数": { "weights": "部品の名前から重みへの辞書" },
#   "戻り値": { "policy": "状態ビューを受け取り、合法な行動の辞書を返す関数" },
#   "エラー": { "ValueError": "COMPONENTS に無い部品名がある場合" },
#   "補足": ["作った方針は ai_api の差し込み口に渡せる形（状態ビューを受けて行動を返す関数）"]
# }
def make_policy(weights: dict[str, float]) -> Callable[[StateView], dict]:
    for name in weights:
        if name not in COMPONENTS:
            raise ValueError(f"未知の部品名です: {name}")

    def policy(view: StateView) -> dict:
        return combine(COMPONENTS, weights, view)

    return policy
