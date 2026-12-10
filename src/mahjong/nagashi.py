"""流し満貫の判定と、その支払い。

規則（[採用ルール](../../docs/features/rules.md) の「流し満貫」）:
- 満貫で固定し、他の役と複合しない。
- 流局のとき、捨て牌が全て么九牌（老頭牌と字牌）で、1枚も鳴かれていない家が和了したものとする。
- 支払いは満貫の自摸と同じ額にする（親は子から4000点ずつ、子は親から4000点と子から2000点ずつ）。
- 流し満貫の支払いの後に、流局の聴牌料も精算する（この組み合わせは設計の決定。要確認）。
"""

from __future__ import annotations

SEAT_COUNT = 4

# 満貫の自摸の支払い（親が子から、子が子から）
MANGAN_DEALER_PAYS = 4000
MANGAN_CHILD_PAYS = 2000
# 流し満貫の対象になる、么九牌（老頭牌と字牌）の判定に使う数字（萬子・筒子・索子の1と9、字牌は28以上）
TERMINAL_NUMBERS = frozenset({0, 8})
HONOR_START = 27


# JSON-like comment
# {
#   "責務": { "is_terminal_or_honor": "牌の種類が么九牌（老頭牌か字牌）かを判定する" },
#   "引数": { "kind": "牌の種類（0〜33）" },
#   "戻り値": { "ok": "么九牌なら真" }
# }
def is_terminal_or_honor(kind: int) -> bool:
    return kind >= HONOR_START or kind % 9 in TERMINAL_NUMBERS


# JSON-like comment
# {
#   "責務": { "nagashi_seats": "流局のとき、流し満貫になる家の座席の列を求める" },
#   "処理": [
#     "家ごとに、捨て牌が1枚以上あり、全て么九牌で、1枚も鳴かれていない家を選ぶ",
#     "flags は、捨て牌がずっと么九牌で、1枚も鳴かれていない家を真とする（局の状態で持つ）"
#   ],
#   "引数": {
#     "discards": "家ごとの捨て牌の種類の列",
#     "flags": "家ごとに、流し満貫の条件を満たしているか（么九牌だけの捨て牌で、鳴かれていない）"
#   },
#   "戻り値": { "seats": "流し満貫の座席の列（昇順）" }
# }
def nagashi_seats(discards, flags) -> tuple[int, ...]:
    return tuple(
        seat for seat in range(SEAT_COUNT)
        if flags[seat] and discards[seat]
    )


# JSON-like comment
# {
#   "責務": { "nagashi_payments": "流し満貫の家ごとの、他家からの支払いを、家の番号と金額の組の列で求める" },
#   "処理": [
#     "流し満貫の家が親なら、他の3家から4000点ずつ",
#     "流し満貫の家が子なら、親から4000点と、他の子から2000点ずつ"
#   ],
#   "引数": { "seat": "流し満貫の家の座席（0が親）" },
#   "戻り値": { "payments": "(支払う家, 金額) の列" }
# }
def nagashi_payments(seat: int, dealer: int = 0) -> tuple[tuple[int, int], ...]:
    payments = []
    for payer in range(SEAT_COUNT):
        if payer == seat:
            continue
        if seat == dealer:
            amount = MANGAN_DEALER_PAYS
        elif payer == dealer:
            amount = MANGAN_DEALER_PAYS
        else:
            amount = MANGAN_CHILD_PAYS
        payments.append((payer, amount))
    return tuple(payments)
