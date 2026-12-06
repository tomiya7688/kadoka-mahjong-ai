"""行動と操作の対応（actions.py）のテスト。OS に触らない。"""

import json

import pytest

from mahjong.operation.actions import ActionMap, ClickStep, KeyStep, action_map_from_dict, fraction_to_pixel, load_action_map
from mahjong.operation.events import KeyTap, MouseClick, MouseMove
from mahjong.operation.geometry import Rect


REGION = Rect(0, 0, 1280, 1024)


def test_fraction_maps_inside_the_image():
    # JSON-like comment
    # {
    #   "責務": { "test": "割合は画素に変わり、画像の内側（0 以上、大きさ未満）に収まる" }
    # }
    assert fraction_to_pixel(0.0, 100) == 0
    assert fraction_to_pixel(0.5, 100) == 50
    assert fraction_to_pixel(0.999999, 100) == 99


@pytest.mark.parametrize("bad", [-0.1, 1.0, 2.0])
def test_fraction_outside_zero_to_one_is_rejected(bad):
    # JSON-like comment
    # {
    #   "責務": { "test": "割合が 0 以上 1 未満でなければ誤りにする" },
    #   "エラー": { "ValueError": "期待される誤り" }
    # }
    with pytest.raises(ValueError):
        fraction_to_pixel(bad, 100)


def test_click_action_becomes_move_then_click_at_the_mapped_pixel():
    # JSON-like comment
    # {
    #   "責務": { "test": "クリックの手順は、割合を画素に変えて、移動とクリックの列になる" }
    # }
    amap = ActionMap({"pass": (ClickStep(0.5, 0.25),)})
    events = amap.events("pass", (1280, 1024), REGION)
    assert events == [MouseMove(640, 256), MouseClick(640, 256, 1)]


def test_key_action_becomes_a_key_tap():
    # JSON-like comment
    # {
    #   "責務": { "test": "キーの手順は、キーを押して離す入力になる" }
    # }
    amap = ActionMap({"confirm": (KeyStep("Return"),)})
    assert amap.events("confirm", (1280, 1024), REGION) == [KeyTap("Return")]


def test_unknown_action_is_an_error():
    # JSON-like comment
    # {
    #   "責務": { "test": "定義のない行動は、操作せずに誤りにする" },
    #   "エラー": { "KeyError": "期待される誤り" }
    # }
    with pytest.raises(KeyError):
        ActionMap({"pass": (KeyStep("a"),)}).events("discard", (10, 10), REGION)


@pytest.mark.parametrize("actions", [
    {"": (KeyStep("a"),)},
    {"pass": ()},
    {"pass": (KeyStep("Shift_L"),)},
    {"pass": (ClickStep(1.0, 0.5),)},
])
def test_invalid_definitions_are_rejected(actions):
    # JSON-like comment
    # {
    #   "責務": { "test": "名前が空、手順が無い、送れないキー、割合が範囲外の定義は誤りにする" },
    #   "エラー": { "ValueError": "期待される誤り" }
    # }
    with pytest.raises(ValueError):
        ActionMap(actions)


def test_definition_file_is_read_and_checked(tmp_path):
    # JSON-like comment
    # {
    #   "責務": { "test": "JSON の定義を読み、同じ行動の対応になる" }
    # }
    path = tmp_path / "actions.json"
    path.write_text(json.dumps({"actions": {
        "pass": [{"type": "click", "x": 0.5, "y": 0.9}],
        "confirm": [{"type": "key", "key": "Return"}],
    }}), encoding="utf-8")
    amap = load_action_map(path)
    assert amap.events("confirm", (100, 100), REGION) == [KeyTap("Return")]


@pytest.mark.parametrize("data", [
    {"other": {}},
    {"actions": {"pass": [{"type": "click", "x": 0.5}]}},
    {"actions": {"pass": [{"type": "wait", "ms": 10}]}},
    {"actions": {"pass": "click"}},
])
def test_wrong_shapes_are_rejected(data):
    # JSON-like comment
    # {
    #   "責務": { "test": "形が違う定義は、誤りにする" },
    #   "エラー": { "ValueError": "期待される誤り" }
    # }
    with pytest.raises(ValueError):
        action_map_from_dict(data)
