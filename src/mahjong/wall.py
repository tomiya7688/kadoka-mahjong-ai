"""シードから牌山（136枚）を作る。

同じシードからは、いつも同じ並びの牌山を作る。対局ごとに独立した乱数生成器を使う。
"""


from mahjong.rng import SplitMix64
from mahjong.tiles import KIND_COUNT

# 1種類あたりの枚数
COPIES_PER_KIND = 4

# 牌山の総数（34種 × 4枚）
WALL_SIZE = KIND_COUNT * COPIES_PER_KIND

# 王牌の枚数（山の最後の14枚。山からは引かず、ドラ表示牌などに使う）
DEAD_WALL_SIZE = 14

# 赤ドラ（赤い5）の種類。5m・5p・5s の各1枚
RED_FIVE_KINDS = (4, 13, 22)
# 赤い5の牌の番号（種類の番号とは別に、山の中で区別する）
RED_TILE_BASE = 34
# 赤い5の牌の番号から、種類の番号への対応
RED_TILE_KIND = {RED_TILE_BASE + i: kind for i, kind in enumerate(RED_FIVE_KINDS)}


# JSON-like comment
# {
#   "責務": { "tile_kind": "山の牌の番号から、種類の番号（0〜33）を求める" },
#   "引数": { "tile": "山の牌の番号（0〜36）" },
#   "戻り値": { "kind": "牌の種類の番号（赤い5は通常の5と同じ種類）" }
# }
def tile_kind(tile: int) -> int:
    return RED_TILE_KIND.get(tile, tile)


# JSON-like comment
# {
#   "責務": { "is_red_tile": "山の牌の番号が赤い5かを判定する" },
#   "引数": { "tile": "山の牌の番号" },
#   "戻り値": { "red": "赤い5なら真" }
# }
def is_red_tile(tile: int) -> bool:
    return tile in RED_TILE_KIND


# JSON-like comment
# {
#   "責務": { "build_wall": "同じ種類4枚ずつの136枚を、シードに従って並べ替えた牌山を作る" },
#   "処理": ["34種類を4枚ずつ並べる", "対局専用の乱数生成器をシードで作る", "乱数生成器で並べ替える"],
#   "引数": {
#     "seed": "並べ替えに使う整数のシード",
#     "red_fives": "真なら5m・5p・5sの1枚目を赤い5にする（偽なら赤い牌を作らない）"
#   },
#   "戻り値": { "wall": "牌の番号の列。0〜33は種類、34〜36は赤い5（5m・5p・5s）。先頭から順に引く" },
#   "副作用": { "乱数生成器": "引数のシードから新しく作るため、共有の状態は変えない" },
#   "補足": ["各種類の4枚のうち1枚を赤い5にする（5m・5p・5s のみ）。赤い5は種類としては通常の5と同じ"]
# }
def build_wall(seed: int, red_fives: bool = True) -> tuple[int, ...]:
    # 同じ種類を4枚ずつ並べ、5m・5p・5s の1枚目を赤い5にする
    tiles = [kind for kind in range(KIND_COUNT) for _ in range(COPIES_PER_KIND)]
    # 赤い5を使わない設定なら、赤い牌は作らない
    for index, kind in enumerate(RED_FIVE_KINDS if red_fives else ()):
        tiles[tiles.index(kind)] = RED_TILE_BASE + index
    # 対局ごとの乱数生成器で、共有の乱数に頼らず並べ替える
    # 後ろから Fisher-Yates で並べ替える（Rust 側と同じ手順）
    rng = SplitMix64(seed)
    for index in range(len(tiles) - 1, 0, -1):
        other = rng.randbelow(index + 1)
        tiles[index], tiles[other] = tiles[other], tiles[index]
    return tuple(tiles)
