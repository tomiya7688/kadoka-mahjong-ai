"""副露を含む和了の判定と点数（ポン・チー・カン）。

門前の役と符は scoring.py の規則に従い、副露による違い（門前限定の役が付かない、明刻と槓子の符、30符の下限）を加える。
副露の型: ポン "p"、チー "c"、明槓（大明槓・加槓）"k"、暗槓 "a"。
暗槓だけの手は門前として扱うべきだが、門前限定の役を付けない（未対応。設計書の未解決事項に記載）。
"""

from functools import lru_cache

from mahjong.scoring import (
    TERMINAL_OR_HONOR,
    Context,
    Score,
    _base_points,
    _colour_yaku,
    _has_ittsu,
    _has_sanshoku,
    _is_tanyao,
    _pair_fu,
    _payments,
    _round_up_10,
    _standard_kinds,
    _waits,
    _yakuhai,
    score_yakuman,
)
from mahjong.tiles import KIND_COUNT
from mahjong.yakuman import standard_units, units_total

# 副露の型
MELD_PON = "p"
MELD_CHI = "c"
MELD_KAN = "k"
MELD_ANKAN = "a"
# 手牌の基本の枚数（副露を含む手牌の枚数の合計。槓の4枚目は手牌の枚数に含めない）
HAND_TILE_COUNT = 14
# 副露の符の倍率（明刻の符を1とする。明槓は4倍、暗槓は8倍）
FU_MULTIPLIER = {MELD_PON: 1, MELD_KAN: 4, MELD_ANKAN: 8}


# JSON-like comment
# {
#   "責務": { "score_open_hand": "副露を含む和了形について、最も高い点数の解釈を選んで点数を計算する" },
#   "処理": [
#     "副露の種類と枚数を確かめる。立直は副露と併用できないので拒否する",
#     "門前部分（副露を除いた手牌）の、雀頭と面子の分解をすべて作る",
#     "和了牌の待ちの形ごとに、役満を調べる。役満があれば、通常の役より優先する",
#     "通常の役と符を計算し、役がないものは除く。翻が多く、同じなら符が多いものを選ぶ",
#     "基本点と支払いを計算する"
#   ],
#   "引数": {
#     "concealed": "副露を除いた手牌の枚数（長さ34。和了牌を含む）",
#     "melds": "副露の列。(型, 種類) の組。型は p、c、k、a",
#     "win_kind": "和了牌の種類の番号",
#     "ctx": "和了の状況（立直は偽であること）"
#   },
#   "戻り値": { "score": "点数の結果。役がなければ None" },
#   "エラー": { "ValueError": "枚数が合わない、副露の形が不正、立直との併用、和了牌が手牌にない" },
#   "補足": ["副露の役は、ツモ・立直・平和・一盃口を含まない", "四槓子は副露の数が4つのときに役満とする"]
# }
def score_open_hand(concealed, melds, win_kind: int, ctx: Context) -> Score | None:
    # 入力の形を確かめる
    if len(concealed) != KIND_COUNT:
        raise ValueError("枚数の列は34種でなければなりません")
    if ctx.riichi:
        raise ValueError("副露と立直は併用できません")
    if sum(concealed) != HAND_TILE_COUNT - 3 * len(melds):
        raise ValueError("副露を除いた枚数が合いません")
    if concealed[win_kind] == 0:
        raise ValueError("和了牌が手牌にありません")
    for kind_type, kind in melds:
        _check_meld(kind_type, kind)

    # 副露の種類ごとに分ける。チーとポン・明槓は開いた面子、暗槓は門前の刻子として数える
    open_triplets = [kind for kind_type, kind in melds if kind_type in (MELD_PON, MELD_KAN)]
    ankans = [kind for kind_type, kind in melds if kind_type == MELD_ANKAN]
    chied = [kind for kind_type, kind in melds if kind_type == MELD_CHI]
    fu_melds = [(kind, FU_MULTIPLIER[kind_type]) for kind_type, kind in melds if kind_type != MELD_CHI]
    kan_count = sum(1 for kind_type, _ in melds if kind_type in (MELD_KAN, MELD_ANKAN))
    any_open = any(kind_type in (MELD_PON, MELD_CHI, MELD_KAN) for kind_type, _ in melds)

    groups = 4 - len(melds)
    best: tuple[int, int, tuple[tuple[str, int], ...]] | None = None
    yakuman_best: list[tuple[str, int]] | None = None
    for pair, triplets, seqs in _open_decompositions(tuple(concealed), groups):
        for wait_name, wait_fu in _waits(pair, list(seqs), list(triplets), win_kind):
            # ロンで完成した刻子は明刻になる
            open_kind = win_kind if (not ctx.tsumo and win_kind in triplets and concealed[win_kind] == 3) else None
            all_triplets = list(triplets) + open_triplets + ankans
            all_seqs = list(seqs) + chied
            # 門前の刻子のうち、明刻でないもの（暗槓を含む）の数
            concealed_count = len(triplets) - (1 if open_kind is not None else 0) + len(ankans)

            # 役満（四槓子は4つの槓の副露で成立する）
            units = standard_units(pair, all_triplets, all_seqs, concealed_count, not any_open, wait_name == "tanki")
            if kan_count == 4:
                units = units + [("四槓子", 1)]
            if units and (yakuman_best is None or units_total(units) > units_total(yakuman_best)):
                yakuman_best = units

            triplet_fu = _triplet_fu(triplets, open_kind, fu_melds)
            yaku, fu = _open_yaku_and_fu(pair, all_triplets, all_seqs, (wait_name, wait_fu), triplet_fu, concealed_count, ctx)
            han_yaku = sum(h for _, h in yaku)
            if han_yaku == 0:
                continue
            han = han_yaku + ctx.dora
            if best is None or (han, fu) > (best[0], best[1]):
                best = (han, fu, tuple(yaku))

    # 役満があれば、通常の役より優先する
    if yakuman_best:
        return score_yakuman(yakuman_best, ctx)
    if best is None:
        return None

    han, fu, yaku = best
    base, limit = _base_points(han, fu)
    payments, total = _payments(base, ctx)
    return Score(han=han, fu=fu, yaku=yaku, base=base, limit=limit, payments=payments, total=total)


# JSON-like comment
# {
#   "責務": { "_check_meld": "副露の型と番号の組が正しいか確かめる" },
#   "引数": { "kind_type": "副露の型（p、c、k、a）", "kind": "副露の番号" },
#   "エラー": { "ValueError": "型が不正、チーの番号が数牌の並びとして成り立たない" }
# }
def _check_meld(kind_type: str, kind: int) -> None:
    if kind_type in (MELD_PON, MELD_KAN, MELD_ANKAN):
        if not 0 <= kind < KIND_COUNT:
            raise ValueError(f"副露の種類が不正です: {kind}")
        return
    if kind_type == MELD_CHI:
        # チーは数牌の並び（最小の種類が1〜7番）だけ
        if not (0 <= kind < 27 and kind % 9 <= 6):
            raise ValueError(f"チーの並びが不正です: {kind}")
        return
    raise ValueError(f"副露の型が不正です: {kind_type}")


# JSON-like comment
# {
#   "責務": { "_triplet_fu": "刻子と副露の符を合計する（明刻・暗刻・明槓・暗槓の違いを含む）" },
#   "処理": ["門前の刻子は、ロンで完成した明刻なら基本の符、それ以外は2倍", "副露の刻子・槓子は、型に応じた倍率で加える"],
#   "引数": {
#     "triplets": "門前部分の刻子の種類の列",
#     "open_kind": "ロンで完成して明刻になる刻子の種類（なければ None）",
#     "fu_melds": "副露の (種類, 倍率) の列"
#   },
#   "戻り値": { "fu": "刻子と副露の符の合計" }
# }
def _triplet_fu(triplets, open_kind, fu_melds) -> int:
    fu = 0
    for kind in triplets:
        base = 4 if kind in TERMINAL_OR_HONOR else 2
        fu += base if kind == open_kind else base * 2
    for kind, multiplier in fu_melds:
        base = 4 if kind in TERMINAL_OR_HONOR else 2
        fu += base * multiplier
    return fu


# JSON-like comment
# {
#   "責務": { "_open_decompositions": "門前部分の、雀頭1組と面子の分解をすべて列挙する" },
#   "引数": { "counts": "門前部分の枚数（長さ34のタプル）", "groups": "門前部分の面子の数" },
#   "戻り値": { "decompositions": "(雀頭, 刻子の列, 順子の列) の列" }
# }
@lru_cache(maxsize=None)
def _open_decompositions(counts: tuple[int, ...], groups: int):
    results = []
    for pair in range(KIND_COUNT):
        if counts[pair] < 2:
            continue
        rest = list(counts)
        rest[pair] -= 2
        for triplets, seqs in _groups(tuple(rest), groups):
            results.append((pair, triplets, seqs))
    return tuple(results)


# JSON-like comment
# {
#   "責務": { "_groups": "枚数の列を、指定した数の刻子と順子に分解する全ての組を列挙する" },
#   "処理": ["最初に残っている種類を選ぶ", "その種類から始まる刻子か順子として使い、残りを再帰で分解する"],
#   "引数": { "counts": "残りの枚数（長さ34のタプル）", "n": "残りに必要な面子の数" },
#   "戻り値": { "groups": "(刻子の列, 順子の列) の列" }
# }
@lru_cache(maxsize=None)
def _groups(counts: tuple[int, ...], n: int):
    if n == 0:
        return (((), ()),) if sum(counts) == 0 else ()
    kind = next((k for k, c in enumerate(counts) if c), None)
    if kind is None:
        return ()
    results = []
    rest = list(counts)
    # 刻子として使う
    if counts[kind] >= 3:
        rest[kind] -= 3
        for triplets, seqs in _groups(tuple(rest), n - 1):
            results.append(((kind,) + triplets, seqs))
        rest[kind] += 3
    # 順子として使う（数牌の並びの最小から）
    if kind < 27 and kind % 9 <= 6 and counts[kind + 1] > 0 and counts[kind + 2] > 0:
        rest[kind] -= 1
        rest[kind + 1] -= 1
        rest[kind + 2] -= 1
        for triplets, seqs in _groups(tuple(rest), n - 1):
            results.append((triplets, (kind,) + seqs))
    return tuple(results)


# JSON-like comment
# {
#   "責務": { "_open_yaku_and_fu": "副露を含む和了の1つの解釈について、役と符を計算する" },
#   "処理": [
#     "副露で成立する役（断么九、役牌、三色同順、一気通貫、対々和、三暗刻）を調べる",
#     "符を、待ち・雀頭・刻子と副露・ツモ加符から計算し、30符を下限とする"
#   ],
#   "引数": {
#     "pair": "雀頭の種類",
#     "all_triplets": "刻子の種類の列（門前の刻子と副露の刻子・槓子を含む）",
#     "all_seqs": "順子の始まりの種類の列（門前とチーを含む）",
#     "wait": "待ちの名前と符の組",
#     "triplet_fu": "刻子と副露の符の合計",
#     "concealed_count": "門前の刻子の数（明刻を除き、暗槓を含む）",
#     "ctx": "和了の状況"
#   },
#   "戻り値": { "yaku": "役の名前と翻数の組の列", "fu": "符" }
# }
def _open_yaku_and_fu(pair, all_triplets, all_seqs, wait, triplet_fu, concealed_count, ctx):
    wait_name, wait_fu = wait

    # 副露で成立する役（門前限定の役は付かない）
    yaku: list[tuple[str, int]] = []
    # 喰いタンを認めない設定なら、副露のある断么九は役にしない
    if ctx.open_tanyao and _is_tanyao(pair, all_triplets, all_seqs):
        yaku.append(("断么九", 1))
    yaku.extend(_yakuhai(all_triplets, ctx))
    if _has_sanshoku(all_seqs):
        yaku.append(("三色同順", 1))
    if _has_ittsu(all_seqs):
        yaku.append(("一気通貫", 1))
    if not all_seqs:
        yaku.append(("対々和", 2))
    yaku.extend(_colour_yaku(_standard_kinds(pair, all_triplets, []) | _seq_kinds(all_seqs), open_hand=True))
    if concealed_count >= 3:
        yaku.append(("三暗刻", 2))

    # 符: 20符を基本に、待ち・雀頭・刻子と副露・ツモを加える。副露の和了は30符を下限とする
    fu = 20 + wait_fu + _pair_fu(pair, ctx) + triplet_fu
    if ctx.tsumo:
        fu += 2
    fu = max(_round_up_10(fu), 30)
    return yaku, fu


# JSON-like comment
# {
#   "責務": { "_seq_kinds": "順子の始まりの列から、使われている牌の種類の集合を作る" },
#   "引数": { "seqs": "順子の始まりの種類の列" },
#   "戻り値": { "kinds": "使われている牌の種類の集合" }
# }
def _seq_kinds(seqs) -> set[int]:
    kinds: set[int] = set()
    for start in seqs:
        kinds.update((start, start + 1, start + 2))
    return kinds


# JSON-like comment
# {
#   "責務": { "is_open_agari": "副露を含む手が、面子と雀頭の形で和了形になるかを判定する" },
#   "処理": ["副露を除いた枚数が 14-3×副露数 枚か確かめる", "門前部分が、残りの面子数と雀頭1組に分解できるか調べる"],
#   "引数": { "concealed": "副露を除いた手牌の枚数（長さ34、和了牌を含む）", "melds": "副露の列" },
#   "戻り値": { "agari": "和了形なら真" }
# }
def is_open_agari(concealed, melds) -> bool:
    if sum(concealed) != HAND_TILE_COUNT - 3 * len(melds):
        return False
    return bool(_open_decompositions(tuple(concealed), 4 - len(melds)))


# JSON-like comment
# {
#   "責務": { "open_waits": "副露を含む手（13枚相当）の待ち牌の種類を列挙する" },
#   "処理": ["各種類を1枚加えて、副露を含む和了形になるか調べる"],
#   "引数": { "concealed": "副露を除いた手牌の枚数（長さ34）", "melds": "副露の列" },
#   "戻り値": { "waits": "待ち牌の種類の列" }
# }
def open_waits(concealed, melds) -> list[int]:
    waits = []
    for kind in range(KIND_COUNT):
        counts = list(concealed)
        counts[kind] += 1
        if is_open_agari(counts, melds):
            waits.append(kind)
    return waits
