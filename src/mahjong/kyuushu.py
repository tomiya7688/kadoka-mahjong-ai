"""九種九牌の宣言の判定。

規則:
- 手番の家が、自分の第一ツモの直後（まだ打牌していない、局の最初の手番）に、手牌の么九牌の種類が9種類以上あるとき、宣言して流局にできる。
- 第一ツモの条件: その家の捨て牌がまだ0枚、局の鳴き・槓が0、どの家も副露していない、局の全捨て牌が SEAT_COUNT 未満。

参照経路（mahjong.reference）と対戦経路（mahjong.fast）と合法手（mahjong.interface）が、同じ判定を使う。
"""

from __future__ import annotations

from mahjong.nagashi import is_terminal_or_honor

# 家の数（局の全捨て牌が家の数未満なら、自分の手番は最初の周回にある）
SEAT_COUNT = 4
# 九種九牌の宣言に必要な、么九牌の種類の数
KYUUSHU_MIN_KINDS = 9


# JSON-like comment
# {
#   "責務": { "can_declare_kyuushu": "手番の家が、自分の第一ツモの直後に九種九牌を宣言できるかを判定する" },
#   "処理": [
#     "その家の捨て牌が1枚でもあれば宣言できない",
#     "局の鳴き・槓が1つでもあれば宣言できない",
#     "どの家でも副露していれば宣言できない",
#     "局の全捨て牌が家の数以上なら宣言できない（最初の周回ではない）",
#     "手牌の么九牌の種類が9種類未満なら宣言できない"
#   ],
#   "引数": {
#     "counts": "手番の家の手牌の枚数（長さ34、第一ツモを含む）",
#     "discards": "家ごとの捨て牌（捨てた順）",
#     "seat": "手番の家の座席",
#     "calls": "局の始めから今までの鳴きと加槓・暗槓の数",
#     "melds": "家ごとの副露の列"
#   },
#   "戻り値": { "ok": "宣言できるなら真" },
#   "補足": ["判定は手牌と局の履歴だけを見る。流局の処理は呼び出し側で行う"]
# }
def can_declare_kyuushu(counts, discards, seat: int, calls: int, melds) -> bool:
    # 第一ツモの条件（捨て牌がない、鳴きと槓がない、副露がない、最初の周回）
    if discards[seat] or calls != 0 or any(melds):
        return False
    if sum(len(seat_discards) for seat_discards in discards) >= SEAT_COUNT:
        return False
    # 手牌の么九牌（萬子・筒子・索子の1と9、字牌）の種類を数える
    kinds = sum(1 for kind in range(len(counts)) if counts[kind] > 0 and is_terminal_or_honor(kind))
    return kinds >= KYUUSHU_MIN_KINDS
