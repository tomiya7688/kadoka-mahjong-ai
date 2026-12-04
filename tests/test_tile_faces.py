"""取り出した牌の絵（experiments/tile_faces）と、HOG の性質のテスト。

- 絵のファイルは、2デザインとも34種と赤い5の3枚がそろい、XML として読めること。
- HOG は勾配の向きを使うので、明るさを反転しても同じ特徴になること（デザインの明暗の差に強い根拠）。
"""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

FACES = Path(__file__).resolve().parent.parent / "experiments" / "tile_faces"
sys.path.insert(0, str(FACES.parent))

DESIGNS = ["riichi", "riichi-black"]


@pytest.mark.parametrize("design", DESIGNS)
def test_tile_faces_are_complete_and_valid_xml(design):
    folder = FACES / design
    names = [f"{kind}.svg" for kind in range(34)] + [f"red-{kind}.svg" for kind in (4, 13, 22)]
    for name in names:
        assert (folder / name).is_file(), f"{name} がない"
        ET.parse(folder / name)


def test_hog_is_unchanged_when_brightness_is_inverted():
    import recognition_real

    rng = np.random.default_rng(0)
    arr = rng.random((32, 32))
    assert np.allclose(recognition_real.hog(arr), recognition_real.hog(1.0 - arr))


def test_kind_of_reads_both_plain_and_red_keys():
    import recognition_real

    assert recognition_real.kind_of(33) == 33
    assert recognition_real.kind_of("red-22") == 22
