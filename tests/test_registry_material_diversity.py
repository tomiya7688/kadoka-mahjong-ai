"""駒価値と手牌の多様性の部品の登録（registry）のテスト。

設計: docs/features/ai-components.md
既定の方針（make_policy の既定の重み）の動きが変わらないことも確かめる。
"""

from dataclasses import replace

from mahjong.components import COMPONENTS, combine, make_policy
from mahjong.method_diversity import DiversityComponent
from mahjong.method_material import MaterialComponent
from mahjong.reference import draw, start_round
from mahjong.registry import EXTENDED_COMPONENTS
from mahjong.state_view import build_view

# 既定の重みで使う部品の名前（shanten・ukeire・position・connection のみ）
DEFAULT_WEIGHTS = {"shanten": 1.0, "ukeire": 1.0, "position": 1.0, "connection": 1.0}


def test_registry_contains_material_and_diversity():
    # 登録に material と diversity があり、それぞれの型で登録されている
    assert isinstance(EXTENDED_COMPONENTS["material"], MaterialComponent)
    assert isinstance(EXTENDED_COMPONENTS["diversity"], DiversityComponent)


def test_registry_names_match_component_names():
    # 登録の名前（キー）は、部品の name と一致する（"material", "diversity"）
    assert MaterialComponent.name == "material"
    assert DiversityComponent.name == "diversity"
    assert EXTENDED_COMPONENTS["material"].name == "material"
    assert EXTENDED_COMPONENTS["diversity"].name == "diversity"


def test_registry_keeps_default_components():
    # 登録は既定の部品を含み、既定の部品は変えていない（4つだけ）
    for name, component in COMPONENTS.items():
        assert EXTENDED_COMPONENTS[name] is component
    assert set(COMPONENTS) == {"shanten", "ukeire", "position", "connection"}


def test_default_policy_does_not_use_material_or_diversity():
    # 既定の方針は material と diversity を知らない（既定の部品の登録が変わっていない）
    view = build_view(draw(start_round(21))[0], 0)
    policy = make_policy(DEFAULT_WEIGHTS)
    assert policy(view) == combine(COMPONENTS, DEFAULT_WEIGHTS, view)
    for name in ("material", "diversity"):
        try:
            make_policy({name: 1.0})
        except ValueError:
            continue
        raise AssertionError(f"既定の方針に {name} が入っている")


def test_registry_components_work_with_combine():
    # 登録の部品は重みで指定すると combine で使える（駒価値だけなら、字牌や幺九牌より中張牌を捨てる）
    view = build_view(draw(start_round(21))[0], 0)
    discards = (
        {"type": "discard", "kind": 4, "riichi": False},
        {"type": "discard", "kind": 27 + 6, "riichi": False},
    )
    view = replace(view, legal=discards)
    chosen = combine(EXTENDED_COMPONENTS, {"material": 1.0}, view)
    assert chosen["type"] == "discard"
    assert chosen["kind"] == 4
