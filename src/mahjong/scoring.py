"""和了の点数計算（役・符・点数）。

門前（副露なし）の14枚の和了形を対象とする。役は、1翻から3翻の一般的な門前の役と七対子を扱う。
役満、副露による役、混一色や清一色などの色の役は後の段階で追加する。
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from mahjong.tiles import KIND_COUNT
from mahjong.yakuman import chuuren_units, kokushi_units, standard_units, units_total

# 風牌の種類の番号（東・南・西・北）。0〜3 の風の番号を 27 に足したもの
WIND_BASE = 27
# 三元牌の種類の番号（白・發・中）
HAKU, HATSU, CHUN = 31, 32, 33
# 么九牌（1・9の数牌と字牌）の種類の番号
TERMINAL_OR_HONOR = frozenset({0, 8, 9, 17, 18, 26} | set(range(27, 34)))
# 役牌の名前（三元牌）
YAKUHAI_NAMES = {HAKU: "役牌 白", HATSU: "役牌 發", CHUN: "役牌 中"}
# 和了に必要な牌の枚数（ツモ後の14枚）
HAND_TILE_COUNT = 14


@dataclass(frozen=True)
class Context:
    # JSON-like comment
    # {
    #   "責務": { "Context": "和了の状況（立直、ツモ、親、風、ドラ）を保持する" },
    #   "フィールド": {
    #     "riichi": "立直をしていれば真",
    #     "ippatsu": "立直の一発（立直後、鳴きなしで最初の自摸・ロン）なら真。立直を伴う",
    #     "double_riichi": "ダブル立直（第一打の立直で、鳴きがない）なら真。立直を伴い、立直の1翻の代わりに2翻とする",
    #     "tenhou": "天和（親の配牌直後の自摸の和了）なら真。役満",
    #     "chiihou": "地和（子の第一自摸で、親の第一打の後の和了）なら真。役満",
    #     "tsumo": "ツモ和了なら真（ロン和了なら偽）",
    #     "dealer": "親なら真",
    #     "round_wind": "場風（0が東、1が南、2が西、3が北）",
    #     "seat_wind": "自風（0が東、1が南、2が西、3が北）",
    #     "dora": "ドラの枚数（表・裏・赤ドラを合わせた数）",
    #     "open_tanyao": "喰いタン（副露の断么九）を役として認めるなら真"
    #   },
    #   "補足": ["ドラは役にはならず、翻数に加えるだけとする"]
    # }
    riichi: bool = False
    ippatsu: bool = False
    double_riichi: bool = False
    tenhou: bool = False
    chiihou: bool = False
    tsumo: bool = False
    dealer: bool = False
    round_wind: int = 0
    seat_wind: int = 0
    dora: int = 0
    open_tanyao: bool = True


@dataclass(frozen=True)
class Score:
    # JSON-like comment
    # {
    #   "責務": { "Score": "和了の結果（翻・符・役・点数・支払い）を保持する" },
    #   "フィールド": {
    #     "han": "翻数（役の翻とドラを合わせた数）",
    #     "fu": "符（10の位まで切り上げた値。七対子は25符）",
    #     "yaku": "役の名前と翻数の組の列",
    #     "base": "基本点（満貫以上は上限の値）",
    #     "limit": "満貫などの呼び名。通常の点数なら空文字",
    #     "payments": "支払いの内訳の列（ronは放銃者から、dealerは親から、childは子から）",
    #     "total": "受け取る点数の合計"
    #   }
    # }
    han: int
    fu: int
    yaku: tuple[tuple[str, int], ...]
    base: int
    limit: str
    payments: tuple[tuple[str, int], ...]
    total: int


# JSON-like comment
# {
#   "責務": { "score_hand": "14枚の和了形と状況から、最も高い点数の解釈を選んで点数を計算する" },
#   "処理": [
#     "枚数と和了牌を確かめる",
#     "標準形（4面子1雀頭）と七対子の、すべての解釈を作る",
#     "各解釈の役と符を計算し、役がないものは除く",
#     "翻（役の翻とドラ）が多く、同じなら符が多いものを選ぶ",
#     "基本点と支払いを計算する"
#   ],
#   "引数": {
#     "counts": "手牌の牌の種類ごとの枚数（長さ34、合計14枚。和了牌を含む）",
#     "win_kind": "和了牌の種類の番号",
#     "ctx": "和了の状況"
#   },
#   "戻り値": { "score": "点数の結果。役がなければ None" },
#   "エラー": { "ValueError": "枚数の合計が14枚でない、または和了牌が手牌にない" },
#   "補足": ["副露を含む手牌と役満は未対応"]
# }
def score_hand(counts: list[int] | tuple[int, ...], win_kind: int, ctx: Context) -> Optional[Score]:
    # 入力の形を確かめる
    if len(counts) != KIND_COUNT or sum(counts) != HAND_TILE_COUNT:
        raise ValueError("手牌は14枚でなければなりません")
    if counts[win_kind] == 0:
        raise ValueError("和了牌が手牌にありません")

    # 天和・地和は、和了の形であれば役満（符と翻を使わない）
    if ctx.tenhou or ctx.chiihou:
        if not _is_winning_shape(counts):
            return None
        return score_yakuman([("天和", 1) if ctx.tenhou else ("地和", 1)], ctx)

    # 役満があれば、通常の役より優先する（役満は符と翻を使わない）
    units = _yakuman_units(counts, win_kind, ctx)
    if units:
        return score_yakuman(units, ctx)

    # 役のある解釈を集め、翻が多く、同じなら符が多いものを選ぶ
    best: Optional[tuple[int, int, tuple[tuple[str, int], ...]]] = None
    for yaku, fu in _interpretations(counts, win_kind, ctx):
        han_yaku = sum(h for _, h in yaku)
        if han_yaku == 0:
            continue
        han = han_yaku + ctx.dora
        if best is None or (han, fu) > (best[0], best[1]):
            best = (han, fu, yaku)
    if best is None:
        return None

    han, fu, yaku = best
    base, limit = _base_points(han, fu)
    payments, total = _payments(base, ctx)
    return Score(han=han, fu=fu, yaku=yaku, base=base, limit=limit, payments=payments, total=total)


# JSON-like comment
# {
#   "責務": { "_interpretations": "和了形の、すべての解釈（標準形の分解と待ちの形、七対子）の役と符を列挙する" },
#   "処理": ["標準形の分解を列挙する", "和了牌の待ちの形を、解釈ごとに列挙する", "各解釈の役と符を計算する", "七対子の解釈を加える"],
#   "引数": { "counts": "手牌の枚数（長さ34）", "win_kind": "和了牌の種類", "ctx": "和了の状況" },
#   "戻り値": { "interpretations": "(役の組の列, 符) の列" }
# }
def _interpretations(counts, win_kind, ctx):
    results = []
    # 標準形: 雀頭と4面子の分解ごとに、和了牌の待ちの形を変えて調べる
    for pair, melds in _decompositions(tuple(counts)):
        triplets = [kind for kind_type, kind in melds if kind_type == "k"]
        seqs = [kind for kind_type, kind in melds if kind_type == "s"]
        # ロンで完成した刻子は明刻（開いた刻子）として扱う
        open_kind = win_kind if (not ctx.tsumo and win_kind in triplets and counts[win_kind] == 3) else None
        for wait in _waits(pair, seqs, triplets, win_kind):
            yaku, fu = _standard_yaku_and_fu(pair, triplets, seqs, wait, open_kind, ctx)
            results.append((yaku, fu))
    # 七対子の解釈
    chiitoi = _chiitoi_yaku(counts, ctx)
    if chiitoi is not None:
        results.append((chiitoi, 25))
    return results


# JSON-like comment
# {
#   "責務": { "_decompositions": "14枚の標準形（雀頭1組と面子4組）の、すべての分解を列挙する" },
#   "処理": ["雀頭になれる種類を1つずつ選ぶ", "残りを面子だけに分解する組み合わせを列挙する"],
#   "引数": { "counts": "手牌の枚数（長さ34のタプル）" },
#   "戻り値": { "decompositions": "(雀頭の種類, 面子の組の列) の列。面子は ('k', 種類) か ('s', 最小の種類) の組" }
# }
def _decompositions(counts: tuple[int, ...]):
    results = []
    work = list(counts)
    for pair in range(KIND_COUNT):
        if work[pair] >= 2:
            work[pair] -= 2
            for melds in _meld_sets(tuple(work)):
                results.append((pair, melds))
            work[pair] += 2
    return results


# JSON-like comment
# {
#   "責務": { "_meld_sets": "残りの枚数を、面子だけに分解するすべての組み合わせを列挙する" },
#   "処理": ["最初の種類を刻子として取り除く解釈を列挙する", "数牌なら順子として取り除く解釈を列挙する"],
#   "引数": { "key": "残りの枚数（長さ34のタプル）" },
#   "戻り値": { "sets": "面子の組の列。空の残りなら空の組を1つ返す" },
#   "補足": ["結果はタプルをキーに記憶する。同じ形を何度も分解しないため"]
# }
@lru_cache(maxsize=None)
def _meld_sets(key: tuple[int, ...]):
    first = next((kind for kind, count in enumerate(key) if count), None)
    if first is None:
        return ((),)
    out = []
    # 刻子として取り除く
    if key[first] >= 3:
        work = list(key)
        work[first] -= 3
        for rest in _meld_sets(tuple(work)):
            out.append((("k", first),) + rest)
    # 順子として取り除く（字牌と7〜9の始まりでは作れない）
    if first < 27 and first % 9 <= 6 and key[first + 1] and key[first + 2]:
        work = list(key)
        work[first] -= 1
        work[first + 1] -= 1
        work[first + 2] -= 1
        for rest in _meld_sets(tuple(work)):
            out.append((("s", first),) + rest)
    return tuple(out)


# JSON-like comment
# {
#   "責務": { "_waits": "和了牌が、この分解のどの待ちの形になりうるかを列挙する" },
#   "処理": ["雀頭と同じなら単騎", "順子の中なら嵌張・辺張・両面を判定する", "刻子の中なら双ポン（シャンポン）"],
#   "引数": { "pair": "雀頭の種類", "seqs": "順子の始まりの種類の列", "triplets": "刻子の種類の列", "win_kind": "和了牌の種類" },
#   "戻り値": { "waits": "(待ちの名前, 符) の列" }
# }
def _waits(pair, seqs, triplets, win_kind):
    waits = []
    if pair == win_kind:
        waits.append(("tanki", 2))
    for start in seqs:
        if win_kind not in (start, start + 1, start + 2):
            continue
        if win_kind == start + 1:
            waits.append(("kanchan", 2))
        elif (win_kind == start and start % 9 != 6) or (win_kind == start + 2 and start % 9 != 0):
            waits.append(("ryanmen", 0))
        else:
            waits.append(("penchan", 2))
    if win_kind in triplets:
        waits.append(("shanpon", 0))
    return waits


# JSON-like comment
# {
#   "責務": { "_standard_yaku_and_fu": "標準形の1つの解釈について、役と符を計算する" },
#   "処理": ["門前の役（立直、ツモ、断么九、平和、一盃口、三色同順、一気通貫、役牌、対々和、三暗刻）を調べる", "平和なら符を固定する", "そうでなければ符を、待ち・雀頭・刻子・ツモ・門前の加符から計算して10の位に切り上げる"],
#   "引数": {
#     "pair": "雀頭の種類",
#     "triplets": "刻子の種類の列",
#     "seqs": "順子の始まりの種類の列",
#     "wait": "待ちの名前と符の組",
#     "open_kind": "ロンで完成して明刻になる刻子の種類（なければ None）",
#     "ctx": "和了の状況"
#   },
#   "戻り値": { "yaku": "役の名前と翻数の組の列", "fu": "符" }
# }
# JSON-like comment
# {
#   "責務": { "_riichi_yaku": "立直の役（両立直、立直、一発）を、和了の状況から作る" },
#   "引数": { "ctx": "和了の状況（立直、一発、ダブル立直）" },
#   "戻り値": { "yaku": "役と翻数の組の列。立直でなければ空" },
#   "処理": [
#     "ダブル立直なら両立直（2翻）、そうでなければ立直（1翻）を付ける",
#     "一発は立直を伴うときだけ、1翻を加える"
#   ],
#   "補足": ["両立直は立直の1翻の代わりに2翻とし、立直の役と重ねない"]
# }
def _riichi_yaku(ctx) -> list[tuple[str, int]]:
    if ctx.double_riichi:
        yaku = [("両立直", 2)]
    elif ctx.riichi:
        yaku = [("立直", 1)]
    else:
        return []
    if ctx.ippatsu:
        yaku.append(("一発", 1))
    return yaku


def _standard_yaku_and_fu(pair, triplets, seqs, wait, open_kind, ctx):
    wait_name, wait_fu = wait
    all_sequences = not triplets
    # 平和: 全て順子、雀頭が役牌でない、両面待ちでの和了
    pinfu = all_sequences and pair not in _yakuhai_kinds(ctx) and wait_name == "ryanmen"

    yaku: list[tuple[str, int]] = []
    yaku.extend(_riichi_yaku(ctx))
    if ctx.tsumo:
        yaku.append(("門前清自摸和", 1))
    if _is_tanyao(pair, triplets, seqs):
        yaku.append(("断么九", 1))
    if pinfu:
        yaku.append(("平和", 1))
    yaku.extend(_iipeikou(seqs))
    if _has_sanshoku(seqs):
        yaku.append(("三色同順", 2))
    if _has_ittsu(seqs):
        yaku.append(("一気通貫", 2))
    yaku.extend(_yakuhai(triplets, ctx))
    if not seqs:
        yaku.append(("対々和", 2))
    concealed = [kind for kind in triplets if kind != open_kind]
    if len(concealed) >= 3:
        yaku.append(("三暗刻", 2))
    yaku.extend(_colour_yaku(_standard_kinds(pair, triplets, seqs), open_hand=False))

    # 符の計算。平和のツモは20符、平和のロンは30符
    if pinfu:
        fu = 20 if ctx.tsumo else 30
    else:
        fu = 20 + wait_fu
        fu += _pair_fu(pair, ctx)
        for kind in triplets:
            base = 4 if kind in TERMINAL_OR_HONOR else 2
            fu += base if kind == open_kind else base * 2
        fu += 2 if ctx.tsumo else 10
        fu = _round_up_10(fu)
    return yaku, fu


# JSON-like comment
# {
#   "責務": { "_chiitoi_yaku": "七対子の形なら、その解釈の役を返す" },
#   "引数": { "counts": "手牌の枚数（長さ34）", "ctx": "和了の状況" },
#   "戻り値": { "yaku": "役の組の列。七対子の形でなければ None" }
# }
def _chiitoi_yaku(counts, ctx):
    # 2枚の種類が7種ちょうどで、他の種類がない形だけを七対子とする
    if sorted(c for c in counts if c) != [2] * 7:
        return None
    yaku = [("七対子", 2)]
    yaku.extend(_riichi_yaku(ctx))
    if ctx.tsumo:
        yaku.append(("門前清自摸和", 1))
    if all(counts[kind] == 0 or kind not in TERMINAL_OR_HONOR for kind in range(KIND_COUNT)):
        yaku.append(("断么九", 1))
    yaku.extend(_colour_yaku([kind for kind in range(KIND_COUNT) if counts[kind]], open_hand=False))
    return yaku


# JSON-like comment
# {
#   "責務": { "_standard_kinds": "標準形の雀頭・刻子・順子から、使われている牌の種類の集合を作る" },
#   "引数": { "pair": "雀頭の種類", "triplets": "刻子の種類の列", "seqs": "順子の始まりの種類の列" },
#   "戻り値": { "kinds": "使われている牌の種類の集合" }
# }
def _standard_kinds(pair, triplets, seqs):
    kinds = {pair} | set(triplets)
    for start in seqs:
        kinds.update((start, start + 1, start + 2))
    return kinds


# JSON-like comment
# {
#   "責務": { "_colour_yaku": "使われている牌が1つの数牌の色だけなら、混一色か清一色の役を返す" },
#   "処理": [
#     "数牌の色が1種類で、字牌を含めば混一色（門前3翻、副露2翻）",
#     "数牌の色が1種類で、字牌がなければ清一色（門前6翻、副露5翻）",
#     "字牌だけの手（字一色）と、数牌の色が複数の手は、この役に含めない"
#   ],
#   "引数": { "kinds": "使われている牌の種類の集合（副露の牌を含む）", "open_hand": "副露を含むなら真" },
#   "戻り値": { "yaku": "役の名前と翻数の組の列（付かなければ空）" }
# }
def _colour_yaku(kinds, open_hand: bool):
    suits = {kind // 9 for kind in kinds if kind < 27}
    honors = any(kind >= 27 for kind in kinds)
    if len(suits) != 1:
        return []
    if honors:
        return [("混一色", 2 if open_hand else 3)]
    return [("清一色", 5 if open_hand else 6)]


# JSON-like comment
# {
#   "責務": { "_yakuhai_kinds": "役牌になる種類（三元牌と、自分の場風・自風）を返す" },
#   "引数": { "ctx": "和了の状況" },
#   "戻り値": { "kinds": "役牌になる種類の集合" }
# }
def _yakuhai_kinds(ctx):
    return frozenset({HAKU, HATSU, CHUN, WIND_BASE + ctx.round_wind, WIND_BASE + ctx.seat_wind})


# JSON-like comment
# {
#   "責務": { "_is_tanyao": "全ての牌が2〜8の数牌かを判定する（断么九）" },
#   "引数": { "pair": "雀頭の種類", "triplets": "刻子の種類の列", "seqs": "順子の始まりの種類の列" },
#   "戻り値": { "tanyao": "断么九なら真" }
# }
def _is_tanyao(pair, triplets, seqs):
    kinds = [pair] + list(triplets)
    for start in seqs:
        kinds.extend([start, start + 1, start + 2])
    return all(kind not in TERMINAL_OR_HONOR for kind in kinds)


# JSON-like comment
# {
#   "責務": { "_iipeikou": "同じ順子の組の数から、一盃口または二盃口の役を返す" },
#   "引数": { "seqs": "順子の始まりの種類の列" },
#   "戻り値": { "yaku": "役の組の列（一盃口か二盃口、なければ空）" }
# }
def _iipeikou(seqs):
    counts: dict[int, int] = {}
    for start in seqs:
        counts[start] = counts.get(start, 0) + 1
    pairs = sum(count // 2 for count in counts.values())
    if pairs >= 2:
        return [("二盃口", 3)]
    if pairs == 1:
        return [("一盃口", 1)]
    return []


# JSON-like comment
# {
#   "責務": { "_has_sanshoku": "同じ数字の順子が3色にあるかを判定する（三色同順）" },
#   "引数": { "seqs": "順子の始まりの種類の列" },
#   "戻り値": { "sanshoku": "三色同順なら真" }
# }
def _has_sanshoku(seqs):
    seq_set = set(seqs)
    return any(offset in seq_set and offset + 9 in seq_set and offset + 18 in seq_set for offset in range(7))


# JSON-like comment
# {
#   "責務": { "_has_ittsu": "同じ色で123・456・789の順子があるかを判定する（一気通貫）" },
#   "引数": { "seqs": "順子の始まりの種類の列" },
#   "戻り値": { "ittsu": "一気通貫なら真" }
# }
def _has_ittsu(seqs):
    seq_set = set(seqs)
    return any(base in seq_set and base + 3 in seq_set and base + 6 in seq_set for base in (0, 9, 18))


# JSON-like comment
# {
#   "責務": { "_yakuhai": "刻子の役牌（三元牌、場風、自風）の役を返す" },
#   "引数": { "triplets": "刻子の種類の列", "ctx": "和了の状況" },
#   "戻り値": { "yaku": "役の組の列" },
#   "補足": ["場風と自風が同じ風なら、その刻子は2翻になる（連風）"]
# }
def _yakuhai(triplets, ctx):
    wind_names = ["東", "南", "西", "北"]
    yaku = []
    for kind in triplets:
        if kind in YAKUHAI_NAMES:
            yaku.append((YAKUHAI_NAMES[kind], 1))
        if kind == WIND_BASE + ctx.round_wind:
            yaku.append((f"役牌 場風{wind_names[ctx.round_wind]}", 1))
        if kind == WIND_BASE + ctx.seat_wind:
            yaku.append((f"役牌 自風{wind_names[ctx.seat_wind]}", 1))
    return yaku


# JSON-like comment
# {
#   "責務": { "_pair_fu": "雀頭の符（役牌の雀頭は符がつく）を返す" },
#   "引数": { "pair": "雀頭の種類", "ctx": "和了の状況" },
#   "戻り値": { "fu": "雀頭の符（0・2・4）" }
# }
def _pair_fu(pair, ctx):
    fu = 0
    if pair in (HAKU, HATSU, CHUN):
        fu += 2
    if pair == WIND_BASE + ctx.round_wind:
        fu += 2
    if pair == WIND_BASE + ctx.seat_wind:
        fu += 2
    return fu


# JSON-like comment
# {
#   "責務": { "_round_up_10": "符を10の位に切り上げる" },
#   "引数": { "value": "符" },
#   "戻り値": { "rounded": "10の位に切り上げた符" }
# }
def _round_up_10(value: int) -> int:
    return (value + 9) // 10 * 10


# JSON-like comment
# {
#   "責務": { "_base_points": "翻と符から基本点と呼び名を求める" },
#   "処理": ["13翻以上は数え役満とする", "満貫以上の翻なら上限の基本点にする", "それ以外は符と翻から求め、満貫の上限で抑える"],
#   "引数": { "han": "翻数", "fu": "符" },
#   "戻り値": { "base": "基本点", "limit": "呼び名（通常の点数なら空文字）" }
# }
def _base_points(han: int, fu: int) -> tuple[int, str]:
    if han >= 13:
        return 8000, "数え役満"
    if han >= 11:
        return 6000, "三倍満"
    if han >= 8:
        return 4000, "倍満"
    if han >= 6:
        return 3000, "跳満"
    if han == 5:
        return 2000, "満貫"
    base = fu * 2 ** (han + 2)
    if base >= 2000:
        return 2000, "満貫"
    return base, ""


# JSON-like comment
# {
#   "責務": { "_payments": "基本点と状況から、支払いの内訳と受け取る合計を求める" },
#   "処理": ["ロンなら放銃者から、親は6倍、子は4倍を支払わせる", "ツモなら親は子から2倍ずつ、子は親から2倍と子から1倍ずつ"],
#   "引数": { "base": "基本点", "ctx": "和了の状況" },
#   "戻り値": { "payments": "支払いの内訳の列", "total": "受け取る点数の合計" },
#   "補足": ["各支払いは100点未満を切り上げる"]
# }
def _payments(base: int, ctx: Context) -> tuple[tuple[tuple[str, int], ...], int]:
    if not ctx.tsumo:
        amount = _round_up_100(base * (6 if ctx.dealer else 4))
        return (("ron", amount),), amount
    if ctx.dealer:
        each = _round_up_100(base * 2)
        return (("child", each),), each * 3
    dealer_pay = _round_up_100(base * 2)
    child_pay = _round_up_100(base * 1)
    return (("dealer", dealer_pay), ("child", child_pay)), dealer_pay + 2 * child_pay


# JSON-like comment
# {
#   "責務": { "_round_up_100": "点数を100点の位に切り上げる" },
#   "引数": { "value": "点数" },
#   "戻り値": { "rounded": "100点単位に切り上げた点数" }
# }
def _round_up_100(value: int) -> int:
    return (value + 99) // 100 * 100


# JSON-like comment
# {
#   "責務": { "tsumo_context": "ツモ和了の状況（ツモ、親か、自風）を作る" },
#   "処理": ["ツモ和了として設定する", "座席0番を親とする", "座席の番号を自風とする", "場風は東とする"],
#   "引数": { "seat": "和了した家の座席（0〜3）" },
#   "戻り値": { "ctx": "ツモ和了の状況" },
#   "補足": ["立直・ドラは含めない。対局エンジンが状態を持つようになったら、その値を使う"]
# }
def tsumo_context(seat: int, riichi: bool = False, dora: int = 0, open_tanyao: bool = True,
                  ippatsu: bool = False, double_riichi: bool = False,
                  tenhou: bool = False, chiihou: bool = False,
                  dealer: int = 0, round_wind: int = 0) -> Context:
    # 自風は、親からの距離（親は東、その次が南）。四人麻雀なので4で割った余り
    return Context(riichi=riichi, ippatsu=ippatsu, double_riichi=double_riichi, tenhou=tenhou,
                   chiihou=chiihou, tsumo=True, dealer=seat == dealer, round_wind=round_wind,
                   seat_wind=(seat - dealer) % 4, dora=dora, open_tanyao=open_tanyao)


# JSON-like comment
# {
#   "責務": { "first_draw_flags": "最初の自摸の役満（天和・地和）の条件を、局の状態から求める" },
#   "引数": {
#     "turn": "手番の家（0が親）",
#     "discards": "家ごとの捨て牌の列",
#     "calls": "局の始めから今までの鳴きと槓の数"
#   },
#   "戻り値": { "flags": "(天和, 地和) の組" },
#   "処理": [
#     "天和は、親の配牌直後の自摸（捨て牌も鳴きも無い）",
#     "地和は、子の第一自摸で、親の第一打だけが捨てられていて、鳴きも無い"
#   ]
# }
def first_draw_flags(turn: int, discards, calls: int, dealer: int = 0) -> tuple[bool, bool]:
    if calls != 0:
        return False, False
    if turn == dealer and not any(discards):
        return True, False
    # 地和: 子（親以外）の第一自摸。鳴きが無く、その子がまだ打牌していなければ成立する（親の第一打の後）
    if turn != dealer and not discards[turn]:
        return False, True
    return False, False


# JSON-like comment
# {
#   "責務": { "_is_winning_shape": "手牌の枚数（14枚）が、和了の形（標準形または七対子）かを確かめる" },
#   "引数": { "counts": "手牌の枚数（長さ34）" },
#   "戻り値": { "ok": "和了の形なら真" }
# }
def _is_winning_shape(counts) -> bool:
    if sorted(c for c in counts if c) == [2] * 7:
        return True
    return any(True for _ in _decompositions(tuple(counts)))


# JSON-like comment
# {
#   "責務": { "ron_context": "ロン和了の状況（立直、ドラ、親、風）を作る" },
#   "処理": ["ロン和了として設定する", "座席0番を親とする", "座席の番号を自風とする", "場風は東とする"],
#   "引数": {
#     "seat": "和了した家の座席（0〜3）",
#     "riichi": "和了した家が立直をしていれば真",
#     "dora": "ドラの枚数"
#   },
#   "戻り値": { "ctx": "ロン和了の状況" },
#   "補足": ["門前のロンは符に10を加える（scoring の計算で扱う）"]
# }
def ron_context(seat: int, riichi: bool = False, dora: int = 0, open_tanyao: bool = True,
                ippatsu: bool = False, double_riichi: bool = False,
                dealer: int = 0, round_wind: int = 0) -> Context:
    # 自風は、親からの距離（親は東、その次が南）。四人麻雀なので4で割った余り
    return Context(riichi=riichi, ippatsu=ippatsu, double_riichi=double_riichi, tsumo=False,
                   dealer=seat == dealer, round_wind=round_wind, seat_wind=(seat - dealer) % 4,
                   dora=dora, open_tanyao=open_tanyao)


# JSON-like comment
# {
#   "責務": { "_yakuman_units": "門前の和了形について、役満の単位を求める（国士・九蓮は形で、その他は分解から）" },
#   "処理": [
#     "国士無双と九蓮宝燈の形なら、その役満を返す",
#     "標準形の分解と待ちの形ごとに役満を調べ、単位の合計が最も多いものを返す",
#     "ロンで完成した刻子は明刻として、四暗刻の判定から除く"
#   ],
#   "引数": { "counts": "手牌の枚数（長さ34、和了牌を含む）", "win_kind": "和了牌の種類", "ctx": "和了の状況" },
#   "戻り値": { "units": "(役満の名前, 単位) の列。役満でなければ空" }
# }
def _yakuman_units(counts, win_kind: int, ctx: Context):
    special = kokushi_units(counts, win_kind) + chuuren_units(counts, win_kind)
    if special:
        return special
    best: list[tuple[str, int]] = []
    best_total = 0
    for pair, melds in _decompositions(tuple(counts)):
        triplets = [kind for kind_type, kind in melds if kind_type == "k"]
        seqs = [kind for kind_type, kind in melds if kind_type == "s"]
        open_kind = win_kind if (not ctx.tsumo and win_kind in triplets and counts[win_kind] == 3) else None
        concealed = len(triplets) - (1 if open_kind is not None else 0)
        for wait_name, _ in _waits(pair, seqs, triplets, win_kind):
            units = standard_units(pair, triplets, seqs, concealed, True, wait_name == "tanki")
            total = units_total(units)
            if total > best_total:
                best, best_total = units, total
    return best


# JSON-like comment
# {
#   "責務": { "score_yakuman": "役満の単位から、点数と支払いを計算する" },
#   "処理": ["役満の基本点は8000点に単位を掛けた値とする（符と翻は使わない）", "支払いは通常の和了と同じ規則で求める"],
#   "引数": { "units": "(役満の名前, 単位) の列", "ctx": "和了の状況" },
#   "戻り値": { "score": "点数の結果" }
# }
def score_yakuman(units, ctx: Context) -> Score:
    total = units_total(units)
    base = 8000 * total
    limit = {1: "役満", 2: "ダブル役満", 3: "トリプル役満"}.get(total, f"{total}倍役満")
    payments, pay_total = _payments(base, ctx)
    return Score(
        han=13 * total,
        fu=0,
        yaku=tuple((name, 13 * n) for name, n in units),
        base=base,
        limit=limit,
        payments=payments,
        total=pay_total,
    )
