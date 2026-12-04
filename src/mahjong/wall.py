"""シードから牌山（136枚）を作る。

同じシードからは、いつも同じ並びの牌山を作る。対局ごとに独立した乱数生成器を使う。
"""

import random

from mahjong.tiles import KIND_COUNT

# 1種類あたりの枚数
COPIES_PER_KIND = 4

# 牌山の総数（34種 × 4枚）
WALL_SIZE = KIND_COUNT * COPIES_PER_KIND

# 王牌の枚数（山の最後の14枚。山からは引かず、ドラ表示牌などに使う）
DEAD_WALL_SIZE = 14


# JSON-like comment
# {
#   "責務": { "build_wall": "同じ種類4枚ずつの136枚を、シードに従って並べ替えた牌山を作る" },
#   "処理": ["34種類を4枚ずつ並べる", "対局専用の乱数生成器をシードで作る", "乱数生成器で並べ替える"],
#   "引数": { "seed": "並べ替えに使う整数のシード" },
#   "戻り値": { "wall": "牌の種類の番号（0〜33）の列。先頭から順に引く" },
#   "副作用": { "乱数生成器": "引数のシードから新しく作るため、共有の状態は変えない" },
#   "補足": ["赤ドラは未対応。赤ドラの扱いは採用ルールの未決定事項とする"]
# }
def build_wall(seed: int) -> tuple[int, ...]:
    # 同じ種類を4枚ずつ並べる（赤ドラは含めない）
    tiles = [kind for kind in range(KIND_COUNT) for _ in range(COPIES_PER_KIND)]
    # 対局ごとの乱数生成器で、共有の乱数に頼らず並べ替える
    rng = random.Random(seed)
    rng.shuffle(tiles)
    return tuple(tiles)
