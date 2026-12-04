"""打牌の方針（検証用の単純な規則）。参照経路と対戦経路の両方がこれを使う。

AIの打牌判断は後の段階で置き換える。この方針は、両経路の結果が一致することを確かめるために使う。
"""

from mahjong.agari import is_agari
from mahjong.tiles import KIND_COUNT


# JSON-like comment
# {
#   "責務": { "tenpai_waits": "13枚の手牌で、あと1枚でよい和了形になる牌の種類を列挙する（聴牌の判定）" },
#   "処理": ["各種類について、枚数が4枚未満なら1枚加える", "和了形（4面子1雀頭または七対子）になるかを調べる"],
#   "引数": { "counts": "手牌の牌の種類ごとの枚数（長さ34、合計13枚）" },
#   "戻り値": { "waits": "待ちの牌の種類の列（昇順）" },
#   "補足": ["立直は役になるため、和了形なら役がある。そのため役の有無は調べない"]
# }
def tenpai_waits(counts: list[int] | tuple[int, ...]) -> list[int]:
    waits = []
    work = list(counts)
    for kind in _candidate_kinds(counts):
        if work[kind] >= 4:
            continue
        work[kind] += 1
        if is_agari(work):
            waits.append(kind)
        work[kind] -= 1
    return waits


# JSON-like comment
# {
#   "責務": { "_candidate_kinds": "待ちになりうる牌の種類を列挙する（手牌の牌と、同じ色で前後2つ以内の牌）" },
#   "処理": ["手牌にある種類を入れる", "数牌なら同じ色で前後2つ以内の種類を入れる"],
#   "引数": { "counts": "手牌の牌の種類ごとの枚数（長さ34）" },
#   "戻り値": { "kinds": "待ちになりうる種類の昇順の列" },
#   "補足": ["和了形の待ちは、手牌の牌から前後2つ以内にあるため、この範囲で十分である"]
# }
def _candidate_kinds(counts) -> list[int]:
    kinds = set()
    for kind in range(KIND_COUNT):
        if not counts[kind]:
            continue
        kinds.add(kind)
        if kind < 27:
            suit_start = kind // 9 * 9
            for near in range(max(suit_start, kind - 2), min(suit_start + 8, kind + 2) + 1):
                kinds.add(near)
    return sorted(kinds)


# JSON-like comment
# {
#   "責務": { "choose_discard": "ツモ後の14枚から捨てる牌と、立直をするかを決める" },
#   "処理": [
#     "すでに立直していれば、ツモ牌を捨てる（ツモ切り）",
#     "手牌の種類を小さい順に、捨てたあとに聴牌になるものを探す",
#     "見つかればその牌を捨てて立直をする",
#     "見つからなければ、手牌で最も小さい種類を捨てる"
#   ],
#   "引数": {
#     "counts": "ツモ後の手牌の牌の種類ごとの枚数（長さ34、合計14枚）",
#     "drawn": "今ツモった牌の種類",
#     "riichi_declared": "すでに立直をしていれば真"
#   },
#   "戻り値": { "kind": "捨てる牌の種類", "declare_riichi": "この打牌で立直をするなら真" },
#   "補足": ["立直の点棒（1000点）は、点数の移動を扱う段階で差し引く"]
# }
def choose_discard(counts: list[int] | tuple[int, ...], drawn: int, riichi_declared: bool) -> tuple[int, bool]:
    if riichi_declared:
        return drawn, False
    kinds = [kind for kind in range(KIND_COUNT) if counts[kind]]
    for kind in kinds:
        after = list(counts)
        after[kind] -= 1
        if tenpai_waits(after):
            return kind, True
    return kinds[0], False
