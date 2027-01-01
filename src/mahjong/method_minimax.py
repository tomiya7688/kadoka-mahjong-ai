"""1手先読みの期待値を評価する部品（ミニマックスの最小の形）。

設計: docs/features/ai-method-search.md（最初の対象の決定）
自分の打牌を1手だけ先に読み、打牌後の向聴数と、見えている情報から作る危険度で点数を付ける。
入力は自分の視点（StateView）だけで、相手の手牌は使わない。相手の危険度は、相手の捨て牌と立直だけから作る。
部品は components.py の Component と同じ形（name と scores）を満たす。未登録（COMPONENTS には入れない）。
"""

from mahjong.components import UNKNOWN_SHANTEN, WIN_SCORE, action_key
from mahjong.reference import SEAT_COUNT
from mahjong.state_view import StateView

# 打牌後の向聴数1つあたりの点数の差（向聴数が小さいほど高く評価する）
SHANTEN_COST = 10.0
# 打牌後の受け入れ枚数1枚あたりの点数（同じ向聴数なら受け入れが多い打牌を選ぶ）
UKEIRE_GAIN = 0.1
# 立直中の相手に対して、その牌を捨てていない場合の危険度（立直の相手には大きく見る）
RIICHI_DANGER = 2.0
# 立直していない相手に対して、その牌を捨てていない場合の危険度（小さく見る）
OPEN_DANGER = 0.5
# 危険度1あたりの点数の差（危険な牌ほど捨てにくい）
DANGER_COST = 5.0


# JSON-like comment
# {
#   "責務": { "danger_of_discard": "見えている情報から、牌の種類を打つことの危険度を求める" },
#   "処理": [
#     "自分以外の各家について、その家がその牌の種類を捨てていれば 0 とする（そのまま通る牌）",
#     "捨てていない家は、立直中なら RIICHI_DANGER、そうでなければ OPEN_DANGER を加える",
#     "危険度の合計を返す"
#   ],
#   "引数": {
#     "view": "1家の視点の状態ビュー（自分の座席、各家の捨て牌と立直の状態を使う）",
#     "kind": "危険度を求める牌の種類（0〜33）"
#   },
#   "戻り値": { "danger": "危険度の合計（0以上。大きいほど危ない）" },
#   "補足": ["相手の手牌は使わない。捨て牌と立直の状態だけから求める"]
# }
def danger_of_discard(view: StateView, kind: int) -> float:
    danger = 0.0
    for seat in range(SEAT_COUNT):
        # 自分の座席は危険度に含めない
        if seat == view.seat:
            continue
        # その家が同じ牌を捨てていれば、その家に対しては通る（現物）
        if kind in view.discards[seat]:
            continue
        danger += RIICHI_DANGER if view.riichi[seat] else OPEN_DANGER
    return danger


# JSON-like comment
# {
#   "責務": { "MinimaxComponent": "1手先読みの期待値の部品。打牌は打牌後の向聴数と受け入れと危険度から、和了は大きな定数、見送りは 0 の点数を付ける" },
#   "フィールド": { "name": "部品の名前（minimax）" },
#   "処理": [
#     "打牌は、打牌後の向聴数の負の値に SHANTEN_COST を掛けたものを基にし、打牌後の受け入れ枚数が計算済み（discard_ukeire が None でなく、その打牌の値がある）なら UKEIRE_GAIN を掛けたものを足し、危険度に DANGER_COST を掛けたものを引く",
#     "受け入れが未計算（None、またはその打牌の値が無い）なら受け入れの項を加えず、0 として評価しない",
#     "ツモ和了とロン和了は、大きな定数を点数にする",
#     "見送りと、その他の型は 0 を点数にする"
#   ],
#   "補足": [
#     "相手の手牌は使わない（StateView の自分の情報と、相手の捨て牌と立直の状態だけを使う）",
#     "深さは 1 手。深さを増やすのは後の作業で行う"
#   ]
# }
class MinimaxComponent:
    name = "minimax"

    # JSON-like comment
    # {
    #   "責務": { "scores": "合法な行動ごとに、1手先読みの期待値に基づく点数を求める" },
    #   "処理": [
    #     "打牌は、打牌後の向聴数（無ければ UNKNOWN_SHANTEN）と受け入れ（未計算なら項を省く）、危険度から点数を求める",
    #     "和了（tsumo、ron）は WIN_SCORE を点数にする",
    #     "それ以外（pass など）は 0 を点数にする"
    #   ],
    #   "引数": { "view": "1家の視点の状態ビュー" },
    #   "戻り値": { "scores": "行動の識別子から有限の点数への辞書" }
    # }
    def scores(self, view: StateView) -> dict[str, float]:
        result: dict[str, float] = {}
        for action in view.legal:
            key = action_key(action)
            if action["type"] == "discard":
                kind = action["kind"]
                shanten_after = view.discard_shanten.get(kind, UNKNOWN_SHANTEN)
                # 1手先の期待値: 向聴数が小さく、受け入れが多く、危険が少ないほど高い
                value = -SHANTEN_COST * float(shanten_after) - DANGER_COST * danger_of_discard(view, kind)
                # 受け入れが未計算（None）、またはその打牌の値が無いときは受け入れの項を加えない（0 として評価しない）
                ukeire_map = view.discard_ukeire
                if ukeire_map is not None and kind in ukeire_map:
                    value += UKEIRE_GAIN * float(ukeire_map[kind])
                result[key] = value
            elif action["type"] in ("tsumo", "ron"):
                result[key] = WIN_SCORE
            else:
                result[key] = 0.0
        return result
