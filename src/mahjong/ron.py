"""ロン和了（他家の捨て牌での和了）と、フリテンの判定。

参照経路と対戦経路の両方がこの関数を使い、同じ判定をする。
"""

from mahjong.agari import is_agari
from mahjong.dora import count_dora
from mahjong.policy import tenpai_waits
from mahjong.scoring import Score, ron_context, score_hand

# 家の数（捨て牌の後に和了を調べる他家の数は、この数から1を引いた数）
SEAT_COUNT = 4


# JSON-like comment
# {
#   "責務": { "is_furiten": "自分の待ち牌を、自分が捨てていたかを判定する（フリテン）" },
#   "処理": ["13枚の手牌の待ち牌を求める", "待ち牌のいずれかが自分の捨て牌にあれば真"],
#   "引数": {
#     "counts13": "13枚の手牌の牌の種類ごとの枚数（長さ34）",
#     "discards": "その家の捨て牌の種類の列"
#   },
#   "戻り値": { "furiten": "フリテンなら真" },
#   "補足": ["同じ巡と立直中のフリテンは、見逃しの状態（ron_check の passed）で扱う"]
# }
def is_furiten(counts13, discards) -> bool:
    waits = tenpai_waits(counts13)
    return any(kind in waits for kind in discards)


# JSON-like comment
# {
#   "責務": { "ron_check": "捨て牌に対して、ロンできる家と、フリテンで見逃した家を列挙する" },
#   "処理": [
#     "捨てた家の次の家から3家を順に調べる",
#     "捨て牌を加えたら和了形で、役がなければ和了にならないので対象外とする",
#     "フリテン（自分の捨て牌、同巡の見逃し、立直中の見逃し）なら、ロンせず見逃しとして記録する",
#     "それ以外はロンできる家とする"
#   ],
#   "引数": {
#     "hands": "家ごとの手牌の枚数（長さ34の列を4つ。捨て牌は含まない）",
#     "discards": "家ごとの捨て牌の種類の列",
#     "riichi": "家ごとの立直の状態",
#     "passed": "家ごとの見逃しの状態（真ならフリテン）",
#     "wall": "牌山（136枚）",
#     "discarder": "捨てた家の座席",
#     "kind": "捨てた牌の種類"
#   },
#   "戻り値": {
#     "seats": "ロンできる座席の列（捨てた家の次から順）",
#     "blocked": "フリテンで見逃した座席の列（和了できる形だったが、ロンできなかった家）"
#   },
#   "補足": ["見逃しの記録は、呼び出し元が状態に反映する（同巡は自分の打牌で解除、立直中は局の終わりまで）"]
# }
def ron_check(hands, discards, riichi, passed, wall, discarder: int, kind: int):
    seats: list[int] = []
    blocked: list[int] = []
    for step in range(1, SEAT_COUNT):
        seat = (discarder + step) % SEAT_COUNT
        hand = hands[seat]
        # 和了形でなければ、フリテンや点数を調べるまでもない（順序は速さのため）
        counts = list(hand)
        counts[kind] += 1
        if not is_agari(counts):
            continue
        if ron_points(hand, seat, kind, wall, riichi[seat]) is None:
            continue
        if passed[seat] or is_furiten(hand, discards[seat]):
            blocked.append(seat)
            continue
        seats.append(seat)
    return seats, blocked


# JSON-like comment
# {
#   "責務": { "ron_candidates": "捨て牌に対してロンできる他家の座席を、捨てた家の次から順に列挙する" },
#   "引数": {
#     "hands": "家ごとの手牌の枚数（長さ34の列を4つ。捨て牌は含まない）",
#     "discards": "家ごとの捨て牌の種類の列",
#     "riichi": "家ごとの立直の状態",
#     "wall": "牌山（136枚）",
#     "discarder": "捨てた家の座席",
#     "kind": "捨てた牌の種類"
#   },
#   "戻り値": { "seats": "ロンできる座席の列（捨てた家の次から順）" },
#   "補足": ["見逃しの状態を持たない簡易な形。対局の進行では ron_check を使う"]
# }
def ron_candidates(hands, discards, riichi, wall, discarder: int, kind: int) -> list[int]:
    passed = [False] * SEAT_COUNT
    return ron_check(hands, discards, riichi, passed, wall, discarder, kind)[0]


# JSON-like comment
# {
#   "責務": { "ron_points": "13枚の手牌に捨て牌を加えてロンしたときの点数を求める" },
#   "引数": {
#     "counts13": "13枚の手牌の牌の種類ごとの枚数（長さ34）",
#     "seat": "和了する家の座席",
#     "kind": "和了牌（捨てられた牌）の種類",
#     "wall": "牌山（136枚）",
#     "riichi": "和了する家が立直をしていれば真"
#   },
#   "戻り値": { "score": "点数の結果。役がなければ None" }
# }
def ron_points(counts13, seat: int, kind: int, wall, riichi: bool) -> Score | None:
    counts = list(counts13)
    counts[kind] += 1
    dora = count_dora(counts, wall, riichi)
    return score_hand(counts, kind, ron_context(seat, riichi=riichi, dora=dora))
