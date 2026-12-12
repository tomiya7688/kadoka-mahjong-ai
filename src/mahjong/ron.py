"""ロン和了（他家の捨て牌での和了）と、フリテンの判定。

参照経路と対戦経路の両方がこの関数を使い、同じ判定をする。副露を含む手にも対応する。
"""

from mahjong.dora import count_dora
from mahjong.hand import full_counts, waits, win_form, win_score
from mahjong.scoring import Score, ron_context

# 家の数（捨て牌の後に和了を調べる他家の数は、この数から1を引いた数）
SEAT_COUNT = 4
# 副露がない家の状態（既定値）
NO_MELDS = ((),) * SEAT_COUNT


# JSON-like comment
# {
#   "責務": { "is_furiten": "待ち牌のいずれかを、自分が捨てていたかを判定する（フリテン）" },
#   "処理": ["手牌の待ち牌を求める（副露があれば副露を含めて）", "待ち牌のいずれかが自分の捨て牌にあれば真"],
#   "引数": {
#     "counts13": "門前の牌の枚数（和了牌を除く）",
#     "discards": "その家の捨て牌の種類の列",
#     "melds": "その家の副露の列"
#   },
#   "戻り値": { "furiten": "フリテンなら真" }
# }
def is_furiten(counts13, discards, melds=()) -> bool:
    wait_kinds = waits(counts13, melds)
    return any(kind in wait_kinds for kind in discards)


# JSON-like comment
# {
#   "責務": { "ron_check": "捨て牌に対して、ロンできる家と、フリテンで見逃した家を列挙する" },
#   "処理": [
#     "捨てた家の次の家から3家を順に調べる",
#     "捨て牌を加えて和了形になり、役があるかを見る（役がなければ和了にならない）",
#     "フリテン（自分の捨て牌、同巡の見逃し、立直中の見逃し）なら、ロンせず見逃しとして記録する",
#     "それ以外はロンできる家とする"
#   ],
#   "引数": {
#     "hands": "家ごとの門前の枚数（長さ34を4つ。捨て牌は含まない）",
#     "discards": "家ごとの捨て牌の種類の列",
#     "riichi": "家ごとの立直の状態",
#     "passed": "家ごとの見逃しの状態（真ならフリテン）",
#     "wall": "牌山（136枚）",
#     "discarder": "捨てた家の座席",
#     "kind": "捨てた牌の種類",
#     "melds": "家ごとの副露の列",
#     "dealer": "親の座席（役と点数の判定に使う。既定は 0）",
#     "round_wind": "場風（0 は東、1 は南。役と点数の判定に使う。既定は 0）"
#   },
#   "戻り値": {
#     "seats": "ロンできる座席の列（捨てた家の次から順）",
#     "blocked": "フリテンで見逃した座席の列"
#   },
#   "補足": ["見逃しの記録は、呼び出し元が状態に反映する（同巡は自分の打牌で解除、立直中は局の終わりまで）"]
# }
def ron_check(hands, discards, riichi, passed, wall, discarder: int, kind: int, melds=NO_MELDS, kans: int = 0,
              red_counts=(0, 0, 0, 0), win_red: bool = False, open_tanyao: bool = True,
              ippatsu=None, double_riichi=None, dealer: int = 0, round_wind: int = 0):
    # 親と場風を渡し、ロンできるかの判定を、点数の計算と同じ条件で行う（役が無いロンを合法にしない）
    seats: list[int] = []
    blocked: list[int] = []
    for step in range(1, SEAT_COUNT):
        seat = (discarder + step) % SEAT_COUNT
        hand = hands[seat]
        seat_melds = melds[seat]
        # 和了形でなければ、フリテンや点数を調べるまでもない（順序は速さのため）
        counts = list(hand)
        counts[kind] += 1
        if not win_form(counts, seat_melds):
            continue
        if ron_points(hand, seat, kind, wall, riichi[seat], seat_melds, kans, red_counts[seat], win_red,
                      open_tanyao=open_tanyao, ippatsu=bool(ippatsu and ippatsu[seat]),
                      double_riichi=bool(double_riichi and double_riichi[seat]),
                      dealer=dealer, round_wind=round_wind) is None:
            continue
        if passed[seat] or is_furiten(hand, discards[seat], seat_melds):
            blocked.append(seat)
            continue
        seats.append(seat)
    return seats, blocked


# JSON-like comment
# {
#   "責務": { "ron_candidates": "見逃しの状態を持たない簡易な形で、ロンできる他家の座席を列挙する" },
#   "引数": {
#     "hands": "家ごとの門前の枚数（長さ34を4つ）",
#     "discards": "家ごとの捨て牌の種類の列",
#     "riichi": "家ごとの立直の状態",
#     "wall": "牌山（136枚）",
#     "discarder": "捨てた家の座席",
#     "kind": "捨てた牌の種類"
#   },
#   "戻り値": { "seats": "ロンできる座席の列（捨てた家の次から順）" },
#   "補足": ["対局の進行では ron_check を使う"]
# }
def ron_candidates(hands, discards, riichi, wall, discarder: int, kind: int) -> list[int]:
    passed = [False] * SEAT_COUNT
    return ron_check(hands, discards, riichi, passed, wall, discarder, kind)[0]


# JSON-like comment
# {
#   "責務": { "ron_points": "門前の牌（和了牌を除く）に捨て牌を加えてロンしたときの点数を求める" },
#   "引数": {
#     "counts13": "門前の牌の枚数（和了牌を除く）",
#     "seat": "和了する家の座席",
#     "kind": "和了牌（捨てられた牌）の種類",
#     "wall": "牌山（136枚）",
#     "riichi": "和了する家が立直をしていれば真",
#     "melds": "和了する家の副露の列",
#     "open_tanyao": "喰いタンを役として認めるか（既定は認める）"
#   },
#   "戻り値": { "score": "点数の結果。役がなければ None" }
# }
def ron_points(counts13, seat: int, kind: int, wall, riichi: bool, melds=(), kans: int = 0,
               reds: int = 0, win_red: bool = False, open_tanyao: bool = True,
               ippatsu: bool = False, double_riichi: bool = False,
               dealer: int = 0, round_wind: int = 0) -> Score | None:
    counts = list(counts13)
    counts[kind] += 1
    dora = count_dora(full_counts(counts, melds), wall, riichi, kans) + reds + (1 if win_red else 0)
    return win_score(counts, melds, kind, ron_context(
        seat, riichi=riichi, dora=dora, open_tanyao=open_tanyao, ippatsu=ippatsu, double_riichi=double_riichi,
        dealer=dealer, round_wind=round_wind))
