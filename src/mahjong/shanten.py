"""向聴数（あと何枚で聴牌できるか）と、有効牌（引くと向聴数が下がる牌）の計算。

向聴数は、次の3つの形の最小値を取る。
- 標準形: 面子・搭子・雀頭から求める（副露は面子として数える）。
- 七対子: 対子の種類の数から求める（副露があるときは使わない）。
- 国士無双: 么九牌（1・9・字牌）の種類の数から求める（副露があるときは使わない）。

0 が聴牌、−1 が和了形。牌は 0〜33 の種類で、枚数の列（長さ34）で表す。
設計: docs/features/ai-interface.md
"""

from functools import lru_cache

from mahjong.tiles import KIND_COUNT

# 数牌（萬子・筒子・索子）の種類の数（1種類が9種）
SUIT_KIND_COUNT = 27
# 么九牌（1・9の数牌と字牌）の種類の番号
TERMINAL_HONOR_KINDS = (0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33)
# 面子と搭子の合計の上限（標準形の計算で、これ以上は数えない）
MAX_BLOCKS = 4


# JSON-like comment
# {
#   "責務": { "_standard_best": "標準形で、面子・搭子・雀頭の組み合わせのうち最も良い値（2×面子＋搭子＋雀頭）を求める" },
#   "処理": [
#     "種類を昇順に見て、その種類の牌を使う方法（刻子・順子・対子・搭子）と、使わない方法を全て試す",
#     "使わない方法では次の種類へ進む",
#     "最後まで進んだら、面子・搭子・雀頭の数から値を計算する"
#   ],
#   "引数": {
#     "counts": "牌の種類ごとの枚数の可変な列（長さ34）。関数の中で一時的に変え、戻すときに元へ戻す",
#     "index": "今見ている牌の種類",
#     "melds": "面子の数（副露を含む）",
#     "taatsu": "搭子の数",
#     "pair": "雀頭の有無（0か1）"
#   },
#   "戻り値": { "best": "この状態から得られる最も良い値" },
#   "補足": ["搭子の数は、面子の数との合計が4を超えないように、値を計算するときに抑える"]
# }
def _standard_best(counts: list, index: int, melds: int, taatsu: int, pair: int) -> int:
    # 最後の種類まで進んだら、値を計算して返す
    if index == KIND_COUNT:
        return 2 * melds + min(taatsu, max(0, MAX_BLOCKS - melds)) + pair
    # この種類の牌がなければ、次の種類へ進む
    if counts[index] == 0:
        return _standard_best(counts, index + 1, melds, taatsu, pair)

    # この種類の牌を使わない場合（次の種類へ進む）
    best = _standard_best(counts, index + 1, melds, taatsu, pair)
    is_suit = index < SUIT_KIND_COUNT
    position = index % 9

    # 刻子（同じ牌3枚）
    if counts[index] >= 3:
        counts[index] -= 3
        best = max(best, _standard_best(counts, index, melds + 1, taatsu, pair))
        counts[index] += 3
    # 順子（同じ種類の連続した3枚）
    if is_suit and position <= 6 and counts[index + 1] > 0 and counts[index + 2] > 0:
        counts[index] -= 1
        counts[index + 1] -= 1
        counts[index + 2] -= 1
        best = max(best, _standard_best(counts, index, melds + 1, taatsu, pair))
        counts[index] += 1
        counts[index + 1] += 1
        counts[index + 2] += 1
    # 雀頭（同じ牌2枚）。雀頭は1つだけ数える
    if counts[index] >= 2 and pair == 0:
        counts[index] -= 2
        best = max(best, _standard_best(counts, index, melds, taatsu, 1))
        counts[index] += 2
    # 対子の搭子（雀頭として使わない2枚）
    if counts[index] >= 2:
        counts[index] -= 2
        best = max(best, _standard_best(counts, index, melds, taatsu + 1, pair))
        counts[index] += 2
    # 両面・辺張の搭子（連続した2枚）
    if is_suit and position <= 7 and counts[index + 1] > 0:
        counts[index] -= 1
        counts[index + 1] -= 1
        best = max(best, _standard_best(counts, index, melds, taatsu + 1, pair))
        counts[index] += 1
        counts[index + 1] += 1
    # 嵌張の搭子（1つ飛びの2枚）
    if is_suit and position <= 6 and counts[index + 2] > 0:
        counts[index] -= 1
        counts[index + 2] -= 1
        best = max(best, _standard_best(counts, index, melds, taatsu + 1, pair))
        counts[index] += 1
        counts[index + 2] += 1
    return best


# JSON-like comment
# {
#   "責務": { "_shanten_key": "向聴数を、枚数の列（タプル）と副露の数から求める。結果は保存して再利用する" },
#   "処理": [
#     "標準形の値から、標準形の向聴数を求める",
#     "副露がなければ、七対子と国士無双の向聴数も求める",
#     "3つのうち最も小さい値を返す"
#   ],
#   "引数": {
#     "key": "牌の種類ごとの枚数（長さ34のタプル）",
#     "fixed_melds": "副露の数（0〜4）"
#   },
#   "戻り値": { "shanten": "向聴数（0が聴牌、−1が和了形）" },
#   "補足": ["同じ入力の結果は、キャッシュから返す（対戦や推論で同じ手牌を何度も計算するため）"]
# }
@lru_cache(maxsize=200_000)
def _shanten_key(key: tuple, fixed_melds: int) -> int:
    counts = list(key)
    # 標準形: 8 − 面子・搭子・雀頭の値
    standard = 8 - _standard_best(counts, 0, fixed_melds, 0, 0)
    if fixed_melds > 0:
        return standard

    # 七対子: 対子の種類（最大7）から求める
    pairs = sum(1 for count in counts if count >= 2)
    chiitoi = 6 - min(pairs, 7)

    # 国士無双: 么九牌の種類と、対子の有無から求める
    present = sum(1 for kind in TERMINAL_HONOR_KINDS if counts[kind] > 0)
    has_pair = any(counts[kind] >= 2 for kind in TERMINAL_HONOR_KINDS)
    kokushi = 13 - present - (1 if has_pair else 0)

    return min(standard, chiitoi, kokushi)


# JSON-like comment
# {
#   "責務": { "shanten": "手牌の向聴数を求める（0が聴牌、−1が和了形）" },
#   "処理": ["枚数の列を、キャッシュの鍵（タプル）にする", "向聴数を求める"],
#   "引数": {
#     "counts": "牌の種類ごとの枚数（長さ34）。門前の牌（副露を除く）の枚数",
#     "fixed_melds": "副露の数（副露の面子は、手牌の枚数から除いて数える）"
#   },
#   "戻り値": { "shanten": "向聴数" },
#   "エラー": { "ValueError": "枚数の列の長さが34でない、または負の枚数がある" }
# }
def shanten(counts, fixed_melds: int = 0) -> int:
    key = _checked_key(counts)
    return _shanten_key(key, fixed_melds)


# JSON-like comment
# {
#   "責務": { "_checked_key": "枚数の列を検査し、キャッシュの鍵（タプル）に変える" },
#   "引数": { "counts": "牌の種類ごとの枚数の列" },
#   "戻り値": { "key": "枚数のタプル（長さ34）" },
#   "エラー": { "ValueError": "長さが34でない、または負の枚数がある" }
# }
def _checked_key(counts) -> tuple:
    if len(counts) != KIND_COUNT:
        raise ValueError(f"枚数の列の長さは {KIND_COUNT} にする（今は {len(counts)}）")
    if any(count < 0 for count in counts):
        raise ValueError("枚数は負にできない")
    return tuple(counts)


# JSON-like comment
# {
#   "責務": { "discard_shanten": "14枚の手牌について、打牌の種類ごとに、捨てた後の向聴数を求める" },
#   "処理": ["手牌にある種類ごとに、1枚捨てた後の枚数を作る", "その枚数の向聴数を求める"],
#   "引数": {
#     "counts": "牌の種類ごとの枚数（長さ34、合計14枚を想定）",
#     "fixed_melds": "副露の数"
#   },
#   "戻り値": { "result": "打牌の種類から、捨てた後の向聴数への辞書" }
# }
def discard_shanten(counts, fixed_melds: int = 0) -> dict[int, int]:
    key = _checked_key(counts)
    result: dict[int, int] = {}
    for kind in range(KIND_COUNT):
        if key[kind] == 0:
            continue
        after = list(key)
        after[kind] -= 1
        result[kind] = _shanten_key(tuple(after), fixed_melds)
    return result


# JSON-like comment
# {
#   "責務": { "ukeire": "13枚の手牌について、引くと向聴数が下がる牌の種類を求める（有効牌）" },
#   "処理": [
#     "今の向聴数を求める",
#     "牌の種類ごとに、引いた後の枚数を作る（手牌に4枚ある種類は引けないので除く）",
#     "引いた後が和了形なら有効とする",
#     "そうでなければ、1枚捨てた後の最小の向聴数が今より小さいかを確かめる"
#   ],
#   "引数": {
#     "counts": "牌の種類ごとの枚数（長さ34、13枚を想定）",
#     "fixed_melds": "副露の数"
#   },
#   "戻り値": { "kinds": "有効牌の種類の昇順の列（残り枚数は含まない。残りは呼び出し元が数える）" },
#   "補足": ["残り枚数が0の種類も、ここでは区別せず列挙する"]
# }
def ukeire(counts, fixed_melds: int = 0) -> list[int]:
    key = _checked_key(counts)
    base = _shanten_key(key, fixed_melds)
    kinds: list[int] = []
    for kind in range(KIND_COUNT):
        if key[kind] >= 4:
            continue
        drawn = list(key)
        drawn[kind] += 1
        drawn_key = tuple(drawn)
        # 引いて和了形になるなら、有効
        if _shanten_key(drawn_key, fixed_melds) == -1:
            kinds.append(kind)
            continue
        # 引いた後に1枚捨てて、今より向聴数が下がるなら、有効
        best_after = min(
            _shanten_key(tuple(drawn[:d] + [drawn[d] - 1] + drawn[d + 1:]), fixed_melds)
            for d in range(KIND_COUNT) if drawn[d] > 0
        )
        if best_after < base:
            kinds.append(kind)
    return kinds


# JSON-like comment
# {
#   "責務": { "waits": "13枚の手牌が聴牌なら、和了になる牌の種類を求める" },
#   "引数": {
#     "counts": "牌の種類ごとの枚数（長さ34、13枚を想定）",
#     "fixed_melds": "副露の数"
#   },
#   "戻り値": { "kinds": "待ちの牌の種類の昇順の列。聴牌していなければ空" }
# }
def waits(counts, fixed_melds: int = 0) -> list[int]:
    key = _checked_key(counts)
    if _shanten_key(key, fixed_melds) != 0:
        return []
    result: list[int] = []
    for kind in range(KIND_COUNT):
        if key[kind] >= 4:
            continue
        drawn = list(key)
        drawn[kind] += 1
        if _shanten_key(tuple(drawn), fixed_melds) == -1:
            result.append(kind)
    return result
