"""Rust の核（mahjong_native）と Python の参照実装の差分検証。

設計: docs/features/native-core.md、ADR-0014。
mahjong_native が入っていなければ飛ばす。CI では MAHJONG_REQUIRE_NATIVE_CORE=1 で、飛ばさず失敗にする。
"""

import os

import pytest

from mahjong.agari import is_agari as py_is_agari
from mahjong.rng import SplitMix64
from mahjong.wall import build_wall as py_build_wall

try:
    import mahjong_native
except ImportError:  # 核が無い環境では飛ばす（CI では必須）
    mahjong_native = None

REQUIRE = os.environ.get("MAHJONG_REQUIRE_NATIVE_CORE") == "1"
pytestmark = pytest.mark.skipif(
    mahjong_native is None and not REQUIRE,
    reason="mahjong_native が入っていない（maturin でビルドする）",
)

# 差分検証に使うシードの数
SEED_COUNT = 300


def test_native_is_present_when_required():
    # CI では、核が入っていないこと自体を失敗にする
    if REQUIRE:
        assert mahjong_native is not None


@pytest.mark.parametrize("red_fives", [True, False])
def test_wall_matches_python(red_fives: bool):
    # 同じシードなら、Python と Rust で同じ牌山になる
    if mahjong_native is None:
        pytest.skip("mahjong_native なし")
    for seed in range(SEED_COUNT):
        assert tuple(mahjong_native.build_wall(seed, red_fives)) == py_build_wall(seed, red_fives), seed


def random_counts(rng: SplitMix64, tiles: int) -> list[int]:
    # JSON-like comment
    # {
    #   "責務": { "random_counts": "乱数で、1種類4枚までの手牌（枚数の列）を作る" },
    #   "引数": { "rng": "乱数生成器", "tiles": "枚数の合計" },
    #   "戻り値": { "counts": "枚数の列（長さ34）" }
    # }
    counts = [0] * 34
    placed = 0
    while placed < tiles:
        kind = rng.randbelow(34)
        if counts[kind] < 4:
            counts[kind] += 1
            placed += 1
    return counts


def random_agari(rng: SplitMix64) -> list[int]:
    # JSON-like comment
    # {
    #   "責務": { "random_agari": "乱数で、和了形（4面子1雀頭）か七対子の手牌を作る" },
    #   "処理": [
    #     "4分の1で七対子を作る",
    #     "そうでなければ、雀頭1つと面子4つを、1種類4枚を超えないように置く（置けなければ引き直す）"
    #   ],
    #   "引数": { "rng": "乱数生成器" },
    #   "戻り値": { "counts": "枚数の列（長さ34、14枚）" }
    # }
    while True:
        counts = [0] * 34
        if rng.randbelow(4) == 0:
            # 七対子: 異なる7種類を2枚ずつ
            kinds: list[int] = []
            while len(kinds) < 7:
                kind = rng.randbelow(34)
                if kind not in kinds:
                    kinds.append(kind)
            for kind in kinds:
                counts[kind] = 2
            return counts
        ok = True
        pair = rng.randbelow(34)
        counts[pair] = 2
        for _ in range(4):
            if rng.randbelow(2) == 0:
                # 順子（数牌の並び）
                first = rng.randbelow(27)
                if first % 9 > 6 or any(counts[first + offset] >= 4 for offset in range(3)):
                    ok = False
                    break
                for offset in range(3):
                    counts[first + offset] += 1
            else:
                # 刻子
                kind = rng.randbelow(34)
                if counts[kind] > 1:
                    ok = False
                    break
                counts[kind] += 3
        if ok and all(count <= 4 for count in counts):
            return counts


def test_is_agari_matches_python_on_random_hands():
    # 和了形と、そうでない手牌の両方で、判定が一致する
    if mahjong_native is None:
        pytest.skip("mahjong_native なし")
    rng = SplitMix64(12345)
    positives = negatives = 0
    for index in range(2000):
        counts = random_agari(rng) if index % 2 == 0 else random_counts(rng, 14)
        expected = py_is_agari(counts)
        assert mahjong_native.is_agari(counts) == expected, counts
        if expected:
            positives += 1
        else:
            negatives += 1
    # 両方の場合が、実際に含まれていること（片方だけでは判定の比較にならない）
    assert positives > 0 and negatives > 0
