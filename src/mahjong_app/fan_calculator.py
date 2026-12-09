"""中国標準麻雀の番種計算（公式実装 fan_calculator.cpp の移植）。

出典: ailab-pku/Chinese-Standard-Mahjong（MIT）の mahjong-algorithm/fan_calculator.cpp。
許諾文と番種の表は third_party/chinese-standard-mahjong/ を参照（番種の表は scripts/gen_fan_table.py で生成）。

流れ（公式の算番流程と同じ）:
1. 門前なら七対・十三幺・七星不靠・全不靠・組合龍を判定する。1副露なら組合龍を判定する。
2. 基本形（4面子1雀頭）の全ての分解について番種を数え、最大の番種を採る。
3. 特殊形の番種が基本形の最大以上なら、その番種を採る（同点なら特殊形を採る）。
4. 花牌の数を、最後に加える。

点数（翻数）は calculate_fan の戻り値の points。番種ごとの内訳は table（番種の添字の数）。
"""

from __future__ import annotations

from dataclasses import dataclass

from .fan_table import *  # noqa: F403  生成された番種の定数（FAN_*）と FAN_NAMES、FAN_VALUES
from .fan_table import FAN_TABLE_SIZE, FAN_VALUES
from .fan_tiles import (
    ALL_TILES,
    PACK_TYPE_CHOW,
    PACK_TYPE_KONG,
    PACK_TYPE_PAIR,
    PACK_TYPE_PUNG,
    STANDARD_KNITTED_STRAIGHT,
    STANDARD_THIRTEEN_ORPHANS,
    TILE_C,
    TILE_E,
    TILE_F,
    TILE_N,
    TILE_P,
    TILE_S,
    TILE_TABLE_SIZE,
    TILE_W,
    WIN_FLAG_4TH_TILE,
    WIN_FLAG_ABOUT_KONG,
    WIN_FLAG_INIT,
    WIN_FLAG_SELF_DRAWN,
    WIN_FLAG_WALL_LAST,
    divide_counts,
    divide_win_hand,
    is_basic_form_wait,
    is_green,
    is_numbered_suit,
    is_numbered_suit_quick,
    is_pack_melded,
    is_reversible,
    is_seven_pairs_wait,
    is_suit_equal_quick,
    is_rank_equal_quick,
    is_terminal,
    is_terminal_or_honor,
    is_dragons,
    is_honor,
    is_winds,
    make_pack,
    map_tiles,
    pack_tile_of,
    pack_type_of,
    packs_to_tiles,
    table_to_tiles,
    tile_rank,
    tile_suit,
    _includes,
)

# 風（公式の wind_t と同じ順。東=0、南=1、西=2、北=3）
WIND_EAST = 0
WIND_SOUTH = 1
WIND_WEST = 2
WIND_NORTH = 3

# 番種の添字の一覧に使う、字牌から風の添字への基準（TILE_E からの差）
_WIND_TILE_BASE = TILE_E


class FanError(ValueError):
    """
    JSON-like comment
    {
      "責務": { "FanError": "番種計算の入力エラーや、和了でないことを表す例外" },
      "フィールド": {
        "code": "公式と同じエラーコード（WRONG_TILES_COUNT、TILE_COUNT_GREATER_THAN_4、NOT_WIN）"
      },
      "補足": [ "公式の負の戻り値（-1、-2、-3）に対応する" ]
    }
    """

    def __init__(self, code: str, message: str) -> None:
        """
        JSON-like comment
        {
          "責務": { "__init__": "エラーコードと説明を持つ例外を作る" },
          "引数": {
            "code": "エラーコード",
            "message": "人が読む説明"
          },
          "副作用": { "self.code": "コードを保持する" }
        }
        """
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class FanResult:
    """
    JSON-like comment
    {
      "責務": { "FanResult": "算番の結果（翻数と番種の内訳）を保持する" },
      "フィールド": {
        "points": "翻数（花牌を含む）",
        "table": "番種の添字ごとの数（FAN_* の添字）。花牌は table[FAN_FLOWER_TILES] に入る"
      }
    }
    """

    points: int
    table: tuple[int, ...]

    def names(self) -> list[tuple[str, int, int]]:
        """
        JSON-like comment
        {
          "責務": { "names": "成立した番種を、名前・回数・点数の一覧にする" },
          "戻り値": { "fans": "（名前、回数、1回あたりの点数）の列" }
        }
        """
        fans = []
        for index, count in enumerate(self.table):
            if index == 0 or count == 0:
                continue
            fans.append((FAN_NAMES[index], count, FAN_VALUES[index]))
        return fans


def _fan_value(table: list[int]) -> int:
    """
    JSON-like comment
    {
      "責務": { "_fan_value": "番種の表から合計の翻数を求める" },
      "引数": { "table": "番種の添字ごとの数" },
      "戻り値": { "points": "番種の点数の合計" }
    }
    """
    total = 0
    for index in range(1, FAN_TABLE_SIZE):
        if table[index] != 0:
            total += FAN_VALUES[index] * table[index]
    return total


def _new_table() -> list[int]:
    """
    JSON-like comment
    {
      "責務": { "_new_table": "番種の表を全て0で作る" },
      "戻り値": { "table": "FAN_TABLE_SIZE 要素の0の表" }
    }
    """
    return [0] * FAN_TABLE_SIZE


# ---- 順子・刻子の組み合わせによる番種 ----


def _get_4_chows_fan(t0: int, t1: int, t2: int, t3: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_get_4_chows_fan": "4つの順子の中の牌から、4組に関する番種を求める" },
      "引数": { "t0〜t3": "各順子の中の牌（昇順に並べて渡す）" },
      "戻り値": { "fan": "番種の添字（無ければ0）" }
    }
    """
    if _is_four_shifted_2(t0, t1, t2, t3) or _is_four_shifted_1(t0, t1, t2, t3):
        return FAN_FOUR_PURE_SHIFTED_CHOWS
    if t0 == t1 == t2 == t3:
        return FAN_QUADRUPLE_CHOW
    return FAN_NONE


def _is_four_shifted_1(r0: int, r1: int, r2: int, r3: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_four_shifted_1": "4つの値が1ずつ増えるか判定する" },
      "引数": { "r0〜r3": "値" },
      "戻り値": { "shifted": "増えるならTrue" }
    }
    """
    return r0 + 1 == r1 and r1 + 1 == r2 and r2 + 1 == r3


def _is_four_shifted_2(r0: int, r1: int, r2: int, r3: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_four_shifted_2": "4つの値が2ずつ増えるか判定する" },
      "引数": { "r0〜r3": "値" },
      "戻り値": { "shifted": "増えるならTrue" }
    }
    """
    return r0 + 2 == r1 and r1 + 2 == r2 and r2 + 2 == r3


def _is_shifted_1(r0: int, r1: int, r2: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_shifted_1": "3つの値が1ずつ増えるか判定する" },
      "引数": { "r0〜r2": "値" },
      "戻り値": { "shifted": "増えるならTrue" }
    }
    """
    return r0 + 1 == r1 and r1 + 1 == r2


def _is_shifted_2(r0: int, r1: int, r2: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_shifted_2": "3つの値が2ずつ増えるか判定する" },
      "引数": { "r0〜r2": "値" },
      "戻り値": { "shifted": "増えるならTrue" }
    }
    """
    return r0 + 2 == r1 and r1 + 2 == r2


def _is_mixed(s0: int, s1: int, s2: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_mixed": "3つの花色がすべて異なるか判定する（三色）" },
      "引数": { "s0〜s2": "花色" },
      "戻り値": { "mixed": "すべて異なるならTrue" }
    }
    """
    return s0 != s1 and s0 != s2 and s1 != s2


def _is_shifted_1_unordered(r0: int, r1: int, r2: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_shifted_1_unordered": "3つの値の順を問わず、1ずつ増える並びになるか判定する" },
      "引数": { "r0〜r2": "値" },
      "戻り値": { "shifted": "いずれかの順で1ずつ増えるならTrue" }
    }
    """
    return (
        _is_shifted_1(r1, r0, r2) or _is_shifted_1(r2, r0, r1) or _is_shifted_1(r0, r1, r2)
        or _is_shifted_1(r2, r1, r0) or _is_shifted_1(r0, r2, r1) or _is_shifted_1(r1, r2, r0)
    )


def _get_3_chows_fan(t0: int, t1: int, t2: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_get_3_chows_fan": "3つの順子の中の牌から、番種を求める（三色、一色）" },
      "引数": { "t0〜t2": "各順子の中の牌" },
      "戻り値": { "fan": "番種の添字（無ければ0）" }
    }
    """
    s0, s1, s2 = tile_suit(t0), tile_suit(t1), tile_suit(t2)
    r0, r1, r2 = tile_rank(t0), tile_rank(t1), tile_rank(t2)
    if _is_mixed(s0, s1, s2):
        if _is_shifted_1_unordered(r1, r0, r2):
            return FAN_MIXED_SHIFTED_CHOWS
        if r0 == r1 == r2:
            return FAN_MIXED_TRIPLE_CHOW
        if (r0, r1, r2) in {(2, 5, 8), (2, 8, 5), (5, 2, 8), (5, 8, 2), (8, 2, 5), (8, 5, 2)}:
            return FAN_MIXED_STRAIGHT
    else:
        if t0 + 3 == t1 and t1 + 3 == t2:
            return FAN_PURE_STRAIGHT
        if _is_shifted_2(t0, t1, t2) or _is_shifted_1(t0, t1, t2):
            return FAN_PURE_SHIFTED_CHOWS
        if t0 == t1 == t2:
            return FAN_PURE_TRIPLE_CHOW
    return FAN_NONE


def _get_2_chows_fan_unordered(t0: int, t1: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_get_2_chows_fan_unordered": "2つの順子の中の牌から、番種を求める（順不同）" },
      "引数": { "t0、t1": "各順子の中の牌" },
      "戻り値": { "fan": "番種の添字（無ければ0）" }
    }
    """
    if not is_suit_equal_quick(t0, t1):
        if is_rank_equal_quick(t0, t1):
            return FAN_MIXED_DOUBLE_CHOW
    else:
        if t0 + 3 == t1 or t1 + 3 == t0:
            return FAN_SHORT_STRAIGHT
        r0, r1 = tile_rank(t0), tile_rank(t1)
        if (r0 == 2 and r1 == 8) or (r0 == 8 and r1 == 2):
            return FAN_TWO_TERMINAL_CHOWS
        if t0 == t1:
            return FAN_PURE_DOUBLE_CHOW
    return FAN_NONE


def _get_4_pungs_fan(t0: int, t1: int, t2: int, t3: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_get_4_pungs_fan": "4つの刻子の中の牌から、番種を求める（四連刻、四節高、大四喜）" },
      "引数": { "t0〜t3": "各刻子の牌（昇順）" },
      "戻り値": { "fan": "番種の添字（無ければ0）" }
    }
    """
    if is_numbered_suit_quick(t0) and t0 + 1 == t1 and t1 + 1 == t2 and t2 + 1 == t3:
        return FAN_FOUR_PURE_SHIFTED_PUNGS
    if t0 == TILE_E and t1 == TILE_S and t2 == TILE_W and t3 == TILE_N:
        return FAN_BIG_FOUR_WINDS
    return FAN_NONE


def _get_3_pungs_fan(t0: int, t1: int, t2: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_get_3_pungs_fan": "3つの刻子の中の牌から、番種を求める（三色同刻、三節高、大三風、大三元）" },
      "引数": { "t0〜t2": "各刻子の牌" },
      "戻り値": { "fan": "番種の添字（無ければ0）" }
    }
    """
    if is_numbered_suit_quick(t0) and is_numbered_suit_quick(t1) and is_numbered_suit_quick(t2):
        s0, s1, s2 = tile_suit(t0), tile_suit(t1), tile_suit(t2)
        r0, r1, r2 = tile_rank(t0), tile_rank(t1), tile_rank(t2)
        if _is_mixed(s0, s1, s2):
            if _is_shifted_1_unordered(r1, r0, r2):
                return FAN_MIXED_SHIFTED_PUNGS
            if r0 == r1 == r2:
                return FAN_TRIPLE_PUNG
        else:
            if t0 + 1 == t1 and t1 + 1 == t2:
                return FAN_PURE_SHIFTED_PUNGS
    else:
        if (
            (t0 == TILE_E and t1 == TILE_S and t2 == TILE_W)
            or (t0 == TILE_E and t1 == TILE_S and t2 == TILE_N)
            or (t0 == TILE_E and t1 == TILE_W and t2 == TILE_N)
            or (t0 == TILE_S and t1 == TILE_W and t2 == TILE_N)
        ):
            return FAN_BIG_THREE_WINDS
        if t0 == TILE_C and t1 == TILE_F and t2 == TILE_P:
            return FAN_BIG_THREE_DRAGONS
    return FAN_NONE


def _get_2_pungs_fan_unordered(t0: int, t1: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_get_2_pungs_fan_unordered": "2つの刻子の中の牌から、番種を求める（双同刻、双箭刻）" },
      "引数": { "t0、t1": "各刻子の牌" },
      "戻り値": { "fan": "番種の添字（無ければ0）" }
    }
    """
    if is_numbered_suit_quick(t0) and is_numbered_suit_quick(t1):
        if is_rank_equal_quick(t0, t1):
            return FAN_DOUBLE_PUNG
    else:
        if is_dragons(t0) and is_dragons(t1):
            return FAN_TWO_DRAGONS_PUNGS
    return FAN_NONE


def _get_1_pung_fan(mid_tile: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_get_1_pung_fan": "1つの刻子から、番種を求める（箭刻、幺九刻）" },
      "引数": { "mid_tile": "刻子の牌" },
      "戻り値": { "fan": "番種の添字（無ければ0）" }
    }
    """
    if is_dragons(mid_tile):
        return FAN_DRAGON_PUNG
    if is_terminal(mid_tile) or is_winds(mid_tile):
        return FAN_PUNG_OF_TERMINALS_OR_HONORS
    return FAN_NONE


def _get_1_chow_extra_fan(tile0: int, tile1: int, tile2: int, tile_extra: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_get_1_chow_extra_fan": "3つの順子に4つ目の牌を加えたときの、追加の番種を求める" },
      "引数": {
        "tile0〜tile2": "3つの順子の中の牌",
        "tile_extra": "4つ目の順子の中の牌"
      },
      "戻り値": { "fan": "追加の番種の添字（無ければ0）" }
    }
    """
    fan0 = _get_2_chows_fan_unordered(tile0, tile_extra)
    fan1 = _get_2_chows_fan_unordered(tile1, tile_extra)
    fan2 = _get_2_chows_fan_unordered(tile2, tile_extra)
    if FAN_PURE_DOUBLE_CHOW in (fan0, fan1, fan2):
        return FAN_PURE_DOUBLE_CHOW
    if FAN_MIXED_DOUBLE_CHOW in (fan0, fan1, fan2):
        return FAN_MIXED_DOUBLE_CHOW
    if FAN_SHORT_STRAIGHT in (fan0, fan1, fan2):
        return FAN_SHORT_STRAIGHT
    if FAN_TWO_TERMINAL_CHOWS in (fan0, fan1, fan2):
        return FAN_TWO_TERMINAL_CHOWS
    return FAN_NONE


def _exclusionary_rule(all_fans: list[int], max_cnt: int, table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_exclusionary_rule": "二盃口系の番種（一般高、喜相逢、連六、老少副）を、上限まで残す（套算の制限）" },
      "引数": {
        "all_fans": "2つの順子の組から得た番種の列",
        "max_cnt": "数えてよい番種の上限",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "四つの番種の数を上限まで減らして設定する" },
      "処理": [
        "番種の数を数える",
        "上限を超えるなら、老少副から順に減らす（同じ番種は1つまで残し、次に2つまで残す）"
      ]
    }
    """
    counts = [0, 0, 0, 0]
    total = 0
    for fan in all_fans:
        if fan != FAN_NONE:
            total += 1
            counts[fan - FAN_PURE_DOUBLE_CHOW] += 1
    limit = 1
    while total > max_cnt and limit >= 0:
        for index in (3, 2, 1, 0):
            if total <= max_cnt:
                break
            while counts[index] > limit and total > max_cnt:
                counts[index] -= 1
                total -= 1
        limit -= 1
    table[FAN_PURE_DOUBLE_CHOW] = counts[0]
    table[FAN_MIXED_DOUBLE_CHOW] = counts[1]
    table[FAN_SHORT_STRAIGHT] = counts[2]
    table[FAN_TWO_TERMINAL_CHOWS] = counts[3]


def _calc_4_chows(mids: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_calc_4_chows": "4つの順子から番種を求める" },
      "引数": {
        "mids": "4つの順子の中の牌（昇順）",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" }
    }
    """
    fan = _get_4_chows_fan(mids[0], mids[1], mids[2], mids[3])
    if fan != FAN_NONE:
        table[fan] = 1
        return
    # 4つの中から3つを選び、残り1つを追加で見る（公式と同じ選び方の順）
    for a, b, c, extra in ((0, 1, 2, 3), (0, 1, 3, 2), (0, 2, 3, 1), (1, 2, 3, 0)):
        fan = _get_3_chows_fan(mids[a], mids[b], mids[c])
        if fan != FAN_NONE:
            table[fan] = 1
            extra_fan = _get_1_chow_extra_fan(mids[a], mids[b], mids[c], mids[extra])
            if extra_fan != FAN_NONE:
                table[extra_fan] = 1
            return
    all_fans = [
        _get_2_chows_fan_unordered(mids[0], mids[1]),
        _get_2_chows_fan_unordered(mids[0], mids[2]),
        _get_2_chows_fan_unordered(mids[0], mids[3]),
        _get_2_chows_fan_unordered(mids[1], mids[2]),
        _get_2_chows_fan_unordered(mids[1], mids[3]),
        _get_2_chows_fan_unordered(mids[2], mids[3]),
    ]
    max_cnt = 3
    if all_fans[0] == FAN_NONE and all_fans[1] == FAN_NONE and all_fans[2] == FAN_NONE:
        max_cnt -= 1
    if all_fans[0] == FAN_NONE and all_fans[3] == FAN_NONE and all_fans[4] == FAN_NONE:
        max_cnt -= 1
    if all_fans[1] == FAN_NONE and all_fans[3] == FAN_NONE and all_fans[5] == FAN_NONE:
        max_cnt -= 1
    if all_fans[2] == FAN_NONE and all_fans[4] == FAN_NONE and all_fans[5] == FAN_NONE:
        max_cnt -= 1
    if max_cnt > 0:
        _exclusionary_rule(all_fans, max_cnt, table)


def _calc_3_chows(mids: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_calc_3_chows": "3つの順子から番種を求める" },
      "引数": {
        "mids": "3つの順子の中の牌（昇順）",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" }
    }
    """
    fan = _get_3_chows_fan(mids[0], mids[1], mids[2])
    if fan != FAN_NONE:
        table[fan] = 1
        return
    all_fans = [
        _get_2_chows_fan_unordered(mids[0], mids[1]),
        _get_2_chows_fan_unordered(mids[0], mids[2]),
        _get_2_chows_fan_unordered(mids[1], mids[2]),
    ]
    _exclusionary_rule(all_fans, 2, table)


def _calc_2_chows_unordered(mids: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_calc_2_chows_unordered": "2つの順子から番種を求める（順不同）" },
      "引数": {
        "mids": "2つの順子の中の牌",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種の数を1つ増やす" }
    }
    """
    fan = _get_2_chows_fan_unordered(mids[0], mids[1])
    if fan != FAN_NONE:
        table[fan] += 1


def _calc_kongs(pungs: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_calc_kongs": "刻子と槓の並びから、槓・暗刻・幺九刻などの番種を求める" },
      "引数": {
        "pungs": "刻子と槓の面子（明副露の印が付いていれば明刻）",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" },
      "処理": [
        "明槓、暗槓、暗刻（明副露でない刻子）の数を数える",
        "槓の数ごとに、暗刻と槓の組み合わせの番種を設定する",
        "4組すべて刻子なら全対刻を設定する",
        "各刻子の幺九・箭の番種を加える"
      ]
    }
    """
    melded_kong = 0
    concealed_kong = 0
    concealed_pung = 0
    for pack in pungs:
        if is_pack_melded(pack):
            if pack_type_of(pack) == PACK_TYPE_KONG:
                melded_kong += 1
        else:
            if pack_type_of(pack) == PACK_TYPE_KONG:
                concealed_kong += 1
            else:
                concealed_pung += 1
    kong_cnt = melded_kong + concealed_kong
    if kong_cnt == 0:
        if concealed_pung == 2:
            table[FAN_TWO_CONCEALED_PUNGS] = 1
        elif concealed_pung == 3:
            table[FAN_THREE_CONCEALED_PUNGS] = 1
        elif concealed_pung == 4:
            table[FAN_FOUR_CONCEALED_PUNGS] = 1
    elif kong_cnt == 1:
        if melded_kong == 1:
            table[FAN_MELDED_KONG] = 1
            if concealed_pung == 2:
                table[FAN_TWO_CONCEALED_PUNGS] = 1
            elif concealed_pung == 3:
                table[FAN_THREE_CONCEALED_PUNGS] = 1
        else:
            table[FAN_CONCEALED_KONG] = 1
            if concealed_pung == 1:
                table[FAN_TWO_CONCEALED_PUNGS] = 1
            elif concealed_pung == 2:
                table[FAN_THREE_CONCEALED_PUNGS] = 1
            elif concealed_pung == 3:
                table[FAN_FOUR_CONCEALED_PUNGS] = 1
    elif kong_cnt == 2:
        if concealed_kong == 0:
            table[FAN_TWO_MELDED_KONGS] = 1
            if concealed_pung == 2:
                table[FAN_TWO_CONCEALED_PUNGS] = 1
        elif concealed_kong == 1:
            table[FAN_CONCEALED_KONG_AND_MELDED_KONG] = 1
            if concealed_pung == 1:
                table[FAN_TWO_CONCEALED_PUNGS] = 1
            elif concealed_pung == 2:
                table[FAN_THREE_CONCEALED_PUNGS] = 1
        elif concealed_kong == 2:
            table[FAN_TWO_CONCEALED_KONGS] = 1
            if concealed_pung == 1:
                table[FAN_THREE_CONCEALED_PUNGS] = 1
            elif concealed_pung == 2:
                table[FAN_FOUR_CONCEALED_PUNGS] = 1
    elif kong_cnt == 3:
        table[FAN_THREE_KONGS] = 1
        if concealed_kong == 1:
            if concealed_pung > 0:
                table[FAN_TWO_CONCEALED_PUNGS] = 1
        elif concealed_kong == 2:
            if concealed_pung == 0:
                table[FAN_TWO_CONCEALED_PUNGS] = 1
            else:
                table[FAN_THREE_CONCEALED_PUNGS] = 1
        elif concealed_kong == 3:
            if concealed_pung == 0:
                table[FAN_THREE_CONCEALED_PUNGS] = 1
            else:
                table[FAN_FOUR_CONCEALED_PUNGS] = 1
    elif kong_cnt == 4:
        table[FAN_FOUR_KONGS] = 1
        if concealed_kong == 2:
            table[FAN_TWO_CONCEALED_PUNGS] = 1
        elif concealed_kong == 3:
            table[FAN_THREE_CONCEALED_PUNGS] = 1
        elif concealed_kong == 4:
            table[FAN_FOUR_CONCEALED_PUNGS] = 1
    if len(pungs) == 4:
        if table[FAN_FOUR_KONGS] == 0 and table[FAN_FOUR_CONCEALED_PUNGS] == 0:
            table[FAN_ALL_PUNGS] = 1
    for pack in pungs:
        fan = _get_1_pung_fan(pack_tile_of(pack))
        if fan != FAN_NONE:
            table[fan] += 1


def _calc_4_pungs(mids: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_calc_4_pungs": "4つの刻子から番種を求める" },
      "引数": {
        "mids": "4つの刻子の牌（昇順）",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" }
    }
    """
    fan = _get_4_pungs_fan(mids[0], mids[1], mids[2], mids[3])
    if fan != FAN_NONE:
        table[fan] = 1
        return
    has_fan = False
    free_index = -1
    for indices, free in (((0, 1, 2), 3), ((0, 1, 3), 2), ((0, 2, 3), 1), ((1, 2, 3), 0)):
        fan = _get_3_pungs_fan(mids[indices[0]], mids[indices[1]], mids[indices[2]])
        if fan != FAN_NONE:
            table[fan] = 1
            free_index = free
            has_fan = True
            break
    if has_fan:
        # 残りの1つと、外れた刻子の組み合わせで、最初に当たる番種を1つ加える
        for index in range(4):
            if index == free_index:
                continue
            fan = _get_2_pungs_fan_unordered(mids[index], mids[free_index])
            if fan != FAN_NONE:
                table[fan] += 1
                break
        return
    for a, b in ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)):
        fan = _get_2_pungs_fan_unordered(mids[a], mids[b])
        if fan != FAN_NONE:
            table[fan] += 1


def _calc_3_pungs(mids: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_calc_3_pungs": "3つの刻子から番種を求める" },
      "引数": {
        "mids": "3つの刻子の牌（昇順）",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" }
    }
    """
    fan = _get_3_pungs_fan(mids[0], mids[1], mids[2])
    if fan != FAN_NONE:
        table[fan] = 1
        return
    for a, b in ((0, 1), (0, 2), (1, 2)):
        fan = _get_2_pungs_fan_unordered(mids[a], mids[b])
        if fan != FAN_NONE:
            table[fan] += 1


def _calc_2_pungs_unordered(mids: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_calc_2_pungs_unordered": "2つの刻子から番種を求める（順不同）" },
      "引数": {
        "mids": "2つの刻子の牌",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種の数を1つ増やす" }
    }
    """
    fan = _get_2_pungs_fan_unordered(mids[0], mids[1])
    if fan != FAN_NONE:
        table[fan] += 1


# ---- 特殊な形の判定 ----


def _is_nine_gates(standing13: list[int]) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_nine_gates": "門前13枚が九蓮宝燈の形（1112345678999 ＋ 任意の1枚）か判定する" },
      "引数": { "standing13": "門前の立牌13枚" },
      "戻り値": { "nine_gates": "九蓮宝燈の形ならTrue" }
    }
    """
    counts = map_tiles(standing13)
    for base in (0x11, 0x21, 0x31):
        if counts[base] == 3 and counts[base + 8] == 3 and all(counts[t] == 1 for t in range(base + 1, base + 8)):
            return True
    return False


def _is_pure_terminal_chows(chows: list[int], pair: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_pure_terminal_chows": "一色双龍会の形か判定する（雀頭は5、4つの順子は123と789が各2組）" },
      "引数": {
        "chows": "4つの順子",
        "pair": "雀頭"
      },
      "戻り値": { "result": "一色双龍会ならTrue" }
    }
    """
    if tile_rank(pack_tile_of(pair)) != 5:
        return False
    pair_suit = tile_suit(pack_tile_of(pair))
    low = 0
    high = 0
    for chow in chows:
        if tile_suit(pack_tile_of(chow)) != pair_suit:
            return False
        rank = tile_rank(pack_tile_of(chow))
        if rank == 2:
            low += 1
        elif rank == 8:
            high += 1
        else:
            return False
    return low == 2 and high == 2


def _is_three_suited_terminal_chows(chows: list[int], pair: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_three_suited_terminal_chows": "三色双龍会の形か判定する（雀頭は5、123と789が3色で揃う）" },
      "引数": {
        "chows": "4つの順子",
        "pair": "雀頭"
      },
      "戻り値": { "result": "三色双龍会ならTrue" }
    }
    """
    if tile_rank(pack_tile_of(pair)) != 5:
        return False
    low = [0, 0, 0, 0]
    high = [0, 0, 0, 0]
    pair_suit = tile_suit(pack_tile_of(pair))
    for chow in chows:
        suit = tile_suit(pack_tile_of(chow))
        if suit == pair_suit:
            return False
        rank = tile_rank(pack_tile_of(chow))
        if rank == 2:
            low[suit] += 1
        elif rank == 8:
            high[suit] += 1
        else:
            return False
    if pair_suit == 1:
        return bool(low[2] and low[3] and high[2] and high[3])
    if pair_suit == 2:
        return bool(low[1] and low[3] and high[1] and high[3])
    if pair_suit == 3:
        return bool(low[1] and low[2] and high[1] and high[2])
    return False


# ---- 和了の仕方・雀頭・牌の性質による調整 ----


def _adjust_by_self_drawn(packs: list[int], fixed_cnt: int, self_drawn: bool, table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_self_drawn": "自摸・ロンと副露の有無から、門前清・不求人・全求人・自摸を設定する" },
      "引数": {
        "packs": "分解の5面子（先頭の fixed_cnt 組が副露）",
        "fixed_cnt": "副露の面子数",
        "self_drawn": "自摸ならTrue",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" }
    }
    """
    melded = sum(1 for pack in packs[:fixed_cnt] if is_pack_melded(pack))
    if melded == 0:
        table[FAN_FULLY_CONCEALED_HAND if self_drawn else FAN_CONCEALED_HAND] = 1
    elif melded == 4:
        table[FAN_SELF_DRAWN if self_drawn else FAN_MELDED_HAND] = 1
    elif self_drawn:
        table[FAN_SELF_DRAWN] = 1


def _adjust_by_pair_tile(pair_tile: int, chow_cnt: int, table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_pair_tile": "雀頭と順子の数から、平和・小三元・小四喜を設定する" },
      "引数": {
        "pair_tile": "雀頭の牌",
        "chow_cnt": "順子の数",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定または取り消す" }
    }
    """
    if chow_cnt == 4:
        if is_numbered_suit_quick(pair_tile):
            table[FAN_ALL_CHOWS] = 1
        return
    if table[FAN_TWO_DRAGONS_PUNGS]:
        if is_dragons(pair_tile):
            table[FAN_LITTLE_THREE_DRAGONS] = 1
            table[FAN_TWO_DRAGONS_PUNGS] = 0
        return
    if table[FAN_BIG_THREE_WINDS]:
        if is_winds(pair_tile):
            table[FAN_LITTLE_FOUR_WINDS] = 1
            table[FAN_BIG_THREE_WINDS] = 0
        return


def _adjust_by_suits(tiles: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_suits": "花色の使い方から、無字・缺一門・混一色・清一色・五門齐を設定する" },
      "引数": {
        "tiles": "和了形の全ての牌",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" },
      "補足": [ "花色の使用を1ビットずつ記録する（1万、2索、3筒、4字の順）" ]
    }
    """
    suit_flag = 0
    for tile in tiles:
        suit_flag |= 1 << tile_suit(tile)
    if not (suit_flag & 0xF1):
        table[FAN_NO_HONORS] = 1
    if not (suit_flag & 0xE3):
        table[FAN_ONE_VOIDED_SUIT] += 1
    if not (suit_flag & 0xE5):
        table[FAN_ONE_VOIDED_SUIT] += 1
    if not (suit_flag & 0xE9):
        table[FAN_ONE_VOIDED_SUIT] += 1
    if table[FAN_ONE_VOIDED_SUIT] == 2:
        table[FAN_ONE_VOIDED_SUIT] = 0
        table[FAN_HALF_FLUSH if suit_flag & 0xF1 else FAN_FULL_FLUSH] = 1
    if suit_flag == 0x1E:
        if any(is_winds(t) for t in tiles) and any(is_dragons(t) for t in tiles):
            table[FAN_ALL_TYPES] = 1


def _adjust_by_rank_range(tiles: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_rank_range": "数牌の番号の範囲から、小于五・大于五・全小・全大・全中を設定する" },
      "引数": {
        "tiles": "和了形の全ての牌",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" },
      "補足": [ "字牌が1枚でもあれば何も設定しない" ]
    }
    """
    rank_flag = 0
    for tile in tiles:
        if not is_numbered_suit_quick(tile):
            return
        rank_flag |= 1 << tile_rank(tile)
    if not (rank_flag & 0xFFE1):
        table[FAN_LOWER_FOUR if rank_flag & 0x0010 else FAN_LOWER_TILES] = 1
        return
    if not (rank_flag & 0xFC3F):
        table[FAN_UPPER_FOUR if rank_flag & 0x0040 else FAN_UPPER_TILES] = 1
        return
    if not (rank_flag & 0xFF8F):
        table[FAN_MIDDLE_TILES] = 1


def _adjust_by_packs_traits(packs: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_packs_traits": "面子の構成から、断幺・全帯五・全双刻・全帯幺を設定する" },
      "引数": {
        "packs": "分解の5面子（雀頭を含む）",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" }
    }
    """
    terminal = 0
    honor = 0
    five = 0
    even = 0
    for pack in packs:
        tile = pack_tile_of(pack)
        if is_numbered_suit_quick(tile):
            rank = tile_rank(tile)
            if pack_type_of(pack) == PACK_TYPE_CHOW:
                if rank in (2, 8):
                    terminal += 1
                elif rank in (4, 5, 6):
                    five += 1
            else:
                if rank in (1, 9):
                    terminal += 1
                elif rank == 5:
                    five += 1
                elif rank in (2, 4, 6, 8):
                    even += 1
        else:
            honor += 1
    if terminal + honor == 5:
        table[FAN_OUTSIDE_HAND] = 1
        return
    if five == 5:
        table[FAN_ALL_FIVE] = 1
        return
    if even == 5:
        table[FAN_ALL_EVEN_PUNGS] = 1


def _adjust_by_tiles_traits(tiles: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_tiles_traits": "牌の種類の性質から、断幺・推不倒・緑一色・字一色・清幺九・混幺九を設定する" },
      "引数": {
        "tiles": "和了形の全ての牌",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" }
    }
    """
    if not any(is_terminal_or_honor(t) for t in tiles):
        table[FAN_ALL_SIMPLES] = 1
    if all(is_reversible(t) for t in tiles):
        table[FAN_REVERSIBLE_TILES] = 1
    if all(is_green(t) for t in tiles):
        table[FAN_ALL_GREEN] = 1
    if table[FAN_ALL_SIMPLES] != 0:
        return
    if all(is_honor(t) for t in tiles):
        table[FAN_ALL_HONORS] = 1
        return
    if all(is_terminal(t) for t in tiles):
        table[FAN_ALL_TERMINALS] = 1
        return
    if all(is_terminal_or_honor(t) for t in tiles):
        table[FAN_ALL_TERMINALS_AND_HONORS] = 1


def _adjust_by_tiles_hog(tiles: list[int], table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_tiles_hog": "同じ牌を4枚持つ数から、四帰一を設定する" },
      "引数": {
        "tiles": "和了形の全ての牌（槓の分は多く含まれる）",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "四帰一の数を設定する（8ビットで扱う）" },
      "補足": [ "標準の和了は14枚。それより多い枚数は槓の数と同じ" ]
    }
    """
    kong_cnt = len(tiles) - 14
    counts = map_tiles(tiles)
    four_cnt = sum(1 for count in counts if count == 4)
    table[FAN_TILE_HOG] = (four_cnt - kong_cnt) % 256


def _adjust_by_waiting_form(concealed: list[int], standing: list[int], win_tile: int, table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_waiting_form": "和了の牌が、どの面子の何待ちだったかから、辺張・嵌張・単騎を設定する" },
      "引数": {
        "concealed": "和了の時の門前の面子（副露を除く。雀頭を含む）",
        "standing": "立牌の列（和了牌を含まない）",
        "win_tile": "和了牌",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "辺張・嵌張・単騎のいずれかを設定する" },
      "処理": [
        "明刻子・槓があれば何もしない",
        "听牌の牌が1種類だけのときだけ、待ちの形を判定する",
        "七対子の听牌も、門前13枚の場合に含める"
      ]
    }
    """
    if table[FAN_MELDED_HAND] or table[FAN_FOUR_KONGS]:
        return
    waiting_ok, waiting = is_basic_form_wait(standing)
    if not waiting_ok:
        return
    if len(concealed) == 5:
        seven_ok, seven = is_seven_pairs_wait(standing)
        if seven_ok:
            waiting = [a or b for a, b in zip(waiting, seven)]
    if sum(1 for flag in waiting if flag) != 1:
        return
    pos_flag = 0
    for pack in concealed:
        kind = pack_type_of(pack)
        tile = pack_tile_of(pack)
        if kind == PACK_TYPE_CHOW:
            if tile == win_tile:
                pos_flag |= 0x02  # 嵌張
            elif tile + 1 == win_tile or tile - 1 == win_tile:
                pos_flag |= 0x01  # 辺張
        elif kind == PACK_TYPE_PAIR:
            if tile == win_tile:
                pos_flag |= 0x04  # 単騎
    if pos_flag & 0x01:
        table[FAN_EDGE_WAIT] = 1
    elif pos_flag & 0x02:
        table[FAN_CLOSED_WAIT] = 1
    elif pos_flag & 0x04:
        table[FAN_SINGLE_WAIT] = 1


def _adjust_fan_table(table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_fan_table": "重複して数えない番種の組み合わせを整理する（上位の役に含まれる下位の役を取り消す）" },
      "引数": { "table": "番種の表（書き換える）" },
      "副作用": { "table": "取り消す番種を 0 にし、必要な番種を加減する" },
      "補足": [
        "公式の adjust_fan_table の規則を、同じ順序で適用する",
        "STRICT_98_RULE（厳格な98規則）は公式でも無効のため、移植していない"
      ]
    }
    """
    t = table
    if t[FAN_BIG_FOUR_WINDS]:
        t[FAN_BIG_THREE_WINDS] = 0
        t[FAN_ALL_PUNGS] = 0
        t[FAN_PUNG_OF_TERMINALS_OR_HONORS] = 0
    if t[FAN_BIG_THREE_DRAGONS]:
        t[FAN_TWO_DRAGONS_PUNGS] = 0
        t[FAN_DRAGON_PUNG] = 0
    if t[FAN_ALL_GREEN]:
        t[FAN_HALF_FLUSH] = 0
        t[FAN_ONE_VOIDED_SUIT] = 0
    if t[FAN_NINE_GATES]:
        t[FAN_FULL_FLUSH] = 0
        t[FAN_CONCEALED_HAND] = 0
        t[FAN_PUNG_OF_TERMINALS_OR_HONORS] -= 1
        t[FAN_ONE_VOIDED_SUIT] = 0
        t[FAN_NO_HONORS] = 0
        if t[FAN_FULLY_CONCEALED_HAND]:
            t[FAN_FULLY_CONCEALED_HAND] = 0
            t[FAN_SELF_DRAWN] = 1
    if t[FAN_FOUR_KONGS]:
        t[FAN_SINGLE_WAIT] = 0
    if t[FAN_SEVEN_SHIFTED_PAIRS]:
        t[FAN_SEVEN_PAIRS] = 0
        t[FAN_FULL_FLUSH] = 0
        t[FAN_CONCEALED_HAND] = 0
        t[FAN_ONE_VOIDED_SUIT] = 0
        t[FAN_NO_HONORS] = 0
    if t[FAN_THIRTEEN_ORPHANS]:
        t[FAN_ALL_TYPES] = 0
        t[FAN_CONCEALED_HAND] = 0
        t[FAN_SINGLE_WAIT] = 0
    if t[FAN_ALL_TERMINALS]:
        t[FAN_ALL_TERMINALS_AND_HONORS] = 0
        t[FAN_ALL_PUNGS] = 0
        t[FAN_OUTSIDE_HAND] = 0
        t[FAN_PUNG_OF_TERMINALS_OR_HONORS] = 0
        t[FAN_NO_HONORS] = 0
        t[FAN_DOUBLE_PUNG] = 0  # 通行計法では双同刻を数えない
    if t[FAN_LITTLE_FOUR_WINDS]:
        t[FAN_BIG_THREE_WINDS] = 0
        t[FAN_PUNG_OF_TERMINALS_OR_HONORS] = 0
    if t[FAN_LITTLE_THREE_DRAGONS]:
        t[FAN_TWO_DRAGONS_PUNGS] = 0
        t[FAN_DRAGON_PUNG] = 0
    if t[FAN_ALL_HONORS]:
        t[FAN_ALL_TERMINALS_AND_HONORS] = 0
        t[FAN_ALL_PUNGS] = 0
        t[FAN_OUTSIDE_HAND] = 0
        t[FAN_PUNG_OF_TERMINALS_OR_HONORS] = 0
        t[FAN_ONE_VOIDED_SUIT] = 0
    if t[FAN_FOUR_CONCEALED_PUNGS]:
        t[FAN_ALL_PUNGS] = 0
        t[FAN_CONCEALED_HAND] = 0
        if t[FAN_FULLY_CONCEALED_HAND]:
            t[FAN_FULLY_CONCEALED_HAND] = 0
            t[FAN_SELF_DRAWN] = 1
    if t[FAN_PURE_TERMINAL_CHOWS]:
        t[FAN_SEVEN_PAIRS] = 0
        t[FAN_FULL_FLUSH] = 0
        t[FAN_ALL_CHOWS] = 0
        t[FAN_PURE_DOUBLE_CHOW] = 0
        t[FAN_TWO_TERMINAL_CHOWS] = 0
        t[FAN_ONE_VOIDED_SUIT] = 0
        t[FAN_NO_HONORS] = 0
    if t[FAN_QUADRUPLE_CHOW]:
        t[FAN_PURE_SHIFTED_PUNGS] = 0
        t[FAN_TILE_HOG] = 0
        t[FAN_PURE_DOUBLE_CHOW] = 0
    if t[FAN_FOUR_PURE_SHIFTED_PUNGS]:
        t[FAN_PURE_TRIPLE_CHOW] = 0
        t[FAN_ALL_PUNGS] = 0
    if t[FAN_FOUR_PURE_SHIFTED_CHOWS]:
        t[FAN_PURE_SHIFTED_CHOWS] = 0
        t[FAN_TWO_TERMINAL_CHOWS] = 0
        t[FAN_SHORT_STRAIGHT] = 0
    if t[FAN_ALL_TERMINALS_AND_HONORS]:
        t[FAN_ALL_PUNGS] = 0
        t[FAN_OUTSIDE_HAND] = 0
        t[FAN_PUNG_OF_TERMINALS_OR_HONORS] = 0
    if t[FAN_SEVEN_PAIRS]:
        t[FAN_CONCEALED_HAND] = 0
        t[FAN_SINGLE_WAIT] = 0
    if t[FAN_GREATER_HONORS_AND_KNITTED_TILES]:
        t[FAN_ALL_TYPES] = 0
        t[FAN_CONCEALED_HAND] = 0
    if t[FAN_ALL_EVEN_PUNGS]:
        t[FAN_ALL_PUNGS] = 0
        t[FAN_ALL_SIMPLES] = 0
        t[FAN_NO_HONORS] = 0
    if t[FAN_FULL_FLUSH]:
        t[FAN_ONE_VOIDED_SUIT] = 0
        t[FAN_NO_HONORS] = 0
    if t[FAN_PURE_TRIPLE_CHOW]:
        t[FAN_PURE_SHIFTED_PUNGS] = 0
        t[FAN_PURE_DOUBLE_CHOW] = 0
    if t[FAN_PURE_SHIFTED_PUNGS]:
        t[FAN_PURE_TRIPLE_CHOW] = 0
    if t[FAN_UPPER_TILES]:
        t[FAN_UPPER_FOUR] = 0
        t[FAN_NO_HONORS] = 0
    if t[FAN_MIDDLE_TILES]:
        t[FAN_ALL_SIMPLES] = 0
        t[FAN_NO_HONORS] = 0
    if t[FAN_LOWER_TILES]:
        t[FAN_LOWER_FOUR] = 0
        t[FAN_NO_HONORS] = 0
    if t[FAN_THREE_SUITED_TERMINAL_CHOWS]:
        t[FAN_ALL_CHOWS] = 0
        t[FAN_NO_HONORS] = 0
        t[FAN_MIXED_DOUBLE_CHOW] = 0
        t[FAN_TWO_TERMINAL_CHOWS] = 0
    if t[FAN_ALL_FIVE]:
        t[FAN_ALL_SIMPLES] = 0
        t[FAN_NO_HONORS] = 0
    if t[FAN_LESSER_HONORS_AND_KNITTED_TILES]:
        t[FAN_ALL_TYPES] = 0
        t[FAN_CONCEALED_HAND] = 0
    if t[FAN_UPPER_FOUR]:
        t[FAN_NO_HONORS] = 0
    if t[FAN_LOWER_FOUR]:
        t[FAN_NO_HONORS] = 0
    if t[FAN_BIG_THREE_WINDS]:
        if not t[FAN_ALL_HONORS] and not t[FAN_ALL_TERMINALS_AND_HONORS]:
            t[FAN_PUNG_OF_TERMINALS_OR_HONORS] -= 3
    if t[FAN_REVERSIBLE_TILES]:
        t[FAN_ONE_VOIDED_SUIT] = 0
    if t[FAN_LAST_TILE_DRAW]:
        t[FAN_SELF_DRAWN] = 0
    if t[FAN_OUT_WITH_REPLACEMENT_TILE]:
        t[FAN_SELF_DRAWN] = 0
    if t[FAN_ROBBING_THE_KONG]:
        t[FAN_LAST_TILE] = 0
    if t[FAN_TWO_CONCEALED_KONGS]:
        t[FAN_CONCEALED_KONG] = 0
    if t[FAN_HALF_FLUSH]:
        t[FAN_ONE_VOIDED_SUIT] = 0
    if t[FAN_MELDED_HAND]:
        t[FAN_SINGLE_WAIT] = 0
    if t[FAN_TWO_DRAGONS_PUNGS]:
        t[FAN_DRAGON_PUNG] = 0
    if t[FAN_FULLY_CONCEALED_HAND]:
        t[FAN_SELF_DRAWN] = 0
    if t[FAN_TWO_MELDED_KONGS]:
        t[FAN_MELDED_KONG] = 0
    if t[FAN_ALL_CHOWS]:
        t[FAN_NO_HONORS] = 0
    if t[FAN_ALL_SIMPLES]:
        t[FAN_NO_HONORS] = 0


def _adjust_by_winds(tile: int, prevalent_wind: int, seat_wind: int, table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_winds": "刻子の風牌が、圏風・門風に当たるかから、圏風刻・門風刻を設定する" },
      "引数": {
        "tile": "刻子の風牌",
        "prevalent_wind": "圏風（WIND_*）",
        "seat_wind": "門風（WIND_*）",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "圏風刻・門風刻を設定し、幺九刻を取り消す" },
      "補足": [ "大三風・小四喜・混幺九・字一色の場合は、幺九刻を取り消さない（公式と同じ）" ]
    }
    """
    deducted = bool(
        table[FAN_BIG_THREE_WINDS] or table[FAN_ALL_TERMINALS_AND_HONORS]
        or table[FAN_ALL_HONORS] or table[FAN_LITTLE_FOUR_WINDS]
    )
    delta = tile - _WIND_TILE_BASE
    if delta == prevalent_wind:
        table[FAN_PREVALENT_WIND] = 1
        if not deducted:
            table[FAN_PUNG_OF_TERMINALS_OR_HONORS] -= 1
    if delta == seat_wind:
        table[FAN_SEAT_WIND] = 1
        if seat_wind != prevalent_wind and not deducted:
            table[FAN_PUNG_OF_TERMINALS_OR_HONORS] -= 1


def _adjust_by_win_flag(win_flag: int, table: list[int]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_adjust_by_win_flag": "和了の標記（絶張、海底、槓、自摸）から番種を設定する" },
      "引数": {
        "win_flag": "和了の標記（WIN_FLAG_*）",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" }
    }
    """
    if win_flag & WIN_FLAG_4TH_TILE:
        table[FAN_LAST_TILE] = 1
    if win_flag & WIN_FLAG_WALL_LAST:
        table[FAN_LAST_TILE_DRAW if win_flag & WIN_FLAG_SELF_DRAWN else FAN_LAST_TILE_CLAIM] = 1
    if win_flag & WIN_FLAG_ABOUT_KONG:
        table[FAN_OUT_WITH_REPLACEMENT_TILE if win_flag & WIN_FLAG_SELF_DRAWN else FAN_ROBBING_THE_KONG] = 1
    if win_flag & WIN_FLAG_SELF_DRAWN:
        table[FAN_SELF_DRAWN] = 1


# ---- 基本形・組合龍・特殊形 ----


def _calc_basic_form(
    packs: list[int],
    fixed_packs: list[int],
    standing: list[int],
    win_tile: int,
    win_flag: int,
    prevalent_wind: int,
    seat_wind: int,
    table: list[int],
) -> None:
    """
    JSON-like comment
    {
      "責務": { "_calc_basic_form": "4面子1雀頭の分解1通りについて、番種を数えて番種の表に入れる" },
      "引数": {
        "packs": "分解の5要素（副露の面子を先頭に、続いて面子、末尾が雀頭）",
        "fixed_packs": "副露の面子",
        "standing": "立牌（副露を除く）",
        "win_tile": "和了牌",
        "win_flag": "和了の標記",
        "prevalent_wind": "圏風",
        "seat_wind": "門風",
        "table": "番種の表（書き換える）"
      },
      "副作用": { "table": "番種を設定する" },
      "処理": [
        "面子を順子・刻子・雀頭に分ける（不正な形なら何もしない）",
        "和了の標記と、ロンの際の明刻の扱いを反映する",
        "順子と刻子の組み合わせから番種を求める",
        "九蓮宝燈、副露・雀頭・牌の性質・花色・数の範囲の調整を行う",
        "待ちの形（辺張・嵌張・単騎）と圏風・門風を反映する",
        "番種が1つも無ければ無番和を設定する"
      ]
    }
    """
    fixed_cnt = len(fixed_packs)
    pair_pack = 0
    chows = []
    pungs = []
    for pack in packs:
        kind = pack_type_of(pack)
        if kind == PACK_TYPE_CHOW:
            chows.append(pack)
        elif kind in (PACK_TYPE_PUNG, PACK_TYPE_KONG):
            pungs.append(pack)
        elif kind == PACK_TYPE_PAIR:
            pair_pack = pack
    if pair_pack == 0 or len(chows) + len(pungs) != 4:
        return

    _adjust_by_win_flag(win_flag, table)
    # ロンの際、和了牌を含む刻子を明刻として扱う（公式の規則）
    if not (win_flag & WIN_FLAG_SELF_DRAWN):
        if not any(
            not is_pack_melded(chow) and win_tile in (pack_tile_of(chow) - 1, pack_tile_of(chow), pack_tile_of(chow) + 1)
            for chow in chows
        ):
            pungs = [
                pack | (1 << 12) if pack_tile_of(pack) == win_tile and not is_pack_melded(pack) else pack
                for pack in pungs
            ]
    if pungs:
        _calc_kongs(pungs, table)

    chow_cnt = len(chows)
    if chow_cnt == 4:
        if _is_three_suited_terminal_chows(chows, pair_pack):
            table[FAN_THREE_SUITED_TERMINAL_CHOWS] = 1
        elif _is_pure_terminal_chows(chows, pair_pack):
            table[FAN_PURE_TERMINAL_CHOWS] = 1
        else:
            _calc_4_chows(sorted(pack_tile_of(c) for c in chows), table)
    elif chow_cnt == 3:
        _calc_3_chows(sorted(pack_tile_of(c) for c in chows), table)
    elif chow_cnt == 2:
        _calc_2_chows_unordered([pack_tile_of(c) for c in chows], table)
        _calc_2_pungs_unordered([pack_tile_of(p) for p in pungs], table)
    elif chow_cnt == 1:
        _calc_3_pungs(sorted(pack_tile_of(p) for p in pungs), table)
    elif chow_cnt == 0:
        _calc_4_pungs(sorted(pack_tile_of(p) for p in pungs), table)

    heaven = (win_flag & (WIN_FLAG_INIT | WIN_FLAG_SELF_DRAWN)) == (WIN_FLAG_INIT | WIN_FLAG_SELF_DRAWN)
    if not heaven and len(standing) == 13 and _is_nine_gates(standing):
        table[FAN_NINE_GATES] = 1

    _adjust_by_self_drawn(packs, fixed_cnt, bool(win_flag & WIN_FLAG_SELF_DRAWN), table)
    _adjust_by_pair_tile(pack_tile_of(pair_pack), chow_cnt, table)
    _adjust_by_packs_traits(packs, table)

    tiles = list(standing) + packs_to_tiles(packs[:fixed_cnt]) + [win_tile]
    _adjust_by_suits(tiles, table)
    _adjust_by_tiles_traits(tiles, table)
    _adjust_by_rank_range(tiles, table)
    _adjust_by_tiles_hog(tiles, table)
    if not heaven:
        _adjust_by_waiting_form(packs[fixed_cnt:], standing, win_tile, table)

    _adjust_fan_table(table)
    if table[FAN_BIG_FOUR_WINDS] == 0:
        for pack in pungs:
            tile = pack_tile_of(pack)
            if is_winds(tile):
                _adjust_by_winds(tile, prevalent_wind, seat_wind, table)
    if not any(table):
        table[FAN_CHICKEN_HAND] = 1


def _calc_knitted_straight(
    fixed_packs: list[int],
    standing: list[int],
    win_tile: int,
    win_flag: int,
    prevalent_wind: int,
    seat_wind: int,
    table: list[int],
) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_calc_knitted_straight": "組合龍（3色の連番を組み、残りを面子と雀頭にする形）を判定し、番種を設定する" },
      "引数": {
        "fixed_packs": "副露の面子（0または1組）",
        "standing": "立牌（副露を除く）",
        "win_tile": "和了牌",
        "win_flag": "和了の標記",
        "prevalent_wind": "圏風",
        "seat_wind": "門風",
        "table": "番種の表（書き換える）"
      },
      "戻り値": { "found": "組合龍なら True" },
      "副作用": { "table": "組合龍に関する番種を設定する" },
      "処理": [
        "副露は1組まで対象にする",
        "6種の組合龍のうち、立牌と和了牌が含むものを探す",
        "残りを1面子と雀頭に分解し、分解が1通りなら番種を設定する"
      ]
    }
    """
    fixed_cnt = len(fixed_packs)
    if fixed_cnt > 1:
        return False
    counts = map_tiles(standing)
    counts[win_tile] += 1
    matched = None
    for seq in STANDARD_KNITTED_STRAIGHT:
        if all(counts[t] > 0 for t in seq):
            matched = seq
            break
    if matched is None:
        return False
    for t in matched:
        counts[t] -= 1
    work = [0, 0, 0, 0, 0]
    if fixed_cnt == 1:
        work[3] = fixed_packs[0]
    result = divide_counts(counts, fixed_cnt + 3, work)
    if len(result) != 1:
        return False
    packs = result[0]

    table[FAN_KNITTED_STRAIGHT] = 1
    if pack_type_of(packs[3]) == PACK_TYPE_CHOW:
        if is_numbered_suit_quick(pack_tile_of(packs[4])):
            table[FAN_ALL_CHOWS] = 1
    else:
        _calc_kongs([packs[3]], table)
    _adjust_by_win_flag(win_flag, table)
    if fixed_cnt == 0 or (pack_type_of(packs[3]) == PACK_TYPE_KONG and not is_pack_melded(packs[3])):
        table[FAN_FULLY_CONCEALED_HAND if win_flag & WIN_FLAG_SELF_DRAWN else FAN_CONCEALED_HAND] = 1

    tiles = list(matched) + packs_to_tiles(packs[3:5])
    _adjust_by_suits(tiles, table)
    _adjust_by_tiles_hog(tiles, table)
    if win_tile not in matched:
        if fixed_cnt == 0:
            counts[win_tile] -= 1
            _adjust_by_waiting_form(packs[3:5], table_to_tiles(counts), win_tile, table)
        else:
            table[FAN_SINGLE_WAIT] = 1
    _adjust_fan_table(table)
    tile = pack_tile_of(packs[3])
    if is_winds(tile):
        _adjust_by_winds(tile, prevalent_wind, seat_wind, table)
    return True


def _is_thirteen_orphans(tiles14: list[int]) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_thirteen_orphans": "十三幺の形（幺九牌と字牌の13種を全て含み、1種が対子）か判定する" },
      "引数": { "tiles14": "和了形の14枚（昇順）" },
      "戻り値": { "result": "十三幺なら True" }
    }
    """
    return all(is_terminal_or_honor(t) for t in tiles14) and _includes(tiles14, list(STANDARD_THIRTEEN_ORPHANS))


def _calc_honors_and_knitted(tiles14: list[int], table: list[int]) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_calc_honors_and_knitted": "七星不靠・全不靠（字牌と組合龍の数牌の形）を判定し、番種を設定する" },
      "引数": {
        "tiles14": "和了形の14枚（昇順）",
        "table": "番種の表（書き換える）"
      },
      "戻り値": { "found": "該当すれば True" },
      "副作用": { "table": "七星不靠・全不靠・組合龍を設定する" }
    }
    """
    honor_begin = next((i for i, t in enumerate(tiles14) if is_honor(t)), len(tiles14))
    numbered = tiles14[:honor_begin]
    honors = tiles14[honor_begin:]
    if len(numbered) > 9 or len(numbered) < 7:
        return False
    if not any(_includes(list(seq), numbered) for seq in STANDARD_KNITTED_STRAIGHT):
        return False
    if len(numbered) == 7 and tiles14[7:14] == list(STANDARD_THIRTEEN_ORPHANS[6:13]):
        table[FAN_GREATER_HONORS_AND_KNITTED_TILES] = 1
        return True
    if _includes(list(STANDARD_THIRTEEN_ORPHANS[6:]), honors):
        table[FAN_LESSER_HONORS_AND_KNITTED_TILES] = 1
        if len(numbered) == 9:
            table[FAN_KNITTED_STRAIGHT] = 1
        return True
    return False


def _calc_special_form(tiles14: list[int], win_flag: int, table: list[int]) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_calc_special_form": "七対子・連七対・十三幺・七星不靠・全不靠の形なら番種を設定する" },
      "引数": {
        "tiles14": "和了形の14枚（昇順）",
        "win_flag": "和了の標記",
        "table": "番種の表（書き換える）"
      },
      "戻り値": { "found": "特殊形なら True" },
      "副作用": { "table": "特殊形の番種を設定する" }
    }
    """
    if all(tiles14[2 * i] == tiles14[2 * i + 1] for i in range(7)):
        if is_numbered_suit_quick(tiles14[0]) and all(tiles14[2 * i] + 1 == tiles14[2 * i + 2] for i in range(6)):
            table[FAN_SEVEN_SHIFTED_PAIRS] = 1
            _adjust_by_tiles_traits(tiles14, table)
        else:
            table[FAN_SEVEN_PAIRS] = 1
            _adjust_by_suits(tiles14, table)
            _adjust_by_tiles_traits(tiles14, table)
            _adjust_by_rank_range(tiles14, table)
            _adjust_by_tiles_hog(tiles14, table)
    elif _is_thirteen_orphans(tiles14):
        table[FAN_THIRTEEN_ORPHANS] = 1
    elif _calc_honors_and_knitted(tiles14, table):
        pass
    else:
        return False
    _adjust_by_win_flag(win_flag, table)
    _adjust_fan_table(table)
    return True


# ---- 入口 ----


def _count_win_tile_in_fixed(fixed_packs: list[int], win_tile: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "_count_win_tile_in_fixed": "副露の面子の中に、和了牌が何枚あるかを数える" },
      "引数": {
        "fixed_packs": "副露の面子",
        "win_tile": "和了牌"
      },
      "戻り値": { "count": "枚数" }
    }
    """
    counts = [0] * TILE_TABLE_SIZE
    for pack in fixed_packs:
        tile = pack_tile_of(pack)
        kind = pack_type_of(pack)
        if kind == PACK_TYPE_CHOW:
            counts[tile - 1] += 1
            counts[tile] += 1
            counts[tile + 1] += 1
        elif kind == PACK_TYPE_PUNG:
            counts[tile] += 3
        elif kind == PACK_TYPE_KONG:
            counts[tile] += 4
    return counts[win_tile]


def calculate_fan(
    fixed_packs: list[int],
    standing: list[int],
    win_tile: int,
    *,
    win_flag: int = WIN_FLAG_SELF_DRAWN,
    flower_count: int = 0,
    prevalent_wind: int = WIND_EAST,
    seat_wind: int = WIND_EAST,
) -> FanResult:
    """
    JSON-like comment
    {
      "責務": { "calculate_fan": "和了形の翻数と番種の内訳を求める（公式 calculate_fan の移植）" },
      "引数": {
        "fixed_packs": "副露の面子（暗槓を含む。明副露の印は offer で示す）",
        "standing": "立牌（副露を除く。副露が n 組なら 13 - 3n 枚）",
        "win_tile": "和了牌（立牌とは別に数える）",
        "win_flag": "和了の標記（WIN_FLAG_*）。既定は自摸",
        "flower_count": "花牌の数",
        "prevalent_wind": "圏風（WIND_*）",
        "seat_wind": "門風（WIND_*）"
      },
      "戻り値": { "result": "翻数（花牌を含む）と番種の内訳を持つ FanResult" },
      "エラー": {
        "WRONG_TILES_COUNT": "立牌と副露の合計が13枚でない、または副露が4組を超える",
        "TILE_COUNT_GREATER_THAN_4": "同じ牌が5枚以上ある",
        "NOT_WIN": "どの和了形にもならない"
      },
      "処理": [
        "入力の枚数と、同じ牌の枚数を検査する",
        "和了の標記を、絶張・槓の状態に合わせて整える",
        "門前なら特殊形（七対・十三幺など）と組合龍を判定する",
        "特殊形が無いか、七対子なら、基本形の全ての分解の最大番種を採る",
        "花牌を加える"
      ]
    }
    """
    if len(fixed_packs) > 4 or not standing or len(fixed_packs) * 3 + len(standing) != 13:
        raise FanError("WRONG_TILES_COUNT", "立牌と副露の枚数が合わない")
    # 知らない牌の符号は、添字に使う前に弾く（範囲外の添字で壊れないようにする）
    valid_tiles = set(ALL_TILES)
    pack_tiles = packs_to_tiles(fixed_packs)
    if win_tile not in valid_tiles or any(tile not in valid_tiles for tile in list(standing) + pack_tiles):
        raise FanError("INVALID_TILE", "知らない牌の符号がある")
    counts = map_tiles(pack_tiles + list(standing))
    counts[win_tile] += 1
    if any(count > 4 for count in counts):
        raise FanError("TILE_COUNT_GREATER_THAN_4", "同じ牌が5枚以上ある")

    flag = win_flag
    fixed_cnt = len(fixed_packs)
    contains_win = win_tile in standing
    if contains_win:
        flag &= ~WIN_FLAG_4TH_TILE
    win_in_fixed = _count_win_tile_in_fixed(fixed_packs, win_tile)
    if win_in_fixed == 3:
        flag |= WIN_FLAG_4TH_TILE
    if flag & WIN_FLAG_ABOUT_KONG:
        if flag & WIN_FLAG_SELF_DRAWN:
            if not any(pack_type_of(p) == PACK_TYPE_KONG for p in fixed_packs):
                flag &= ~WIN_FLAG_ABOUT_KONG
        else:
            if win_in_fixed > 0 or contains_win:
                flag &= ~WIN_FLAG_ABOUT_KONG

    sorted14 = sorted(list(standing) + [win_tile])
    best_fan = 0
    selected: list[int] | None = None
    special = _new_table()
    if fixed_cnt == 0:
        if _calc_knitted_straight(fixed_packs, standing, win_tile, flag, prevalent_wind, seat_wind, special):
            best_fan = _fan_value(special)
            selected = special
        elif _calc_special_form(sorted14, flag, special):
            best_fan = _fan_value(special)
            selected = special
    elif fixed_cnt == 1:
        if _calc_knitted_straight(fixed_packs, standing, win_tile, flag, prevalent_wind, seat_wind, special):
            best_fan = _fan_value(special)
            selected = special

    if selected is None or special[FAN_SEVEN_PAIRS] == 1:
        for division in divide_win_hand(sorted14, list(fixed_packs)):
            table = _new_table()
            _calc_basic_form(division, list(fixed_packs), list(standing), win_tile, flag, prevalent_wind, seat_wind, table)
            fan = _fan_value(table)
            if fan > best_fan:
                best_fan = fan
                selected = table

    if selected is None:
        raise FanError("NOT_WIN", "和了の形になっていない")
    table = list(selected)
    table[FAN_FLOWER_TILES] = flower_count
    return FanResult(points=best_fan + flower_count, table=tuple(table))
