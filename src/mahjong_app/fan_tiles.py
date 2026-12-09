"""中国標準麻雀の牌・面子の表現と、手牌の分解・听牌判定（公式実装の移植）。

出典: ailab-pku/Chinese-Standard-Mahjong（MIT）の mahjong-algorithm（tile.h、shanten.cpp、standard_tiles.h、
fan_calculator.cpp の分解部分）。許諾文は third_party/chinese-standard-mahjong/fan_calculator.h を参照。

牌の表現（公式と同じ）:
- 牌は1バイトの整数。上位4bitが花色（1=万、2=索、3=筒、4=字、5=花）、下位4bitが番号。
- 1万=0x11〜9万=0x19、1索=0x21〜9索=0x29、1筒=0x31〜9筒=0x39、字牌 E=0x41 S=0x42 W=0x43 N=0x44 C=0x45 F=0x46 P=0x47。
- 面子（pack）は整数: offer<<12 | type<<8 | tile。type は 1=順子、2=刻子、3=槓、4=雀頭。offer が0以外なら明副露。
- 牌の数え表は 72 要素（牌の値を添字にする）。
"""

from __future__ import annotations

from collections import Counter

# 牌の定数（公式の tile_value_t と同じ値）
TILE_1m, TILE_9m = 0x11, 0x19
TILE_1s, TILE_9s = 0x21, 0x29
TILE_1p, TILE_9p = 0x31, 0x39
TILE_E, TILE_S, TILE_W, TILE_N = 0x41, 0x42, 0x43, 0x44
TILE_C, TILE_F, TILE_P = 0x45, 0x46, 0x47

# 牌の数え表の大きさ（公式の TILE_TABLE_SIZE）
TILE_TABLE_SIZE = 0x48

# 面子の種類（公式の PACK_TYPE_*）
PACK_TYPE_CHOW = 1
PACK_TYPE_PUNG = 2
PACK_TYPE_KONG = 3
PACK_TYPE_PAIR = 4

# 全34種の牌（公式の all_tiles。数牌を万・索・筒の順、続いて字牌）
ALL_TILES: tuple[int, ...] = tuple(range(0x11, 0x1A)) + tuple(range(0x21, 0x2A)) + tuple(range(0x31, 0x3A)) + tuple(range(0x41, 0x48))

# 十三幺の13種（公式の standard_thirteen_orphans。値の昇順）
STANDARD_THIRTEEN_ORPHANS: tuple[int, ...] = (
    TILE_1m, TILE_9m, TILE_1s, TILE_9s, TILE_1p, TILE_9p,
    TILE_E, TILE_S, TILE_W, TILE_N, TILE_C, TILE_F, TILE_P,
)

# 組合龍の6種（公式の standard_knitted_straight）。各行は昇順の9牌
STANDARD_KNITTED_STRAIGHT: tuple[tuple[int, ...], ...] = (
    (0x11, 0x14, 0x17, 0x22, 0x25, 0x28, 0x33, 0x36, 0x39),
    (0x11, 0x14, 0x17, 0x23, 0x26, 0x29, 0x32, 0x35, 0x38),
    (0x12, 0x15, 0x18, 0x21, 0x24, 0x27, 0x33, 0x36, 0x39),
    (0x12, 0x15, 0x18, 0x23, 0x26, 0x29, 0x31, 0x34, 0x37),
    (0x13, 0x16, 0x19, 0x21, 0x24, 0x27, 0x32, 0x35, 0x38),
    (0x13, 0x16, 0x19, 0x22, 0x25, 0x28, 0x31, 0x34, 0x37),
)

# 緑一色の構成牌（2索・3索・4索・6索・8索・発）のビット表（公式の is_green の魔数と同じ）
_GREEN_MASK = 0x0020000000AE0000
# 推不倒の構成牌（245689索・12345789筒・白）のビット表（公式の is_reversible の魔数と同じ）
_REVERSIBLE_MASK = 0x0040019F01BA0000

# 和了の標記（公式の WIN_FLAG_*）
WIN_FLAG_DISCARD = 0
WIN_FLAG_SELF_DRAWN = 1
WIN_FLAG_4TH_TILE = 2
WIN_FLAG_ABOUT_KONG = 4
WIN_FLAG_WALL_LAST = 8
WIN_FLAG_INIT = 16


def make_pack(offer: int, pack_type: int, tile: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "make_pack": "面子の整数表現を作る" },
      "引数": {
        "offer": "副露の区分（0=暗、0以外=明）",
        "pack_type": "面子の種類（PACK_TYPE_*）",
        "tile": "面子の基準の牌（順子は中の牌）"
      },
      "戻り値": { "pack": "面子の整数" }
    }
    """
    return (offer << 12) | (pack_type << 8) | tile


def pack_type_of(pack: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "pack_type_of": "面子の種類を取り出す" },
      "引数": { "pack": "面子の整数" },
      "戻り値": { "pack_type": "面子の種類（PACK_TYPE_*）" }
    }
    """
    return (pack >> 8) & 0xF


def pack_tile_of(pack: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "pack_tile_of": "面子の基準の牌を取り出す" },
      "引数": { "pack": "面子の整数" },
      "戻り値": { "tile": "基準の牌（順子は中の牌）" }
    }
    """
    return pack & 0xFF


def is_pack_melded(pack: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_pack_melded": "面子が明副露かを判定する" },
      "引数": { "pack": "面子の整数" },
      "戻り値": { "melded": "offer が0以外ならTrue" }
    }
    """
    return (pack & 0x3000) != 0


def tile_suit(tile: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "tile_suit": "牌の花色（1万、2索、3筒、4字）を返す" },
      "引数": { "tile": "牌" },
      "戻り値": { "suit": "花色" }
    }
    """
    return (tile >> 4) & 0xF


def tile_rank(tile: int) -> int:
    """
    JSON-like comment
    {
      "責務": { "tile_rank": "牌の番号（数牌は1〜9、字牌は0x1〜0x7の値）を返す" },
      "引数": { "tile": "牌" },
      "戻り値": { "rank": "下位4bit" }
    }
    """
    return tile & 0xF


def is_green(tile: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_green": "緑一色の構成牌か判定する" },
      "引数": { "tile": "牌" },
      "戻り値": { "green": "構成牌ならTrue" },
      "補足": [ "公式と同じビットの魔数で判定する" ]
    }
    """
    if tile < TILE_1m:
        return False
    return bool((_GREEN_MASK >> (tile - TILE_1m)) & 1)


def is_reversible(tile: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_reversible": "推不倒の構成牌か判定する" },
      "引数": { "tile": "牌" },
      "戻り値": { "reversible": "構成牌ならTrue" }
    }
    """
    if tile < TILE_1m:
        return False
    return bool((_REVERSIBLE_MASK >> (tile - TILE_1m)) & 1)


def is_terminal(tile: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_terminal": "数牌の幺九（1と9）か判定する" },
      "引数": { "tile": "牌" },
      "戻り値": { "terminal": "幺九ならTrue" }
    }
    """
    return (tile & 0xC7) == 1


def is_winds(tile: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_winds": "風牌（東南西北）か判定する" },
      "引数": { "tile": "牌" },
      "戻り値": { "winds": "風牌ならTrue" }
    }
    """
    return 0x40 < tile < 0x45


def is_dragons(tile: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_dragons": "三元牌（中発白）か判定する" },
      "引数": { "tile": "牌" },
      "戻り値": { "dragons": "三元牌ならTrue" }
    }
    """
    return 0x44 < tile < 0x48


def is_honor(tile: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_honor": "字牌か判定する" },
      "引数": { "tile": "牌" },
      "戻り値": { "honor": "字牌ならTrue" }
    }
    """
    return 0x40 < tile < 0x48


def is_numbered_suit(tile: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_numbered_suit": "数牌（万索筒の1〜9）か判定する" },
      "引数": { "tile": "牌" },
      "戻り値": { "numbered": "数牌ならTrue" }
    }
    """
    if tile < 0x1A:
        return tile > 0x10
    if tile < 0x2A:
        return tile > 0x20
    if tile < 0x3A:
        return tile > 0x30
    return False


def is_numbered_suit_quick(tile: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_numbered_suit_quick": "数牌かを、ビット演算で素早く判定する" },
      "引数": { "tile": "牌" },
      "戻り値": { "numbered": "数牌ならTrue" },
      "補足": [ "数牌は上位2bitが0。字牌（0x4x）と花牌（0x5x）は判定に入らない" ]
    }
    """
    return (tile & 0xC0) == 0


def is_terminal_or_honor(tile: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_terminal_or_honor": "幺九牌か字牌か判定する" },
      "引数": { "tile": "牌" },
      "戻り値": { "result": "幺九牌か字牌ならTrue" }
    }
    """
    return is_terminal(tile) or is_honor(tile)


def is_suit_equal_quick(tile0: int, tile1: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_suit_equal_quick": "2牌の花色が同じか判定する" },
      "引数": { "tile0": "牌1", "tile1": "牌2" },
      "戻り値": { "equal": "同じ花色ならTrue" }
    }
    """
    return (tile0 & 0xF0) == (tile1 & 0xF0)


def is_rank_equal_quick(tile0: int, tile1: int) -> bool:
    """
    JSON-like comment
    {
      "責務": { "is_rank_equal_quick": "2牌の番号が同じか判定する（花色は問わない、字牌は含めない）" },
      "引数": { "tile0": "牌1", "tile1": "牌2" },
      "戻り値": { "equal": "同じ番号ならTrue" },
      "補足": [ "0xCFのマスクで花色の4bit目を除く。字牌は0x4xのままなので数牌と区別される" ]
    }
    """
    return (tile0 & 0xCF) == (tile1 & 0xCF)


def map_tiles(tiles: list[int] | tuple[int, ...]) -> list[int]:
    """
    JSON-like comment
    {
      "責務": { "map_tiles": "牌の列から、牌ごとの枚数の表（72要素）を作る" },
      "引数": { "tiles": "牌の列" },
      "戻り値": { "counts": "牌の値を添字にした枚数の表" }
    }
    """
    counts = [0] * TILE_TABLE_SIZE
    for tile in tiles:
        counts[tile] += 1
    return counts


def packs_to_tiles(packs: list[int] | tuple[int, ...]) -> list[int]:
    """
    JSON-like comment
    {
      "責務": { "packs_to_tiles": "面子の列を、構成する牌の列にする" },
      "引数": { "packs": "面子の列" },
      "戻り値": { "tiles": "面子が表す牌の列（順子は3牌、刻子は3牌、槓は4牌、雀頭は2牌）" }
    }
    """
    tiles: list[int] = []
    for pack in packs:
        tile = pack_tile_of(pack)
        kind = pack_type_of(pack)
        if kind == PACK_TYPE_CHOW:
            tiles += [tile - 1, tile, tile + 1]
        elif kind == PACK_TYPE_PUNG:
            tiles += [tile] * 3
        elif kind == PACK_TYPE_KONG:
            tiles += [tile] * 4
        elif kind == PACK_TYPE_PAIR:
            tiles += [tile] * 2
    return tiles


def table_to_tiles(counts: list[int]) -> list[int]:
    """
    JSON-like comment
    {
      "責務": { "table_to_tiles": "枚数の表を、牌の列に戻す" },
      "引数": { "counts": "牌の値を添字にした枚数の表" },
      "戻り値": { "tiles": "牌の列（ALL_TILESの順）" }
    }
    """
    tiles: list[int] = []
    for tile in ALL_TILES:
        tiles += [tile] * counts[tile]
    return tiles


def is_basic_form_wait(standing: list[int]) -> tuple[bool, list[bool]]:
    """
    JSON-like comment
    {
      "責務": { "is_basic_form_wait": "基本形（4面子1雀頭）の听牌か判定し、听牌の牌を求める" },
      "引数": { "standing": "立牌の列（副露を除く。13枚、10枚、7枚、4枚、1枚のいずれか）" },
      "戻り値": {
        "waiting": "听牌ならTrue",
        "table": "听牌の牌を True にした 72 要素の表"
      }
    }
    処理:
      - 枚数の表を作り、再帰で面子と搭子の組み合わせを試す
    """
    counts = map_tiles(standing)
    table = [False] * TILE_TABLE_SIZE
    ok = _basic_wait_recursive(counts, len(standing), table)
    return ok, table


def _basic_wait_1(counts: list[int], table: list[bool] | None) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_basic_wait_1": "残り1枚の形が単騎の听牌か判定する" },
      "引数": {
        "counts": "残りの枚数の表（書き換えて戻す）",
        "table": "听牌の牌を記録する表。Noneなら最初の1つで止める"
      },
      "戻り値": { "waiting": "単騎で听牌ならTrue" }
    }
    """
    for tile in ALL_TILES:
        if counts[tile] != 1:
            continue
        counts[tile] = 0
        if not any(counts):
            counts[tile] = 1
            if table is not None:
                table[tile] = True
            return True
        counts[tile] = 1
    return False


def _basic_wait_2(counts: list[int], table: list[bool] | None) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_basic_wait_2": "残り2枚（搭子と対子）の形から听牌の牌を求める" },
      "引数": {
        "counts": "残りの枚数の表（参照のみ）",
        "table": "听牌の牌を記録する表。Noneなら最初の1つで止める"
      },
      "戻り値": { "waiting": "听牌ならTrue" },
      "補足": [ "対子の双碰（対倒）、両面・辺張、嵌張を扱う" ]
    }
    """
    ret = False
    for tile in ALL_TILES:
        if counts[tile] < 1:
            continue
        if counts[tile] > 1:
            if table is not None:
                table[tile] = True
                ret = True
                continue
            return True
        if is_numbered_suit_quick(tile):
            rank = tile_rank(tile)
            # 両面・辺張（隣の牌を持つ）
            if rank > 1 and counts[tile - 1]:
                if table is not None:
                    if rank < 9:
                        table[tile + 1] = True
                    if rank > 2:
                        table[tile - 2] = True
                    ret = True
                    continue
                return True
            # 嵌張（1つ空けた牌を持つ）
            if rank > 2 and counts[tile - 2]:
                if table is not None:
                    table[tile - 1] = True
                    ret = True
                    continue
                return True
    return ret


def _basic_wait_4(counts: list[int], table: list[bool] | None) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_basic_wait_4": "残り4枚（雀頭候補＋搭子）から听牌を求める" },
      "引数": {
        "counts": "残りの枚数の表（書き換えて戻す）",
        "table": "听牌の牌を記録する表。Noneなら最初の1つで止める"
      },
      "戻り値": { "waiting": "听牌ならTrue" }
    }
    """
    ret = False
    for tile in ALL_TILES:
        if counts[tile] < 2:
            continue
        counts[tile] -= 2
        if _basic_wait_2(counts, table):
            ret = True
        counts[tile] += 2
        if ret and table is None:
            return True
    return ret


def _basic_wait_recursive(counts: list[int], left: int, table: list[bool] | None) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_basic_wait_recursive": "面子を1つずつ抜きながら、残りの形の听牌を求める" },
      "引数": {
        "counts": "残りの枚数の表（書き換えて戻す）",
        "left": "残りの枚数",
        "table": "听牌の牌を記録する表。Noneなら最初の1つで止める"
      },
      "戻り値": { "waiting": "听牌ならTrue" }
    }
    """
    if left == 1:
        return _basic_wait_1(counts, table)
    ret = False
    if left == 4:
        ret = _basic_wait_4(counts, table)
        if ret and table is None:
            return True
    for tile in ALL_TILES:
        if counts[tile] < 1:
            continue
        if counts[tile] > 2:
            counts[tile] -= 3
            if _basic_wait_recursive(counts, left - 3, table):
                ret = True
            counts[tile] += 3
            if ret and table is None:
                return True
        if is_numbered_suit(tile) and tile_rank(tile) < 8 and counts[tile + 1] and counts[tile + 2]:
            counts[tile] -= 1
            counts[tile + 1] -= 1
            counts[tile + 2] -= 1
            if _basic_wait_recursive(counts, left - 3, table):
                ret = True
            counts[tile] += 1
            counts[tile + 1] += 1
            counts[tile + 2] += 1
            if ret and table is None:
                return True
    return ret


def is_seven_pairs_wait(standing: list[int]) -> tuple[bool, list[bool]]:
    """
    JSON-like comment
    {
      "責務": { "is_seven_pairs_wait": "七対子の听牌か判定し、听牌の牌を求める" },
      "引数": { "standing": "門前の立牌13枚" },
      "戻り値": {
        "waiting": "七対子で听牌ならTrue",
        "table": "听牌の牌を True にした 72 要素の表"
      }
    }
    """
    pair_count = 0
    counts = [0] * TILE_TABLE_SIZE
    for tile in standing:
        counts[tile] += 1
        if counts[tile] == 2:
            pair_count += 1
            counts[tile] = 0
    table = [count != 0 for count in counts]
    return pair_count == 6, table


def _includes(outer: list[int], inner: list[int]) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_includes": "内側の列が、外側の列に多重集合として含まれるか判定する（std::includes 相当）" },
      "引数": {
        "outer": "外側の列",
        "inner": "内側の列"
      },
      "戻り値": { "included": "含まれるならTrue" }
    }
    """
    available = Counter(outer)
    needed = Counter(inner)
    return all(available[key] >= count for key, count in needed.items())


def _divide_tail_add(fixed_cnt: int, work: list[int], result: list[list[int]]) -> None:
    """
    JSON-like comment
    {
      "責務": { "_divide_tail_add": "完成した分解を、重複が無ければ結果に加える" },
      "引数": {
        "fixed_cnt": "副露の面子数",
        "work": "作業中の5要素の分解（末尾が雀頭）",
        "result": "分解の結果（書き換える）"
      },
      "戻り値": { "none": "なし" },
      "副作用": { "result": "重複しない分解を追加する" }
    }
    """
    temp = list(work)
    temp[fixed_cnt:4] = sorted(temp[fixed_cnt:4])
    for done in result:
        if done[fixed_cnt:4] == temp[fixed_cnt:4]:
            return
    result.append(temp)


def _divide_tail(counts: list[int], fixed_cnt: int, work: list[int], result: list[list[int]]) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_divide_tail": "残りの牌を雀頭1組にできるか調べ、できれば分解を記録する" },
      "引数": {
        "counts": "残りの枚数の表（書き換えて戻す）",
        "fixed_cnt": "副露の面子数",
        "work": "作業中の分解（書き換える）",
        "result": "分解の結果（書き換える）"
      },
      "戻り値": { "found": "分解が1つ以上見つかったならTrue" }
    }
    """
    for tile in ALL_TILES:
        if counts[tile] < 2:
            continue
        counts[tile] -= 2
        if not any(counts):
            counts[tile] += 2
            work[4] = make_pack(0, PACK_TYPE_PAIR, tile)
            _divide_tail_add(fixed_cnt, work, result)
            return True
        counts[tile] += 2
    return False


def _is_division_branch_exist(fixed_cnt: int, step: int, work: list[int], result: list[list[int]]) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_is_division_branch_exist": "今の面子の組が、既に見つかった分解に含まれるか判定する（枝刈り）" },
      "引数": {
        "fixed_cnt": "副露の面子数",
        "step": "今まで決めた面子数（作業中の分解の先頭から）",
        "work": "作業中の分解",
        "result": "既に見つかった分解"
      },
      "戻り値": { "exists": "含まれるならTrue" }
    }
    """
    if not result or step < 3:
        return False
    current = sorted(work[fixed_cnt:fixed_cnt + step])
    return any(_includes(done[fixed_cnt:4], current) for done in result)


def _divide_recursive(counts: list[int], fixed_cnt: int, step: int, work: list[int], result: list[list[int]]) -> bool:
    """
    JSON-like comment
    {
      "責務": { "_divide_recursive": "残りの牌を、刻子・順子で面子に分ける全ての組み合わせを求める" },
      "引数": {
        "counts": "残りの枚数の表（書き換えて戻す）",
        "fixed_cnt": "副露の面子数（先頭の何枚目から作るか）",
        "step": "今まで作った面子数",
        "work": "作業中の分解（書き換える）",
        "result": "分解の結果（書き換える）"
      },
      "戻り値": { "found": "分解が1つ以上見つかったならTrue" }
    }
    """
    idx = step + fixed_cnt
    if idx == 4:
        return _divide_tail(counts, fixed_cnt, work, result)
    ret = False
    for tile in ALL_TILES:
        if counts[tile] < 1:
            continue
        if counts[tile] > 2:
            work[idx] = make_pack(0, PACK_TYPE_PUNG, tile)
            if not _is_division_branch_exist(fixed_cnt, step + 1, work, result):
                counts[tile] -= 3
                if _divide_recursive(counts, fixed_cnt, step + 1, work, result):
                    ret = True
                counts[tile] += 3
        if is_numbered_suit(tile) and tile_rank(tile) < 8 and counts[tile + 1] and counts[tile + 2]:
            work[idx] = make_pack(0, PACK_TYPE_CHOW, tile + 1)
            if not _is_division_branch_exist(fixed_cnt, step + 1, work, result):
                counts[tile] -= 1
                counts[tile + 1] -= 1
                counts[tile + 2] -= 1
                if _divide_recursive(counts, fixed_cnt, step + 1, work, result):
                    ret = True
                counts[tile] += 1
                counts[tile + 1] += 1
                counts[tile + 2] += 1
    return ret


def divide_win_hand(standing: list[int], fixed_packs: list[int]) -> list[list[int]]:
    """
    JSON-like comment
    {
      "責務": { "divide_win_hand": "和了形の手牌を、4面子1雀頭の全ての分解にする" },
      "引数": {
        "standing": "立牌と和了牌を昇順に並べた列（副露の面子数に応じた枚数）",
        "fixed_packs": "副露の面子の列（先頭に置く）"
      },
      "戻り値": { "divisions": "分解の列。各分解は5要素（副露、面子、末尾が雀頭）" },
      "補足": [
        "公式と同じ探索順で重複を除く。分解の数は公式の上限（20）を超えない想定"
      ]
    }
    """
    fixed_cnt = len(fixed_packs)
    standing_cnt = 14 - fixed_cnt * 3
    counts = map_tiles(standing[:standing_cnt])
    work = list(fixed_packs) + [0] * (5 - fixed_cnt)
    result: list[list[int]] = []
    _divide_recursive(counts, fixed_cnt, 0, work, result)
    return result


def divide_counts(counts: list[int], fixed_cnt: int, work: list[int]) -> list[list[int]]:
    """
    JSON-like comment
    {
      "責務": { "divide_counts": "枚数の表の残りを、指定の位置から面子と雀頭に分解する（組合龍の判定で使う）" },
      "引数": {
        "counts": "残りの枚数の表（呼び出し後も元に戻る）",
        "fixed_cnt": "分解を始める作業中の位置（公式の fixed_cnt に相当）",
        "work": "作業中の5要素の分解（先頭に既に置いた面子を含む）"
      },
      "戻り値": { "divisions": "分解の列" }
    }
    """
    result: list[list[int]] = []
    _divide_recursive(counts, fixed_cnt, 0, work, result)
    return result
