"""手牌全体（門前の牌と副露）の、和了形・点数・待ち・副露の判定。

参照経路と対戦経路の両方がこの関数を使い、同じ規則で動く。
副露は (種類, 番号) の組で表す。ポンは刻子の種類、チーは順子の最小の種類。
"""

from mahjong.agari import is_agari
from mahjong.open_hand import (
    MELD_CHI,
    MELD_PON,
    is_open_agari,
    open_waits,
    score_open_hand,
)
from mahjong.policy import tenpai_waits
from mahjong.scoring import score_hand
from mahjong.tiles import KIND_COUNT

# 副露の数の上限（カンは未実装のため、4面子のうち副露は最大4つ）
MAX_MELDS = 4


# JSON-like comment
# {
#   "責務": { "meld_tile_kinds": "副露に含まれる牌の種類を、牌ごとに並べる" },
#   "引数": { "melds": "副露の列" },
#   "戻り値": { "kinds": "副露の牌の種類の列（重複あり）" }
# }
def meld_tile_kinds(melds) -> list[int]:
    kinds: list[int] = []
    for kind_type, kind in melds:
        if kind_type == MELD_PON:
            kinds.extend([kind, kind, kind])
        else:
            kinds.extend([kind, kind + 1, kind + 2])
    return kinds


# JSON-like comment
# {
#   "責務": { "full_counts": "門前の牌と副露の牌を合わせた、枚数の列を作る（ドラの数え方に使う）" },
#   "引数": { "concealed": "門前の牌の枚数（長さ34）", "melds": "副露の列" },
#   "戻り値": { "counts": "全体の枚数（長さ34）" }
# }
def full_counts(concealed, melds) -> list[int]:
    counts = list(concealed)
    for kind in meld_tile_kinds(melds):
        counts[kind] += 1
    return counts


# JSON-like comment
# {
#   "責務": { "win_form": "門前の牌と副露の手が、和了形（役は問わない）になるかを判定する" },
#   "引数": { "concealed": "門前の牌の枚数（和了牌を含む）", "melds": "副露の列" },
#   "戻り値": { "agari": "和了形なら真" }
# }
def win_form(concealed, melds) -> bool:
    if not melds:
        return is_agari(concealed)
    return is_open_agari(concealed, melds)


# JSON-like comment
# {
#   "責務": { "win_score": "和了形の手の点数を、副露の有無に応じて計算する" },
#   "引数": {
#     "concealed": "門前の牌の枚数（和了牌を含む）",
#     "melds": "副露の列",
#     "win_kind": "和了牌の種類",
#     "ctx": "和了の状況（ドラを含む）"
#   },
#   "戻り値": { "score": "点数の結果。役がなければ None" }
# }
def win_score(concealed, melds, win_kind: int, ctx):
    if not melds:
        return score_hand(concealed, win_kind, ctx)
    return score_open_hand(concealed, melds, win_kind, ctx)


# JSON-like comment
# {
#   "責務": { "waits": "手牌の待ち牌の種類を、副露の有無に応じて列挙する" },
#   "引数": { "concealed": "門前の牌の枚数（13枚相当）", "melds": "副露の列" },
#   "戻り値": { "waits": "待ち牌の種類の列" }
# }
def waits(concealed, melds) -> list[int]:
    if not melds:
        return tenpai_waits(concealed)
    return open_waits(concealed, melds)


# JSON-like comment
# {
#   "責務": { "call_options": "捨て牌に対して、その家ができる副露（ポンとチー）を列挙する" },
#   "処理": [
#     "同じ種類が2枚以上あればポン",
#     "数牌で、捨て牌を含む順子の2枚が手にあればチー（順子の並びを守る）"
#   ],
#   "引数": { "concealed": "門前の牌の枚数（長さ34）", "kind": "捨て牌の種類" },
#   "戻り値": { "options": "(種類, 番号) の列" }
# }
def call_options(concealed, kind: int) -> list[tuple[str, int]]:
    options: list[tuple[str, int]] = []
    if concealed[kind] >= 2:
        options.append((MELD_PON, kind))
    if kind < 27:
        for start in (kind - 2, kind - 1, kind):
            # 順子は同じ色の中で並ぶ。最小は1〜7番
            if start < 0 or start // 9 != kind // 9 or start % 9 > 6:
                continue
            others = [k for k in (start, start + 1, start + 2) if k != kind]
            if all(concealed[k] > 0 for k in others):
                options.append((MELD_CHI, start))
    return options


# JSON-like comment
# {
#   "責務": { "apply_call": "副露を決めた家の手牌と副露を、鳴いた後の形に変える" },
#   "処理": ["ポンは、手牌から同じ牌2枚を除く", "チーは、捨て牌以外の2枚を除く", "副露の列に加える"],
#   "引数": {
#     "concealed": "鳴く家の門前の牌の枚数（長さ34）",
#     "melds": "鳴く家の副露の列",
#     "option": "(種類, 番号) の組",
#     "kind": "鳴く対象の捨て牌の種類"
#   },
#   "戻り値": { "concealed": "鳴いた後の門前の枚数", "melds": "鳴いた後の副露の列" }
# }
def apply_call(concealed, melds, option, kind: int):
    kind_type, value = option
    new = list(concealed)
    if kind_type == MELD_PON:
        new[kind] -= 2
    else:
        for k in (value, value + 1, value + 2):
            if k != kind:
                new[k] -= 1
    return new, tuple(melds) + ((kind_type, value),)


# JSON-like comment
# {
#   "責務": { "choose_call": "捨て牌に対して、どの家が何を鳴くかを決める" },
#   "処理": [
#     "捨てた家の次から順に、立直していない家の中でポンできる家があれば、その家のポン",
#     "ポンがなければ、捨てた家の次の家だけがチーできる（チーは次の家の特権）",
#     "副露が4つの家と立直中の家は鳴けない"
#   ],
#   "引数": {
#     "counts_all": "家ごとの門前の枚数（長さ34を4つ）",
#     "melds_all": "家ごとの副露の列",
#     "riichi_all": "家ごとの立直の状態",
#     "discarder": "捨てた家",
#     "kind": "捨て牌の種類"
#   },
#   "戻り値": { "call": "(座席, (種類, 番号)) の組。誰も鳴かなければ None" }
# }
def choose_call(counts_all, melds_all, riichi_all, discarder: int, kind: int):
    for step in (1, 2, 3):
        seat = (discarder + step) % 4
        if riichi_all[seat] or len(melds_all[seat]) >= MAX_MELDS:
            continue
        for option in call_options(counts_all[seat], kind):
            if option[0] == MELD_PON:
                return seat, option
    nxt = (discarder + 1) % 4
    if riichi_all[nxt] or len(melds_all[nxt]) >= MAX_MELDS:
        return None
    for option in call_options(counts_all[nxt], kind):
        if option[0] == MELD_CHI:
            return nxt, option
    return None


# JSON-like comment
# {
#   "責務": { "choose_open_discard": "副露した家が打牌する種類を決める（検証用の単純な規則）" },
#   "処理": ["手牌のうち最も小さい種類を捨てる"],
#   "引数": { "concealed": "門前の牌の枚数（長さ34）" },
#   "戻り値": { "kind": "捨てる牌の種類" }
# }
def choose_open_discard(concealed) -> int:
    return min(kind for kind in range(KIND_COUNT) if concealed[kind])
