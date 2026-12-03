"""和了形（4面子1雀頭、または七対子）の判定。

手牌は、牌の種類ごとの枚数を並べた長さ34の列（counts）で受け取る。副露は含めない（副露の対応は後の段階で行う）。
"""

from functools import lru_cache

from mahjong.tiles import KIND_COUNT

# 和了に必要な牌の枚数（ツモ後の14枚）
AGARI_TILE_COUNT = 14


# JSON-like comment
# {
#   "責務": { "is_agari": "14枚の手牌が和了形（4面子1雀頭または七対子）かを判定する" },
#   "処理": ["枚数の合計が14枚か確かめる", "七対子の形か確かめる", "雀頭を1組ずつ取り除き、残りが面子だけで作れるか確かめる"],
#   "引数": { "counts": "牌の種類ごとの枚数（長さ34）" },
#   "戻り値": { "agari": "和了形なら真" },
#   "副作用": { "counts": "変更しない" },
#   "補足": ["副露（鳴き）は含まない", "同じ牌4枚は七対子の2組として数えない（採用ルール）"]
# }
def is_agari(counts: list[int] | tuple[int, ...]) -> bool:
    # 枚数の合計が14枚でなければ和了形にならない
    if len(counts) != KIND_COUNT or sum(counts) != AGARI_TILE_COUNT:
        return False
    # 七対子の形なら和了
    if _is_chiitoi(counts):
        return True
    # 雀頭の候補を1つずつ試し、残りが面子だけで作れるかを調べる
    work = list(counts)
    for kind in range(KIND_COUNT):
        if work[kind] >= 2:
            work[kind] -= 2
            ok = _melds_only(tuple(work))
            work[kind] += 2
            if ok:
                return True
    return False


# JSON-like comment
# {
#   "責務": { "_is_chiitoi": "七対子の形（異なる7種の対子）かを判定する" },
#   "引数": { "counts": "牌の種類ごとの枚数（長さ34）" },
#   "戻り値": { "chiitoi": "七対子の形なら真" }
# }
def _is_chiitoi(counts: list[int] | tuple[int, ...]) -> bool:
    # 2枚ちょうどの種類が7種あり、他の種類がないときだけ七対子
    pairs = sum(1 for count in counts if count == 2)
    others = sum(1 for count in counts if count not in (0, 2))
    return pairs == 7 and others == 0


# JSON-like comment
# {
#   "責務": { "_melds_only": "残りの枚数が面子（刻子・順子）だけで作れるかを判定する" },
#   "処理": ["残りが空なら真", "最初の種類を刻子として取り除けるか試す", "数牌なら順子として取り除けるか試す"],
#   "引数": { "key": "牌の種類ごとの枚数（長さ34のタプル）" },
#   "戻り値": { "ok": "面子だけで作れるなら真" },
#   "補足": ["結果はタプルをキーにして記憶する。同じ形を何度も調べないため"]
# }
@lru_cache(maxsize=None)
def _melds_only(key: tuple[int, ...]) -> bool:
    # 残りの牌の最初の種類を探す。なければ面子は作れている
    first = next((kind for kind, count in enumerate(key) if count), None)
    if first is None:
        return True
    # 刻子（同じ牌3枚）として取り除けるか試す
    if key[first] >= 3:
        work = list(key)
        work[first] -= 3
        if _melds_only(tuple(work)):
            return True
    # 順子（同じ色の連続した3種）として取り除けるか試す。字牌と、数字の7・8・9では作れない
    if first < 27 and first % 9 <= 6 and key[first + 1] and key[first + 2]:
        work = list(key)
        work[first] -= 1
        work[first + 1] -= 1
        work[first + 2] -= 1
        if _melds_only(tuple(work)):
            return True
    return False
